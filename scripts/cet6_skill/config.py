"""Configuration loaded from environment variables with sane defaults."""
import os
from dataclasses import dataclass, field
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent


def _locate_project_root():
    """Walk up to the skill root (the directory containing SKILL.md).

    Keeps the standalone layout working too: when no SKILL.md is found,
    fall back to the package's parent directory as before.
    """
    cursor = PKG_ROOT
    for _ in range(4):
        cursor = cursor.parent
        if (cursor / "SKILL.md").is_file():
            return cursor
    return PKG_ROOT.parent


PROJECT_ROOT = _locate_project_root()
DEFAULT_DB = PROJECT_ROOT / "data" / "exams.db"


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


@dataclass
class Config:
    """Runtime configuration.

    LLM provider is OpenAI-compatible by default. Set `LLM_PROVIDER=mock` to run
    the entire pipeline offline with the bundled demo exam (used by tests/demo).
    """

    llm_provider: str = field(default_factory=lambda: _env("CET6_LLM_PROVIDER", "openai"))
    llm_base_url: str = field(default_factory=lambda: _env("CET6_LLM_BASE_URL", "https://api.openai.com/v1"))
    llm_api_key: str = field(default_factory=lambda: _env("CET6_LLM_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: _env("CET6_LLM_MODEL", "gpt-4o-mini"))
    llm_timeout: int = field(default_factory=lambda: _env_int("CET6_LLM_TIMEOUT", 120))
    max_retries: int = field(default_factory=lambda: _env_int("CET6_MAX_RETRIES", 3))
    db_path: str = field(default_factory=lambda: _env("CET6_DB_PATH", str(DEFAULT_DB)))
    news_days: int = field(default_factory=lambda: _env_int("CET6_NEWS_DAYS", 1))
    news_max: int = field(default_factory=lambda: _env_int("CET6_NEWS_MAX", 8))
    request_timeout: int = field(default_factory=lambda: _env_int("CET6_HTTP_TIMEOUT", 10))
    temperature: float = 0.7

    @classmethod
    def from_env(cls) -> "Config":
        return cls()

    def summary(self) -> dict:
        return {
            "llm_provider": self.llm_provider,
            "llm_base_url": self.llm_base_url if self.llm_provider != "mock" else "(mock)",
            "llm_model": self.llm_model,
            "api_key_set": bool(self.llm_api_key),
            "max_retries": self.max_retries,
            "db_path": self.db_path,
        }
