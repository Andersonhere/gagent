"""Module 2 命令行入口：支持交互式审批与跨进程断点恢复演示。

典型用法：
1. 一站式交互审批（排查 -> 暂停询问 QA -> 确认后写库）：
   python run_workflow.py --case 1

2. 跨进程断点恢复演示（模拟真实生产中审批发生在另一个请求/进程）：
   # 进程 A：运行排查并在审批点暂停保存状态后退出
   python run_workflow.py --case 1 --thread-id demo-001 --pause-only
   # 进程 B：从 SQLite Checkpoint 恢复，批准提单并写入 tickets.db
   python run_workflow.py --thread-id demo-001 --resume approve --note "已核对日志，同意提单"

3. 查看工单库：
   python run_workflow.py --list-tickets
"""

import argparse
import uuid
from pathlib import Path
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from app.config import load_settings
from app.graph.triage_graph import build_triage_graph, default_db_paths
from app.schemas import BugTriageReport
from app.storage.ticket_store import TicketStore
from run_triage import PRESET_CASES, print_report


def _print_result(result: dict, ticket_store: TicketStore) -> None:
    if result.get("report"):
        print_report(BugTriageReport.model_validate(result["report"]))

    status = result.get("final_status")
    if status == "ticket_created":
        tid = result.get("created_ticket_id")
        print(f"\n[工单已创建] ticket_id={tid}")
        ticket = ticket_store.get_ticket(tid)
        if ticket:
            print(f"  库记录: status={ticket['status']}, severity={ticket['severity']}, approved_by={ticket['approved_by']}")
    elif status == "rejected_by_qa":
        print(f"\n[已取消提单] 审批未通过：{result.get('reviewer_note', '无备注')}")
    elif status == "resolved_without_ticket":
        print("\n[无需提单] Agent 判定为测试数据/环境配置问题，已直接给出排查指引。")


def main() -> None:
    parser = argparse.ArgumentParser(description="QA 排查与审批提单工作流（Module 2）")
    parser.add_argument("--case", choices=["1", "2", "3"], help="预设排查场景")
    parser.add_argument("--query", help="自定义 QA 问题描述")
    parser.add_argument("--thread-id", help="工作流线程 ID（用于断点恢复）")
    parser.add_argument("--pause-only", action="store_true", help="遇到人工审批中断后直接退出（配合 --resume 演示跨进程恢复）")
    parser.add_argument("--resume", choices=["approve", "reject"], help="恢复指定 thread-id 的审批")
    parser.add_argument("--severity", choices=["P0", "P1", "P2", "P3"], help="审批时覆盖建议严重程度")
    parser.add_argument("--note", default="", help="审批备注")
    parser.add_argument("--list-tickets", action="store_true", help="列出工单库中的所有工单")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent
    checkpoint_db, ticket_db = default_db_paths(project_root)
    ticket_store = TicketStore(ticket_db)

    if args.list_tickets:
        tickets = ticket_store.list_tickets()
        if not tickets:
            print("工单库为空。")
            return
        print(f"共 {len(tickets)} 条工单：")
        for t in tickets:
            print(f"  - {t['ticket_id']} [{t['severity']}] ({t['status']}) {t['title']} | thread={t['thread_id']}")
        return

    settings = load_settings()
    thread_id = args.thread_id or f"triage-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}}

    with SqliteSaver.from_conn_string(str(checkpoint_db)) as checkpointer:
        graph = build_triage_graph(settings=settings, ticket_store=ticket_store, checkpointer=checkpointer)

        if args.resume:
            resume_payload = {
                "decision": args.resume,
                "approved_by": "gaoqi",
                "reviewer_note": args.note,
            }
            if args.severity:
                resume_payload["severity"] = args.severity
            print(f"正在从 Checkpoint 恢复 thread_id={thread_id}，审批决定={args.resume}...")
            result = graph.invoke(Command(resume=resume_payload), config=config)
            _print_result(result, ticket_store)
            return

        if args.case:
            question = PRESET_CASES[args.case]
        elif args.query:
            question = args.query
        else:
            question = input("请输入 QA 问题描述:\n> ").strip()

        print(f"启动工作流 thread_id={thread_id}")
        result = graph.invoke({"qa_question": question}, config=config)

        if "__interrupt__" in result:
            payload = result["__interrupt__"][0].value
            print("\n" + "!" * 60)
            print("【需要 QA 人工审批确认提单】")
            print(f"  thread_id: {thread_id}")
            print(f"  标题: {payload['title']}")
            print(f"  分类: {payload['category']} | 严重度: {payload['severity']}")
            print(f"  摘要: {payload['summary']}")
            print("!" * 60)

            if args.pause_only:
                print(
                    f"\n状态已持久化到 {checkpoint_db}。你可以运行以下命令跨进程恢复：\n"
                    f"  python run_workflow.py --thread-id {thread_id} --resume approve --note \"确认提单\""
                )
                return

            choice = input("\n是否批准写入工单库？(y=批准 / n=拒绝): ").strip().lower()
            decision = "approve" if choice in {"y", "yes"} else "reject"
            note = input("审批备注（可直接回车跳过）: ").strip()
            resumed = graph.invoke(
                Command(resume={"decision": decision, "approved_by": "gaoqi", "reviewer_note": note}),
                config=config,
            )
            _print_result(resumed, ticket_store)
        else:
            _print_result(result, ticket_store)


if __name__ == "__main__":
    main()
