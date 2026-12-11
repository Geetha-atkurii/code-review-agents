"""Environment-backed application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables or a local .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    llm_provider: Literal["anthropic", "openai"] = "anthropic"
    anthropic_api_key: SecretStr | None = None
    model_name: str = "claude-3-5-sonnet-latest"
    github_token: SecretStr | None = None
    max_diff_tokens: int = Field(default=20_000, ge=1)
    max_tool_iterations: int = Field(default=5, ge=1, le=5)
    enable_linter: bool = False
    log_path: Path = Path("reviewer.jsonl")
    github_api_url: str = "https://api.github.com"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached process-wide settings."""
    return Settings()
