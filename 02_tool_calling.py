"""第 2 课：工具调用 (Function Calling / Tool Use)。

核心流程：
1. 把“可用工具的说明书（JSON Schema）”随请求一起发给模型；
2. 模型发现自己无法直接获取实时时间或精确计算时，不会胡编，而是返回 tool_calls；
3. 我们的 Python 代码负责真正执行函数，得到结果；
4. 把工具结果（role="tool"）追加到 messages，再请求一次模型，让它总结最终答案。
"""

import json
from llm_client import get_client
from tools_common import calculate, get_current_time

TOOLS = {
    "get_current_time": get_current_time,
    "calculate": calculate,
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
            "description": "计算数学四则运算或幂运算表达式，例如 '(12 + 8) * 3'",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "要计算的数学表达式"}
                },
                "required": ["expression"],
            },
        },
    },
]


def main() -> None:
    client, model = get_client()

    messages = [
        {"role": "system", "content": "你是一个可以使用工具的助手。需要时间或计算时请调用工具。"},
        {"role": "user", "content": "现在几点了？另外帮我算一下 (2026 - 1998) * 365 等于多少？"},
    ]

    # 第 1 次请求：模型决定是否调用工具
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        tools=TOOL_SCHEMAS,
    )
    assistant_msg = response.choices[0].message
    messages.append(assistant_msg)

    if assistant_msg.tool_calls:
        for tool_call in assistant_msg.tool_calls:
            fn_name = tool_call.function.name
            fn_args = json.loads(tool_call.function.arguments or "{}")
            print(f"[工具调用] {fn_name}({fn_args})")

            result = TOOLS[fn_name](**fn_args)
            print(f"[工具结果] {result}")

            # 把每个工具的执行结果按 tool_call_id 对应塞回 messages
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                }
            )

        # 第 2 次请求：模型结合工具返回的结果生成最终回答
        final_resp = client.chat.completions.create(model=model, messages=messages)
        print(f"\n[最终回答]\n{final_resp.choices[0].message.content}")
    else:
        print(assistant_msg.content)


if __name__ == "__main__":
    main()
