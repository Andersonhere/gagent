import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()


def get_client() -> tuple[OpenAI, str]:
    """初始化 DeepSeek (OpenAI 兼容) 客户端与模型名称。"""
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("未找到 DEEPSEEK_API_KEY，请检查 .env 文件。")

    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    client = OpenAI(api_key=api_key, base_url=base_url)
    return client, model
