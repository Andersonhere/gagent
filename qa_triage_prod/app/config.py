"""应用配置：从环境变量加载 DeepSeek 配置与安全运行边界。"""

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

# 优先加载当前目录或上级 ~/agent-learning/.env
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
for candidate in (_PROJECT_ROOT / ".env", _PROJECT_ROOT.parent / ".env"):
    if candidate.exists():
        load_dotenv(candidate)
        break


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str
    model: str
    target_repo_dir: Path
    max_steps: int = 10
    request_timeout_s: float = 30.0
    max_tool_output_chars: int = 4000


def load_settings(target_repo_dir: Path | None = None) -> Settings:
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("未找到 DEEPSEEK_API_KEY，请在 ~/agent-learning/.env 中配置。")

    repo_dir = (target_repo_dir or (_PROJECT_ROOT / "demo_target_app")).resolve()
    if not repo_dir.exists():
        raise RuntimeError(f"被测代码目录不存在: {repo_dir}")

    return Settings(
        api_key=api_key,
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip(),
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip(),
        target_repo_dir=repo_dir,
    )
