"""LangGraph 显式状态定义：让每一步输入输出可追踪、可断点恢复。"""

from typing import Any, TypedDict


class TriageGraphState(TypedDict, total=False):
    qa_question: str
    report: dict[str, Any]
    usage: dict[str, int]
    approval_decision: str  # "approve" | "reject"
    approved_by: str
    reviewer_note: str
    created_ticket_id: str
    final_status: str  # "ticket_created" | "rejected_by_qa" | "resolved_without_ticket"
