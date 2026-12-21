"""Typed application settings loaded from environment variables and `.env`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_ROOT.parent
_PLACEHOLDER_MARKERS = ("your_", "paste_", "placeholder", "user:password@")


def normalize_postgres_url(url: str) -> str:
    """Normalize a Neon PostgreSQL URL for SQLAlchemy 2.x + Psycopg 3."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgres://") :]
    elif cleaned.startswith("postgresql://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgresql://") :]

    parts = urlsplit(cleaned)
    if parts.scheme.startswith("postgresql"):
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        if "sslmode" not in query and "neon.tech" in parts.netloc:
            query["sslmode"] = "require"
        cleaned = urlunsplit(parts._replace(query=urlencode(query)))
    return cleaned


def is_configured_value(value: str | None) -> bool:
    """Return True when a config value is non-empty and not an example placeholder."""
    if not value or not value.strip():
        return False
    lower = value.strip().lower()
    return not any(marker in lower for marker in _PLACEHOLDER_MARKERS)


class Settings(BaseSettings):
    """Runtime configuration shared across API, CLI, and RAG layers."""

    model_config = SettingsConfigDict(
        env_file=(str(_REPO_ROOT / ".env"), str(_BACKEND_ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Neon PostgreSQL
    database_url: str | None = None
    database_url_direct: str | None = None

    # Zilliz Cloud (Milvus)
    zilliz_cloud_uri: str | None = None
    zilliz_cloud_token: str | None = None
    milvus_collection_name: str = "psychobos_documents"

    # Gemini — Embeddings
    google_api_key: str | None = None
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dim: int = Field(default=768, gt=0, le=3072)
    gemini_embedding_batch_size: int = Field(default=100, ge=1, le=100)
    gemini_embedding_max_concurrency: int = Field(default=1, ge=1, le=10)
    gemini_embedding_max_retries: int = Field(default=3, ge=0, le=10)
    gemini_embedding_requests_per_minute: int = Field(default=60, ge=1, le=6000)
    gemini_embedding_tokens_per_minute: int = Field(default=20000, ge=100, le=10_000_000)
    gemini_embedding_requests_per_day: int = Field(default=900, ge=1, le=1_000_000)
    gemini_embedding_max_retry_seconds: int = Field(default=60, ge=1, le=300)

    # Gemini — Chat
    gemini_chat_model: str = ""
    gemini_chat_requests_per_minute: int = Field(default=3, ge=1, le=6000)
    gemini_chat_tokens_per_minute: int = Field(default=200000, ge=1000, le=50_000_000)
    gemini_chat_requests_per_day: int = Field(default=15, ge=1, le=1_000_000)
    gemini_chat_max_output_tokens: int = Field(default=1024, ge=64, le=8192)
    gemini_quota_local_fallback: bool = True

    # Chunking & retrieval
    chunk_size: int = Field(default=1000, gt=0)
    chunk_overlap: int = Field(default=200, ge=0)
    default_top_k: int = Field(default=5, gt=0, le=50)
    default_score_threshold: float | None = Field(default=None, ge=0.0, le=1.0)

    # Google OAuth (identity only — openid, email, profile)
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: str | None = None
    google_oauth_redirect_uri: str | None = None

    # Server-managed opaque session cookie & CSRF configuration
    session_cookie_name: str = "greymatter_session"
    session_ttl_days: int = Field(default=7, gt=0, le=90)
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    csrf_cookie_name: str = "greymatter_csrf"
    auth_frontend_url: str = "http://localhost:5173"

    # API
    max_upload_mb: int = Field(default=25, gt=0, le=500)
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    @field_validator(
        "google_api_key",
        "zilliz_cloud_uri",
        "zilliz_cloud_token",
        "database_url",
        "database_url_direct",
        "google_oauth_client_id",
        "google_oauth_client_secret",
        "google_oauth_redirect_uri",
        "default_score_threshold",
        mode="before",
    )
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("chunk_overlap")
    @classmethod
    def _validate_overlap(cls, value: int, info: object) -> int:
        data = getattr(info, "data", {})
        chunk_size = data.get("chunk_size")
        if chunk_size is not None and value >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return value

    @model_validator(mode="after")
    def _validate_cookie_security(self) -> Settings:
        if self.session_cookie_samesite == "none" and not self.session_cookie_secure:
            raise ValueError(
                "SESSION_COOKIE_SECURE must be true when SESSION_COOKIE_SAMESITE=none."
            )
        frontend = urlsplit(self.auth_frontend_url.strip())
        host = (frontend.hostname or "").lower()
        is_local = host in {"localhost", "127.0.0.1", "::1"}
        if frontend.scheme == "https" and not is_local and not self.session_cookie_secure:
            raise ValueError(
                "SESSION_COOKIE_SECURE must be true when AUTH_FRONTEND_URL uses a non-local "
                "https:// origin."
            )
        return self

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def gemini_configured(self) -> bool:
        return is_configured_value(self.google_api_key) and is_configured_value(
            self.gemini_chat_model
        )

    @property
    def database_configured(self) -> bool:
        return is_configured_value(self.database_url)

    @property
    def oauth_configured(self) -> bool:
        return all(
            is_configured_value(v)
            for v in (
                self.google_oauth_client_id,
                self.google_oauth_client_secret,
                self.google_oauth_redirect_uri,
            )
        )

    @property
    def session_max_age_seconds(self) -> int:
        return self.session_ttl_days * 24 * 60 * 60


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
