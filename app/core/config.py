"""
app/core/config.py
──────────────────
Application settings loaded from environment variables.
Uses pydantic-settings for validation and type coercion.
All secrets must be supplied through environment variables — never hardcoded.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Validated application configuration.
    Reads from environment variables (case-insensitive) and an optional .env file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ────────────────────────────────────────────────────────────
    app_name: str = Field(default="Hotel Receptionist Agent")
    app_env: Literal["development", "production", "test"] = Field(default="development")
    debug: bool = Field(default=False)

    # ── Logging ────────────────────────────────────────────────────────────────
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(default="INFO")
    log_file: str = Field(default="logs/app.log")
    log_max_bytes: int = Field(default=10 * 1024 * 1024)  # 10 MB
    log_backup_count: int = Field(default=5)

    # ── Database ───────────────────────────────────────────────────────────────
    db_host: str = Field(default="localhost")
    db_port: int = Field(default=3306)
    db_username: str = Field(...)
    db_pass: str = Field(...)
    db_name: str = Field(default="hotel_hk")
    db_pool_size: int = Field(default=10)
    db_max_overflow: int = Field(default=20)
    db_pool_timeout: int = Field(default=30)
    db_echo: bool = Field(default=False)

    @property
    def database_url(self) -> str:
        """SQLAlchemy connection string using PyMySQL driver."""
        return (
            f"mysql+pymysql://{self.db_username}:{self.db_pass}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
            f"?charset=utf8mb4"
        )

    @property
    def test_database_url(self) -> str:
        """Isolated test database URL (uses {db_name}_test)."""
        return (
            f"mysql+pymysql://{self.db_username}:{self.db_pass}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}_test"
            f"?charset=utf8mb4"
        )

    # ── Authentication ─────────────────────────────────────────────────────────
    jwt_secret_key: str = Field(...)
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_token_expire_minutes: int = Field(default=60)
    # Dev-only: allows X-Dev-Actor header to bypass JWT verification.
    # Must be False in production.
    dev_auth_enabled: bool = Field(default=False)

    # @field_validator("dev_auth_enabled")
    # @classmethod
    # def _block_dev_auth_in_production(cls, v: bool, info: object) -> bool:
    #     # We can't easily access other fields in validator at class level,
    #     # but we validate this at startup in main.py
    #     return v

    # ── API ────────────────────────────────────────────────────────────────────
    cors_origins: list[str] | str = Field(default_factory=list)
    request_max_size_bytes: int = Field(default=1 * 1024 * 1024)  # 1 MB

    @field_validator("cors_origins", mode="after")
    @classmethod
    def _parse_cors_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    # ── LLM / Model Provider ───────────────────────────────────────────────────
    model_provider: Literal["google_gemini", "openai", "ollama"] = Field(default="google_gemini")
    google_api_key: str | None = Field(default=None)
    gemini_model: str = Field(default="gemini-2.5-flash")
    openai_api_key: str | None = Field(default=None)
    openai_model: str = Field(default="gpt-4o")
    ollama_model: str = Field(default="qwen3.5:4b")
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_num_ctx: int = Field(default=16384)

    # ── Agent ──────────────────────────────────────────────────────────────────
    agent_max_steps: int = Field(default=25)
    agent_tool_timeout_seconds: int = Field(default=30)
    checkpointer_type: Literal["memory", "sqlite"] = Field(default="memory")
    sqlite_checkpoint_db: str = Field(default="checkpoints.db")

    # ── Voice (Local Whisper STT + Kokoro-82M TTS) ─────────────────────────────
    voice_enabled: bool = Field(default=True)
    whisper_model_size: str = Field(default="base.en")
    whisper_device: str = Field(default="cpu")
    whisper_compute_type: str = Field(default="int8")
    whisper_model_dir: str = Field(default="models/whisper")
    kokoro_model_path: str = Field(default="models/kokoro/kokoro-v1.0.onnx")
    kokoro_voices_path: str = Field(default="models/kokoro/voices-v1.0.bin")
    kokoro_default_voice: str = Field(default="af_heart")
    kokoro_speed: float = Field(default=1.0)

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_test(self) -> bool:
        return self.app_env == "test"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return the singleton Settings instance.
    Uses lru_cache so the .env file is read only once.
    In tests, call get_settings.cache_clear() before overriding.
    """
    return Settings()
