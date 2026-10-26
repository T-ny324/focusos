"""Application settings. Everything is overridable via FOCUSOS_* env vars or a local .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]

LLMProvider = Literal["none", "ollama", "anthropic"]
Environment = Literal["dev", "prod", "test"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FOCUSOS_",
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Environment = "dev"
    host: str = "127.0.0.1"
    port: int = 8321

    data_dir: Path = REPO_ROOT / "data"
    db_filename: str = "focusos.db"
    database_url: str | None = None  # explicit override (tests use sqlite://)
    seed_dir: Path = REPO_ROOT / "seed"
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"

    timezone: str = "Europe/London"
    day_rollover_hour: int = Field(default=4, ge=0, le=12)
    week_start: int = Field(default=0, ge=0, le=6)  # 0 = Monday

    backup_keep: int = Field(default=14, ge=1)
    backup_interval_hours: float = Field(default=24.0, gt=0)
    backup_on_startup: bool = True
    auto_migrate: bool = True
    auto_seed: bool = True

    llm_provider: LLMProvider = "none"
    llm_timeout_seconds: float = 120.0  # llama3.2 cold start measured at ~57 s
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    anthropic_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("FOCUSOS_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"),
    )
    anthropic_model: str = "claude-sonnet-5-5"

    @property
    def db_path(self) -> Path:
        return self.data_dir / self.db_filename

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{self.db_path}"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """Tests call this after changing env vars."""
    get_settings.cache_clear()
