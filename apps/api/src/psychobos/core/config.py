"""Typed application settings loaded from environment variables and `.env`."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

QdrantMode = Literal["memory", "local", "server"]
VectorStoreProvider = Literal["qdrant", "milvus"]

_PLACEHOLDER_MARKERS = ("your_", "paste_", "placeholder")


def is_configured_value(value: str | None) -> bool:
    """Return True when a config value is non-empty and not an example placeholder."""
    if not value or not value.strip():
        return False
    lower = value.strip().lower()
    return not any(marker in lower for marker in _PLACEHOLDER_MARKERS)


class Settings(BaseSettings):
    """Runtime configuration shared across API, CLI, and RAG layers."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Vector store selection (defaults to qdrant for backward compatibility)
    vector_store_provider: VectorStoreProvider = "qdrant"

    # Zilliz Cloud / Milvus (used when VECTOR_STORE_PROVIDER=milvus)
    zilliz_cluster_name: str | None = None
    zilliz_cloud_uri: str | None = None
    zilliz_cloud_token: str | None = None
    milvus_collection_name: str = "psychobos_documents"

    # Qdrant (used when VECTOR_STORE_PROVIDER=qdrant)
    qdrant_mode: QdrantMode = "local"
    qdrant_path: str = "./data/qdrant"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "psychobos_docs"

    # Gemini
    google_api_key: str | None = None
    gemini_chat_model: str = ""
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dim: int = Field(default=768, gt=0, le=3072)

    # Chunking & retrieval
    chunk_size: int = Field(default=1000, gt=0)
    chunk_overlap: int = Field(default=200, ge=0)
    default_top_k: int = Field(default=5, gt=0, le=50)
    default_score_threshold: float | None = Field(default=None, ge=0.0, le=1.0)

    # API
    max_upload_mb: int = Field(default=25, gt=0, le=500)
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    @field_validator(
        "qdrant_api_key",
        "google_api_key",
        "zilliz_cluster_name",
        "zilliz_cloud_uri",
        "zilliz_cloud_token",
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

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def active_collection(self) -> str:
        if self.vector_store_provider == "milvus":
            return self.milvus_collection_name
        return self.qdrant_collection

    @property
    def gemini_configured(self) -> bool:
        return is_configured_value(self.google_api_key) and is_configured_value(
            self.gemini_chat_model
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
