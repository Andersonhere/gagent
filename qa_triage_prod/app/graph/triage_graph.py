"""Module 2 核心编排：基于 LangGraph + SQLite Checkpointer + Human-in-the-Loop 的排查提单状态机。

状态流转：
    investigate
       ├── (is_code_bug=False, 例如测试配置问题) ──► resolve_without_ticket ──► END
       └── (is_code_bug=True 或外部依赖异常)  ──► human_approval [interrupt 暂停持久化]
                                                         ├── (approve) ──► submit_ticket ──► END
                                                         └── (reject)  ──► reject_ticket ──► END
"""

from pathlib import Path
from typing import Any, Callable
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from app.agent import QATriageAgent
from app.config import Settings
from app.graph.state import TriageGraphState
from app.storage.ticket_store import TicketStore

InvestigatorFn = Callable[[str], tuple[dict[str, Any], dict[str, int]]]


def default_investigator(settings: Settings) -> InvestigatorFn:
    """包装 Module 1 的 QATriageAgent，返回可序列化 dict 以便存入 SQLite Checkpoint。"""

    def _run(qa_question: str) -> tuple[dict[str, Any], dict[str, int]]:
        agent = QATriageAgent(settings)
        report, usage = agent.investigate(qa_question, verbose=True)
        return (
            report.model_dump(),
            {
                "llm_calls": usage.llm_calls,
                "prompt_tokens": usage.prompt_tokens,
                "completion_tokens": usage.completion_tokens,
                "total_tokens": usage.total_tokens,
            },
        )

    return _run


def build_triage_graph(
    settings: Settings,
    ticket_store: TicketStore,
    checkpointer: SqliteSaver,
    investigator: InvestigatorFn | None = None,
):
    """构建并编译带 SQLite 持久化与人工审批中断的 LangGraph 状态机。"""
    run_investigate = investigator or default_investigator(settings)

    def investigate_node(state: TriageGraphState) -> dict[str, Any]:
        report_dict, usage_dict = run_investigate(state["qa_question"])
        return {"report": report_dict, "usage": usage_dict}

    def resolve_without_ticket_node(state: TriageGraphState) -> dict[str, Any]:
        return {"final_status": "resolved_without_ticket"}

    def human_approval_node(state: TriageGraphState) -> dict[str, Any]:
        report = state["report"]
        # interrupt() 会把当前完整 State 持久化到 checkpoints.db 并暂停执行，直到人工通过 Command(resume=...) 唤醒
        review = interrupt(
            {
                "action": "approve_bug_ticket",
                "title": report["title"],
                "category": report["category"],
                "severity": report["severity"],
                "summary": report["summary"],
                "suggested_owner_or_next_action": report["suggested_owner_or_next_action"],
            }
        )

        updated_report = dict(report)
        if review.get("title"):
            updated_report["title"] = review["title"]
        if review.get("severity") in {"P0", "P1", "P2", "P3"}:
            updated_report["severity"] = review["severity"]

        decision = review.get("decision", "reject")
        return {
            "report": updated_report,
            "approval_decision": decision,
            "approved_by": review.get("approved_by", "qa_reviewer"),
            "reviewer_note": review.get("reviewer_note", ""),
        }

    def submit_ticket_node(state: TriageGraphState, config: RunnableConfig) -> dict[str, Any]:
        thread_id = config["configurable"]["thread_id"]
        ticket_id = ticket_store.create_ticket(
            thread_id=thread_id,
            report=state["report"],
            approved_by=state.get("approved_by", "qa_reviewer"),
            reviewer_note=state.get("reviewer_note", ""),
        )
        return {"created_ticket_id": ticket_id, "final_status": "ticket_created"}

    def reject_ticket_node(state: TriageGraphState) -> dict[str, Any]:
        return {"final_status": "rejected_by_qa"}

    def route_after_investigate(state: TriageGraphState) -> str:
        report = state["report"]
        # 非代码 Bug 且属于测试数据/环境配置问题时，直接答复 QA 而不触发提单流程
        if not report.get("is_code_bug", False) and report.get("category") == "test_data_or_config":
            return "resolve_without_ticket"
        return "human_approval"

    def route_after_approval(state: TriageGraphState) -> str:
        if state.get("approval_decision") == "approve":
            return "submit_ticket"
        return "reject_ticket"

    builder = StateGraph(TriageGraphState)
    builder.add_node("investigate", investigate_node)
    builder.add_node("resolve_without_ticket", resolve_without_ticket_node)
    builder.add_node("human_approval", human_approval_node)
    builder.add_node("submit_ticket", submit_ticket_node)
    builder.add_node("reject_ticket", reject_ticket_node)

    builder.add_edge(START, "investigate")
    builder.add_conditional_edges(
        "investigate",
        route_after_investigate,
        {
            "resolve_without_ticket": "resolve_without_ticket",
            "human_approval": "human_approval",
        },
    )
    builder.add_edge("resolve_without_ticket", END)
    builder.add_conditional_edges(
        "human_approval",
        route_after_approval,
        {
            "submit_ticket": "submit_ticket",
            "reject_ticket": "reject_ticket",
        },
    )
    builder.add_edge("submit_ticket", END)
    builder.add_edge("reject_ticket", END)

    return builder.compile(checkpointer=checkpointer)


def default_db_paths(project_root: Path) -> tuple[Path, Path]:
    data_dir = project_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "checkpoints.db", data_dir / "tickets.db"
