"""Environment-driven application configuration.

Only the deterministic AI Agent Orchestration Playground and declarative sandbox
policy simulator are currently implemented. Settings for Gemini, Zilliz/Milvus,
RAG chunking, Neon PostgreSQL, Google OAuth, and Cloudflare R2 are reserved and
strictly optional so startup never requires external credentials or connections.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings loaded from environment variables or an optional local .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- A. Application configuration (Active) ---
    app_name: str = "Grey Matter API"
    app_env: str = "development"
    log_level: str = "INFO"

    # --- B. Google Gemini configuration (Reserved / Not implemented) ---
    google_api_key: SecretStr | None = Field(default=None, repr=False)
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dim: int = Field(default=768, ge=1)

    # --- C. Zilliz Cloud / Milvus configuration (Reserved / Not implemented) ---
    zilliz_cloud_uri: str | None = None
    zilliz_cloud_token: SecretStr | None = Field(default=None, repr=False)
    milvus_collection_name: str = "grey_matter_documents"

    # --- D. RAG and chunking configuration (Reserved / Not implemented) ---
    chunk_size: int = Field(default=1000, ge=1)
    chunk_overlap: int = Field(default=200, ge=0)
    default_top_k: int = Field(default=5, ge=1, le=100)
    default_score_threshold: float | None = Field(default=None, ge=0.0, le=1.0)

    # --- E. API and upload configuration (CORS & bounds Active; upload Reserved) ---
    max_upload_mb: int = Field(default=25, ge=1, le=500)
    max_input_length: int = 2000
    max_retry_attempts: int = 3
    step_timeout_seconds: float = 5.0
    # Comma-separated frontend origins (preferred); JSON string arrays are also accepted.
    # Never allow wildcard "*" in production.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- F. Neon PostgreSQL configuration (Reserved / Not implemented) ---
    # Runtime pooled connection and direct migration connection (keep TLS/SSL enabled).
    database_url: SecretStr | None = Field(default=None, repr=False)
    database_url_direct: SecretStr | None = Field(default=None, repr=False)

    # --- G. Google OAuth & session configuration (Reserved / Not implemented) ---
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: SecretStr | None = Field(default=None, repr=False)
    # No Vite dev proxy is configured; local callback points directly to FastAPI.
    google_oauth_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"
    session_cookie_name: str = "grey_matter_session"
    session_ttl_days: int = Field(default=7, ge=1, le=90)
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    csrf_cookie_name: str = "grey_matter_csrf"
    auth_frontend_url: str = "http://localhost:5173"

    # --- H. Gemini embedding batching & rate limiting (Reserved / Not implemented) ---
    gemini_embedding_batch_size: int = Field(default=100, ge=1, le=1000)
    gemini_embedding_max_concurrency: int = Field(default=1, ge=1, le=32)
    gemini_embedding_max_retries: int = Field(default=3, ge=0, le=10)
    gemini_embedding_requests_per_minute: int = Field(default=60, ge=1)
    gemini_embedding_max_retry_seconds: int = Field(default=60, ge=1)

    # --- I. Gemini quota management (Reserved / Not implemented) ---
    # Note: local quota fallback is single-process only and NOT distributed coordination.
    gemini_embedding_tokens_per_minute: int = Field(default=20_000, ge=1)
    gemini_embedding_requests_per_day: int = Field(default=900, ge=1)
    gemini_chat_requests_per_minute: int = Field(default=3, ge=1)
    gemini_chat_tokens_per_minute: int = Field(default=200_000, ge=1)
    gemini_chat_requests_per_day: int = Field(default=15, ge=1)
    gemini_chat_max_output_tokens: int = Field(default=1024, ge=1)
    gemini_quota_local_fallback: bool = True

    # --- J. Cloudflare R2 configuration (Optional / Reserved / Not implemented) ---
    r2_account_id: str | None = None
    r2_bucket_name: str = "grey-matter-files"
    r2_access_key_id: SecretStr | None = Field(default=None, repr=False)
    r2_secret_access_key: SecretStr | None = Field(default=None, repr=False)
    r2_s3_endpoint_url: str | None = None
    r2_region: str = "auto"
    r2_presigned_upload_ttl_seconds: int = Field(default=600, ge=60, le=86_400)
    r2_presigned_download_ttl_seconds: int = Field(default=300, ge=60, le=86_400)
    r2_multipart_threshold_mb: int = Field(default=100, ge=5, le=5120)
    r2_upload_part_size_mb: int = Field(default=16, ge=5, le=512)

    @field_validator(
        "google_api_key",
        "zilliz_cloud_token",
        "database_url",
        "database_url_direct",
        "google_oauth_client_secret",
        "r2_access_key_id",
        "r2_secret_access_key",
        "zilliz_cloud_uri",
        "google_oauth_client_id",
        "r2_account_id",
        "r2_s3_endpoint_url",
        "default_score_threshold",
        mode="before",
    )
    @classmethod
    def _empty_string_to_none(cls, v: object) -> object:
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("session_cookie_samesite", mode="before")
    @classmethod
    def _normalize_samesite(cls, v: object) -> object:
        return v.strip().lower() if isinstance(v, str) else v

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
        raw = self.cors_origins.strip()
        if raw.startswith("["):
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, list):
                    candidates = [str(item) for item in loaded]
                else:
                    candidates = raw.split(",")
            except json.JSONDecodeError:
                candidates = raw.split(",")
        else:
            candidates = raw.split(",")

        origins = [o.strip().rstrip("/") for o in candidates if o.strip()]
        # Refuse unrestricted wildcard origins in production environments.
        if self.app_env.lower() == "production":
            origins = [o for o in origins if o != "*"]
        return origins

    # Read-only readiness checks for future integrations (never open connections here).
    @property
    def is_gemini_configured(self) -> bool:
        return self.google_api_key is not None and bool(self.google_api_key.get_secret_value())

    @property
    def is_zilliz_configured(self) -> bool:
        return bool(self.zilliz_cloud_uri) and (
            self.zilliz_cloud_token is not None and bool(self.zilliz_cloud_token.get_secret_value())
        )

    @property
    def is_database_configured(self) -> bool:
        return self.database_url is not None and bool(self.database_url.get_secret_value())

    @property
    def is_oauth_configured(self) -> bool:
        return bool(self.google_oauth_client_id) and (
            self.google_oauth_client_secret is not None
            and bool(self.google_oauth_client_secret.get_secret_value())
        )

    @property
    def is_r2_configured(self) -> bool:
        return (
            bool(self.r2_account_id)
            and self.r2_access_key_id is not None
            and bool(self.r2_access_key_id.get_secret_value())
            and self.r2_secret_access_key is not None
            and bool(self.r2_secret_access_key.get_secret_value())
        )

    def missing_oauth_requirements_for_production(self) -> list[str]:
        """Return missing production safety checks when OAuth is eventually enabled."""
        issues: list[str] = []
        if not self.is_oauth_configured:
            issues.append("GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET must be set.")
        if not self.session_cookie_secure:
            issues.append("SESSION_COOKIE_SECURE must be true in production.")
        if not self.google_oauth_redirect_uri.startswith("https://"):
            issues.append("GOOGLE_OAUTH_REDIRECT_URI must use HTTPS in production.")
        if not self.auth_frontend_url.startswith("https://"):
            issues.append("AUTH_FRONTEND_URL must use HTTPS in production.")
        return issues


@lru_cache
def get_settings() -> Settings:
    return Settings()
