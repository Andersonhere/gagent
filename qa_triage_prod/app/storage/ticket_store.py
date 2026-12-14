"""模拟企业工单库（SQLite）：仅在 QA 人工审批通过后写入结构化工单。"""

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class TicketStore:
    """基于 SQLite 的轻量级工单存储（生产中可替换为 Jira / Tapd API 客户端）。"""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path.resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    thread_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    approved_by TEXT NOT NULL,
                    reviewer_note TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    def create_ticket(
        self,
        thread_id: str,
        report: dict[str, Any],
        approved_by: str = "qa_reviewer",
        reviewer_note: str = "",
    ) -> str:
        ticket_id = f"BUG-{uuid.uuid4().hex[:8].upper()}"
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, thread_id, title, category, severity,
                    status, approved_by, reviewer_note, report_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ticket_id,
                    thread_id,
                    report["title"],
                    report["category"],
                    report["severity"],
                    "OPEN",
                    approved_by,
                    reviewer_note,
                    json.dumps(report, ensure_ascii=False),
                    created_at,
                ),
            )
        return ticket_id

    def get_ticket(self, ticket_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
            return dict(row) if row else None

    def list_tickets(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT ticket_id, thread_id, title, category, severity, status, approved_by, created_at "
                "FROM tickets ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
