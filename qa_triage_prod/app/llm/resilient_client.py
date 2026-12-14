"""具备超时、指数退避重试与 Token 统计的生产级 LLM 客户端封装。"""

from dataclasses import dataclass
from typing import Any
from openai import APIConnectionError, APITimeoutError, InternalServerError, OpenAI, RateLimitError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential_jitter
from app.config import Settings


@dataclass
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    llm_calls: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class ResilientLLMClient:
    """对底层 OpenAI SDK 增加超时保护、瞬时故障重试与用量统计。"""

    def __init__(self, settings: Settings) -> None:
        self.model = settings.model
        self.client = OpenAI(
            api_key=settings.api_key,
            base_url=settings.base_url,
            timeout=settings.request_timeout_s,
        )
        self.usage = TokenUsage()

    @retry(
        retry=retry_if_exception_type((APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)),
        wait=wait_exponential_jitter(initial=1, max=8),
        stop=stop_after_attempt(3),
        reraise=True,
    )
    def chat_completion(
        self,
        messages: list[Any],
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, str] | None = None,
    ):
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
        if response_format:
            kwargs["response_format"] = response_format

        resp = self.client.chat.completions.create(**kwargs)
        if resp.usage:
            self.usage.prompt_tokens += resp.usage.prompt_tokens or 0
            self.usage.completion_tokens += resp.usage.completion_tokens or 0
        self.usage.llm_calls += 1
        return resp
