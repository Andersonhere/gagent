"""Module 1 单元测试：验证工具安全边界、Pydantic 参数校验与结构化报告契约。"""

from pathlib import Path
import pytest
from pydantic import ValidationError
from app.schemas import BugTriageReport, ReadFileLinesInput, SearchCodeInput, SearchLogsInput
from app.tools.readonly_tools import ReadOnlyInvestigatorTools

DEMO_APP_DIR = Path(__file__).resolve().parent.parent / "demo_target_app"


def test_path_traversal_is_blocked():
    tools = ReadOnlyInvestigatorTools(DEMO_APP_DIR)
    res = tools.execute("read_file_lines", '{"relative_path": "../../.env", "start_line": 1, "end_line": 10}')
    assert "安全拦截" in res


def test_invalid_line_range_returns_validation_error():
    tools = ReadOnlyInvestigatorTools(DEMO_APP_DIR)
    res = tools.execute("read_file_lines", '{"relative_path": "src/coupon_service.py", "start_line": 20, "end_line": 10}')
    assert "参数校验失败" in res

    with pytest.raises(ValidationError):
        ReadFileLinesInput(relative_path="src/coupon_service.py", start_line=1, end_line=200)


def test_search_logs_returns_traceback_context():
    tools = ReadOnlyInvestigatorTools(DEMO_APP_DIR)
    res = tools.execute("search_logs", SearchLogsInput(query="req-20261214-1001").model_dump_json())
    assert "KeyError: 'amount_cents'" in res
    assert "src/coupon_service.py" in res


def test_search_code_finds_coupon_bug():
    tools = ReadOnlyInvestigatorTools(DEMO_APP_DIR)
    res = tools.execute("search_code", SearchCodeInput(query="VIP_85", file_ext=".py").model_dump_json())
    assert "src/coupon_service.py" in res


def test_bug_triage_report_schema_validation():
    valid = BugTriageReport(
        is_code_bug=True,
        category="code_bug",
        severity="P1",
        title="[优惠券] VIP_85 折扣券下单报 500 KeyError",
        summary="percent 类型优惠券读取了不存在的 amount_cents 字段导致 500。",
        evidence_logs=["KeyError: 'amount_cents'"],
        code_locations=[],
        root_cause="apply_coupon 在 coupon['type']=='percent' 分支错误读取 coupon['amount_cents']。",
        reproduction_steps=["使用优惠券 VIP_85 调用 POST /api/v1/orders"],
        suggested_owner_or_next_action="指派订单/优惠券模块后端修复并补充单测",
    )
    assert valid.is_code_bug is True

    with pytest.raises(ValidationError):
        BugTriageReport.model_validate({"is_code_bug": True, "category": "invalid_cat"})
