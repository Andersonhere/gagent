"""强类型契约定义：工具入参校验 + 最终结构化 Bug 报告 Schema。"""

from typing import Literal
from pydantic import BaseModel, Field, model_validator


# --- 1. 工具入参 Schema（用于自动生成 JSON Schema 并校验模型传参） ---

class ListFilesInput(BaseModel):
    sub_dir: str = Field(default="", description="可选子目录相对路径，例如 'src' 或 'logs'；留空列出全部文件")


class SearchLogsInput(BaseModel):
    query: str = Field(..., min_length=1, description="要检索的 trace_id、错误关键字或接口路径")
    context_lines: int = Field(default=6, ge=0, le=20, description="命中行之后附带的上下文行数（便于看到完整 Traceback）")
    max_hits: int = Field(default=10, ge=1, le=30, description="最多返回的匹配片段数量")


class SearchCodeInput(BaseModel):
    query: str = Field(..., min_length=1, description="要检索的函数名、错误码、关键字或接口路径")
    file_ext: str = Field(default="", description="可选扩展名过滤，例如 '.py' 或 '.json'；留空搜索所有文本文件")


class ReadFileLinesInput(BaseModel):
    relative_path: str = Field(..., min_length=1, description="相对于被测项目根目录的文件路径，例如 'src/coupon_service.py'")
    start_line: int = Field(default=1, ge=1, description="起始行号（从 1 开始）")
    end_line: int = Field(default=80, ge=1, description="结束行号（单次最多读取 120 行）")

    @model_validator(mode="after")
    def validate_range(self) -> "ReadFileLinesInput":
        if self.end_line < self.start_line:
            raise ValueError("end_line 必须大于或等于 start_line")
        if (self.end_line - self.start_line + 1) > 120:
            raise ValueError("单次读取不能超过 120 行，请缩小范围分段读取")
        return self


# --- 2. 最终输出结构化报告 Schema ---

class CodeLocation(BaseModel):
    file_path: str = Field(..., description="相关代码或配置文件的相对路径")
    symbol: str = Field(default="", description="相关函数名、类名或配置键名")
    line_range: str = Field(default="", description="行号或行号范围，例如 '23-27'")
    explanation: str = Field(..., description="该位置为什么与当前问题相关")


class BugTriageReport(BaseModel):
    is_code_bug: bool = Field(..., description="是否为业务代码缺陷（若为测试数据/环境配置/外部依赖问题则为 false）")
    category: Literal["code_bug", "test_data_or_config", "external_dependency", "need_more_info"] = Field(
        ..., description="问题归因分类"
    )
    severity: Literal["P0", "P1", "P2", "P3"] = Field(..., description="建议严重程度")
    title: str = Field(..., min_length=5, description="高质量 Bug 标题：[模块] 现象 + 核心原因")
    summary: str = Field(..., min_length=10, description="一句话结论摘要")
    evidence_logs: list[str] = Field(default_factory=list, description="从日志工具中真实查到的关键日志行")
    code_locations: list[CodeLocation] = Field(default_factory=list, description="定位到的代码或配置文件位置")
    root_cause: str = Field(..., min_length=10, description="清晰的技术根因分析")
    reproduction_steps: list[str] = Field(default_factory=list, description="给开发看的清晰复现步骤")
    suggested_owner_or_next_action: str = Field(..., description="建议指派对象或 QA/开发下一步操作")
