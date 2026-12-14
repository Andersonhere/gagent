"""第 1 课：调用大模型与理解对话历史 (messages)。

核心概念：
1. LLM 本身是无状态的，每一次请求都需要把历史 messages 列表一起发过去。
2. messages 中的三种基础角色：system（系统设定）、user（用户输入）、assistant（模型回复）。
"""

from llm_client import get_client


def main() -> None:
    client, model = get_client()

    # 1. 初始化对话历史，system 消息决定模型身份和回答风格
    messages = [
        {"role": "system", "content": "你是一位耐心的 AI Agent 开发导师，回答简洁清晰。"},
        {"role": "user", "content": "用两句话告诉我：什么是 AI Agent？它和普通聊天机器人有什么区别？"},
    ]

    print("=== 第 1 轮对话 ===")
    resp1 = client.chat.completions.create(model=model, messages=messages)
    reply1 = resp1.choices[0].message.content
    print(f"Assistant:\n{reply1}\n")

    # 2. 把模型的回复加入 messages，再提出追问（验证多轮上下文记忆）
    messages.append({"role": "assistant", "content": reply1})
    messages.append({"role": "user", "content": "那我刚才问你的问题里包含哪两个部分？请简短回答。"})

    print("=== 第 2 轮对话（带历史上下文） ===")
    resp2 = client.chat.completions.create(model=model, messages=messages)
    reply2 = resp2.choices[0].message.content
    print(f"Assistant:\n{reply2}\n")


if __name__ == "__main__":
    main()
