"""Module 2 单元测试：验证 LangGraph 路由、SQLite 跨实例断点恢复与 HITL 审批闭环。"""

from pathlib import Path
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from app.config import Settings
from app.graph.triage_graph import build_triage_graph
from app.storage.ticket_store import TicketStore

DEMO_APP_DIR = Path(__file__).resolve().parent.parent / "demo_target_app"


def _dummy_settings() -> Settings:
    return Settings(
        api_key="test-key",
        base_url="https://api.deepseek.com",
        model="deepseek-chat",
        target_repo_dir=DEMO_APP_DIR,
    )


def _fake_code_bug_investigator(_question: str):
    return (
        {
            "is_code_bug": True,
            "category": "code_bug",
            "severity": "P1",
            "title": "[优惠券] VIP_85 下单报 500 KeyError",
            "summary": "percent 优惠券分支误读取 amount_cents 导致异常。",
            "evidence_logs": ["KeyError: 'amount_cents'"],
            "code_locations": [],
            "root_cause": "apply_coupon 未按 rate 计算折扣。",
            "reproduction_steps": ["使用 VIP_85 下单"],
            "suggested_owner_or_next_action": "指派订单后端修复",
        },
        {"llm_calls": 2, "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
    )


def _fake_config_issue_investigator(_question: str):
    return (
        {
            "is_code_bug": False,
            "category": "test_data_or_config",
            "severity": "P3",
            "title": "[支付] 测试商户 mch_test_09 缺少回调地址",
            "summary": "mch_test_09 未配置 callback_url，属于测试配置问题。",
            "evidence_logs": ["ERR_MERCHANT_CALLBACK_MISSING"],
            "code_locations": [],
            "root_cause": "config/merchants.json 中 callback_url 为空。",
            "reproduction_steps": ["用 mch_test_09 发起支付"],
            "suggested_owner_or_next_action": "补充测试商户回调地址，无需提 Bug 单",
        },
        {"llm_calls": 2, "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
    )


def test_hitl_approve_persists_across_graph_recreation(tmp_path: Path):
    ckpt_db = tmp_path / "checkpoints.db"
    ticket_db = tmp_path / "tickets.db"
    store = TicketStore(ticket_db)
    config = {"configurable": {"thread_id": "thread-approve-01"}}

    # 模拟进程 1：执行排查并在 interrupt 处暂停退出
    with SqliteSaver.from_conn_string(str(ckpt_db)) as checkpointer:
        graph1 = build_triage_graph(_dummy_settings(), store, checkpointer, _fake_code_bug_investigator)
        paused = graph1.invoke({"qa_question": "VIP_85 下单 500"}, config=config)
        assert "__interrupt__" in paused
        assert paused["__interrupt__"][0].value["title"] == "[优惠券] VIP_85 下单报 500 KeyError"
        assert store.list_tickets() == []  # 审批前绝对不能写入工单库

    # 模拟进程 2：全新编译图实例，从 SQLite 恢复并修改严重度为 P0 后批准
    with SqliteSaver.from_conn_string(str(ckpt_db)) as checkpointer:
        graph2 = build_triage_graph(_dummy_settings(), store, checkpointer, _fake_code_bug_investigator)
        resumed = graph2.invoke(
            Command(resume={"decision": "approve", "severity": "P0", "approved_by": "qa_lead", "reviewer_note": "主流程阻断"}),
            config=config,
        )
        assert resumed["final_status"] == "ticket_created"
        tid = resumed["created_ticket_id"]
        saved = store.get_ticket(tid)
        assert saved is not None
        assert saved["severity"] == "P0"
        assert saved["approved_by"] == "qa_lead"


def test_hitl_reject_does_not_create_ticket(tmp_path: Path):
    ckpt_db = tmp_path / "checkpoints.db"
    ticket_db = tmp_path / "tickets.db"
    store = TicketStore(ticket_db)
    config = {"configurable": {"thread_id": "thread-reject-01"}}

    with SqliteSaver.from_conn_string(str(ckpt_db)) as checkpointer:
        graph = build_triage_graph(_dummy_settings(), store, checkpointer, _fake_code_bug_investigator)
        paused = graph.invoke({"qa_question": "VIP_85 下单 500"}, config=config)
        assert "__interrupt__" in paused

        resumed = graph.invoke(
            Command(resume={"decision": "reject", "reviewer_note": "重复单，已有同类工单"}),
            config=config,
        )
        assert resumed["final_status"] == "rejected_by_qa"
        assert store.list_tickets() == []


def test_config_issue_bypasses_ticket_creation(tmp_path: Path):
    ckpt_db = tmp_path / "checkpoints.db"
    ticket_db = tmp_path / "tickets.db"
    store = TicketStore(ticket_db)
    config = {"configurable": {"thread_id": "thread-config-01"}}

    with SqliteSaver.from_conn_string(str(ckpt_db)) as checkpointer:
        graph = build_triage_graph(_dummy_settings(), store, checkpointer, _fake_config_issue_investigator)
        result = graph.invoke({"qa_question": "mch_test_09 支付失败"}, config=config)
        assert "__interrupt__" not in result
        assert result["final_status"] == "resolved_without_ticket"
        assert store.list_tickets() == []
