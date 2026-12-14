"""第 3 课：完整的 ReAct Agent 循环 + 沙箱文件工具 + 多轮交互。

什么是 Agent 的核心循环？
    while 未达到最大步数:
        1. 把对话历史 + 工具列表发给 LLM
        2. 如果 LLM 没有发起 tool_calls -> 说明任务完成，返回最终回答
        3. 如果 LLM 发起 tool_calls -> 依次执行工具并把结果追加到对话历史，继续下一轮！

运行方式：
- 演示模式（自动执行一个多步骤任务）：python 03_react_agent.py --demo
- 交互模式（命令行持续对话）：        python 03_react_agent.py
"""

import argparse
import json
from pathlib import Path
from llm_client import get_client
from tools_common import calculate, get_current_time

# 所有文件工具都限制在 sandbox/ 目录内，防止误操作宿主机其他文件
SANDBOX_DIR = (Path(__file__).resolve().parent / "sandbox").resolve()
SANDBOX_DIR.mkdir(exist_ok=True)


def _safe_sandbox_path(filename: str) -> Path:
    """解析路径并确保目标文件严格位于 SANDBOX_DIR 目录内。"""
    target = (SANDBOX_DIR / filename).resolve()
    if target == SANDBOX_DIR or SANDBOX_DIR not in target.parents:
        raise ValueError(f"非法路径（仅允许访问 sandbox 目录内文件）: {filename}")
    return target


def list_sandbox_files() -> str:
    """列出 sandbox 目录下的所有文件。"""
    files = sorted(p.name for p in SANDBOX_DIR.iterdir() if p.is_file())
    return json.dumps(files, ensure_ascii=False)


def read_sandbox_file(filename: str) -> str:
    """读取 sandbox 目录中的文本文件。"""
    path = _safe_sandbox_path(filename)
    if not path.exists():
        return f"错误：文件 {filename} 不存在"
    return path.read_text(encoding="utf-8")


def write_sandbox_file(filename: str, content: str) -> str:
    """将文本写入 sandbox 目录中的文件。"""
    path = _safe_sandbox_path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return f"成功写入 {path.name}（共 {len(content)} 个字符）"


TOOLS = {
    "get_current_time": get_current_time,
    "calculate": calculate,
    "list_sandbox_files": list_sandbox_files,
    "read_sandbox_file": read_sandbox_file,
    "write_sandbox_file": write_sandbox_file,
}

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "获取当前系统的日期和时间",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "计算数学四则运算或幂运算表达式",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "数学表达式"}
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_sandbox_files",
            "description": "列出 sandbox 工作目录中的所有文件",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_sandbox_file",
            "description": "读取 sandbox 目录中指定文件的内容",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "文件名，例如 note.txt"}
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_sandbox_file",
            "description": "向 sandbox 目录中的指定文件写入内容（覆盖写）",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "文件名，例如 report.md"},
                    "content": {"type": "string", "description": "要写入的文本内容"},
                },
                "required": ["filename", "content"],
            },
        },
    },
]


class SimpleAgent:
    """最小可运行的 ReAct 风格 Tool-Calling Agent。"""

    def __init__(self, system_prompt: str, max_steps: int = 8) -> None:
        self.client, self.model = get_client()
        self.max_steps = max_steps
        self.messages: list = [{"role": "system", "content": system_prompt}]

    def run(self, user_input: str) -> str:
        self.messages.append({"role": "user", "content": user_input})

        for step in range(1, self.max_steps + 1):
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=self.messages,
                tools=TOOL_SCHEMAS,
            )
            msg = resp.choices[0].message
            self.messages.append(msg)

            # 如果没有 tool_calls，说明模型已经准备好给出最终回复
            if not msg.tool_calls:
                return msg.content or ""

            print(f"\n--- Step {step}: 模型决定调用 {len(msg.tool_calls)} 个工具 ---")
            for tc in msg.tool_calls:
                name = tc.function.name
                args = json.loads(tc.function.arguments or "{}")
                print(f"  -> Action: {name}({args})")

                fn = TOOLS.get(name)
                if fn is None:
                    observation = f"错误：未知工具 {name}"
                else:
                    try:
                        observation = str(fn(**args))
                    except Exception as exc:
                        observation = f"工具执行出错: {exc}"

                print(f"  <- Observation: {observation}")
                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": observation,
                    }
                )

        return "已达到最大推理步数，任务中止。"


def main() -> None:
    parser = argparse.ArgumentParser(description="ReAct Agent 示例")
    parser.add_argument("--demo", action="store_true", help="运行自动多步任务演示")
    args = parser.parse_args()

    agent = SimpleAgent(
        system_prompt=(
            "你是一个严谨的个人工作助手。你可以使用时间、计算器和 sandbox 文件工具。"
            "完成用户任务时，如果需要多步操作，请一步步调用工具并核对结果后再回答。"
        )
    )

    if args.demo:
        task = (
            "请先获取当前时间，再计算 (128 * 24) + 512 的结果，"
            "然后把时间和计算结果整理成一段简短日志写入 demo_log.txt，"
            "最后读取一次 demo_log.txt 确认内容并返回给我。"
        )
        print(f"演示任务: {task}")
        answer = agent.run(task)
        print(f"\n=== Agent 最终回复 ===\n{answer}")
        return

    print("交互式 Agent 已启动（输入 exit 退出）。")
    while True:
        user_text = input("\n你: ").strip()
        if not user_text:
            continue
        if user_text.lower() in {"exit", "quit", "q"}:
            break
        answer = agent.run(user_text)
        print(f"\nAgent: {answer}")


if __name__ == "__main__":
    main()
