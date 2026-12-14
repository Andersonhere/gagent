"""QA 排查 Agent 核心逻辑：多步只读排查 + 结构化 Bug 报告强制校验。"""

import json
from pydantic import ValidationError
from app.config import Settings
from app.llm.resilient_client import ResilientLLMClient, TokenUsage
from app.schemas import BugTriageReport
from app.tools.readonly_tools import ReadOnlyInvestigatorTools

SYSTEM_PROMPT = """你是一位服务于 QA 团队的资深全栈排查工程师。
QA 同学不熟悉业务代码细节，测试时遇到报错只会提供现象、接口名或 trace_id。
你的职责是：
1. 使用只读工具（list_project_files / search_logs / search_code / read_file_lines）收集真实证据；
2. 严禁猜测文件名、行号或日志内容！所有结论必须基于你亲眼通过工具读到的代码和日志；
3. 明确区分：到底是【业务代码缺陷 (code_bug)】、【测试数据/环境配置问题 (test_data_or_config)】还是【下游外部依赖故障 (external_dependency)】；
4. 证据收集完毕后，直接给出清晰排查结论。"""


class QATriageAgent:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.llm = ResilientLLMClient(settings)
        self.tools = ReadOnlyInvestigatorTools(
            repo_dir=settings.target_repo_dir,
            max_output_chars=settings.max_tool_output_chars,
        )

    def investigate(self, qa_question: str, verbose: bool = True) -> tuple[BugTriageReport, TokenUsage]:
        messages: list = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": qa_question},
        ]
        tool_schemas = self.tools.openai_tool_schemas()

        # 第一阶段：自主调用工具排查收集证据
        for step in range(1, self.settings.max_steps + 1):
            resp = self.llm.chat_completion(messages=messages, tools=tool_schemas)
            msg = resp.choices[0].message
            messages.append(msg)

            if not msg.tool_calls:
                break

            if verbose:
                print(f"\n[Step {step}] 发起 {len(msg.tool_calls)} 个只读排查调用:")
            for tc in msg.tool_calls:
                if verbose:
                    print(f"  -> {tc.function.name}({tc.function.arguments})")
                observation = self.tools.execute(tc.function.name, tc.function.arguments)
                if verbose:
                    preview = observation.replace("\n", " ")[:120]
                    print(f"  <- {preview}{'...' if len(observation) > 120 else ''}")
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": observation,
                    }
                )

        # 第二阶段：强制输出符合 BugTriageReport 契约的结构化 JSON（失败自动自愈重试）
        schema_hint = json.dumps(BugTriageReport.model_json_schema(), ensure_ascii=False)
        messages.append(
            {
                "role": "user",
                "content": (
                    "请严格基于上面已查到的证据，输出一份合法 JSON 对象（不要包含 Markdown 代码块），"
                    f"字段必须严格满足以下 JSON Schema：\n{schema_hint}"
                ),
            }
        )

        last_error = ""
        for _attempt in range(3):
            resp = self.llm.chat_completion(
                messages=messages,
                response_format={"type": "json_object"},
            )
            raw_json = resp.choices[0].message.content or "{}"
            try:
                report = BugTriageReport.model_validate_json(raw_json)
                return report, self.llm.usage
            except ValidationError as exc:
                last_error = str(exc)
                messages.append({"role": "assistant", "content": raw_json})
                messages.append(
                    {
                        "role": "user",
                        "content": f"输出的 JSON 未通过 Pydantic 校验，请修正后只返回合法 JSON：\n{last_error}",
                    }
                )

        raise RuntimeError(f"连续 3 次未能生成符合 BugTriageReport Schema 的结果: {last_error}")
