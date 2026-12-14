"""生产级只读排查工具集：严格限制路径边界、校验入参并截断超长输出。"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from pydantic import BaseModel, ValidationError
from app.schemas import ListFilesInput, ReadFileLinesInput, SearchCodeInput, SearchLogsInput

_TEXT_EXTENSIONS = {".py", ".json", ".log", ".txt", ".md", ".yaml", ".yml", ".ini", ".cfg"}


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[[BaseModel], str]


class ReadOnlyInvestigatorTools:
    """面向 QA 排查的只读工具集，所有文件访问严格锁定在 repo_dir 内。"""

    def __init__(self, repo_dir: Path, max_output_chars: int = 4000) -> None:
        self.repo_dir = repo_dir.resolve()
        self.max_output_chars = max_output_chars
        self._specs: dict[str, ToolSpec] = {
            "list_project_files": ToolSpec(
                name="list_project_files",
                description="列出被测项目目录中的代码、配置和日志文件（只读）",
                input_model=ListFilesInput,
                handler=self._list_project_files,
            ),
            "search_logs": ToolSpec(
                name="search_logs",
                description="在 logs/ 目录中按 trace_id、错误码或关键字检索日志及 Traceback 上下文",
                input_model=SearchLogsInput,
                handler=self._search_logs,
            ),
            "search_code": ToolSpec(
                name="search_code",
                description="在业务代码和配置文件中搜索关键字、函数名或错误码，返回匹配行号",
                input_model=SearchCodeInput,
                handler=self._search_code,
            ),
            "read_file_lines": ToolSpec(
                name="read_file_lines",
                description="按行号范围读取被测项目中的指定文件（带行号，单次最多 120 行）",
                input_model=ReadFileLinesInput,
                handler=self._read_file_lines,
            ),
        }

    def openai_tool_schemas(self) -> list[dict[str, Any]]:
        """将 Pydantic 模型自动转为 OpenAI Function Calling 所需的 JSON Schema。"""
        schemas = []
        for spec in self._specs.values():
            raw = spec.input_model.model_json_schema()
            raw.pop("title", None)
            schemas.append(
                {
                    "type": "function",
                    "function": {
                        "name": spec.name,
                        "description": spec.description,
                        "parameters": raw,
                    },
                }
            )
        return schemas

    def execute(self, name: str, raw_arguments: str) -> str:
        """解析参数、用 Pydantic 校验并执行工具，返回给模型可消化的结果或错误信息。"""
        spec = self._specs.get(name)
        if spec is None:
            return f"错误：未知工具 '{name}'"

        try:
            args_dict = json.loads(raw_arguments or "{}")
            validated = spec.input_model.model_validate(args_dict)
        except (json.JSONDecodeError, ValidationError) as exc:
            return f"参数校验失败，请修正参数后重试：{exc}"

        try:
            output = spec.handler(validated)
        except Exception as exc:
            return f"工具执行失败：{exc}"

        if len(output) > self.max_output_chars:
            return output[: self.max_output_chars] + "\n...[输出过长已截断，请缩小检索范围]"
        return output

    def _safe_resolve(self, relative_path: str) -> Path:
        candidate = (self.repo_dir / relative_path).resolve()
        if candidate != self.repo_dir and self.repo_dir not in candidate.parents:
            raise ValueError(f"安全拦截：禁止访问项目目录之外的路径 ({relative_path})")
        return candidate

    def _list_project_files(self, args: ListFilesInput) -> str:
        base = self._safe_resolve(args.sub_dir) if args.sub_dir else self.repo_dir
        if not base.exists():
            return f"目录不存在：{args.sub_dir}"
        files = sorted(
            str(p.relative_to(self.repo_dir)).replace("\\", "/")
            for p in base.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        )
        return json.dumps(files, ensure_ascii=False, indent=2)

    def _search_logs(self, args: SearchLogsInput) -> str:
        logs_dir = self.repo_dir / "logs"
        if not logs_dir.exists():
            return "未找到 logs 目录"

        snippets: list[str] = []
        q_lower = args.query.lower()
        for log_file in sorted(logs_dir.rglob("*.log")):
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            rel = str(log_file.relative_to(self.repo_dir)).replace("\\", "/")
            idx = 0
            while idx < len(lines):
                if q_lower in lines[idx].lower():
                    end = min(len(lines), idx + 1 + args.context_lines)
                    block = "\n".join(f"{rel}:{i + 1}: {lines[i]}" for i in range(idx, end))
                    snippets.append(block)
                    if len(snippets) >= args.max_hits:
                        return "\n---\n".join(snippets)
                    idx = end
                else:
                    idx += 1

        return "\n---\n".join(snippets) if snippets else f"未在日志中检索到包含 '{args.query}' 的记录"

    def _search_code(self, args: SearchCodeInput) -> str:
        matches: list[str] = []
        q_lower = args.query.lower()
        for path in sorted(self.repo_dir.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            rel = str(path.relative_to(self.repo_dir)).replace("\\", "/")
            if rel.startswith("logs/"):
                continue
            if args.file_ext and path.suffix != args.file_ext:
                continue
            if path.suffix and path.suffix not in _TEXT_EXTENSIONS:
                continue

            for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if q_lower in line.lower():
                    matches.append(f"{rel}:{lineno}: {line.strip()}")
                    if len(matches) >= 30:
                        return "\n".join(matches)

        return "\n".join(matches) if matches else f"未在代码中找到 '{args.query}'"

    def _read_file_lines(self, args: ReadFileLinesInput) -> str:
        target = self._safe_resolve(args.relative_path)
        if not target.exists() or not target.is_file():
            return f"文件不存在：{args.relative_path}"
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        total = len(lines)
        start = min(args.start_line, total + 1)
        end = min(args.end_line, total)
        if start > end:
            return f"文件 {args.relative_path} 共 {total} 行，请求的起始行 {args.start_line} 超出范围"
        numbered = [f"{i}: {lines[i - 1]}" for i in range(start, end + 1)]
        return f"# {args.relative_path} (总行数: {total})\n" + "\n".join(numbered)
