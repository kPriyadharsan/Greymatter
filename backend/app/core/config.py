"""Environment-driven application configuration (no secrets required for demo mode)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings loaded from environment variables or an optional local .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Agent Flow Playground API"
    app_env: str = "development"
    log_level: str = "INFO"

    # Explicit comma-separated frontend origins; never allow wildcard "*" in production.
    cors_origins: str = "http://localhost:5173"

    # Safety bounds for serverless request-response execution.
    max_input_length: int = 2000
    max_retry_attempts: int = 3
    step_timeout_seconds: float = 5.0

    @field_validator("max_input_length")
    @classmethod
    def _validate_max_input(cls, v: int) -> int:
        return max(100, min(10_000, v))

    @field_validator("max_retry_attempts")
    @classmethod
    def _validate_max_retries(cls, v: int) -> int:
        return max(1, min(5, v))

    @field_validator("step_timeout_seconds")
    @classmethod
    def _validate_timeout(cls, v: float) -> float:
        return max(0.5, min(15.0, v))

    @property
    def parsed_cors_origins(self) -> list[str]:
        origins = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        # Refuse unrestricted wildcard origins in production environments.
        if self.app_env.lower() == "production":
            origins = [o for o in origins if o != "*"]
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
