"""Domain exceptions for the RAG package (mapped to HTTP errors in the API layer)."""

from __future__ import annotations

from typing import Any


class RAGError(Exception):
    """Base error for all RAG package failures."""

    code: str = "RAG_ERROR"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ConfigurationError(RAGError):
    """Raised when required runtime configuration (e.g., API key, model ID) is missing."""

    code = "CONFIGURATION_ERROR"


class UnsupportedFileTypeError(RAGError):
    """Raised when attempting to ingest a file with an unsupported extension."""

    code = "UNSUPPORTED_FILE_TYPE"


class FileTooLargeError(RAGError):
    """Raised when an uploaded file exceeds the configured maximum size."""

    code = "FILE_TOO_LARGE"


class IngestionError(RAGError):
    """Raised when a document cannot be parsed, decoded, or yields no extractable text."""

    code = "INGESTION_ERROR"


class DocumentNotFoundError(RAGError):
    """Raised when a requested document ID does not exist in the vector store."""

    code = "DOCUMENT_NOT_FOUND"


class VectorStoreError(RAGError):
    """Raised on Zilliz Cloud / Milvus initialization, query, or mutation failures."""

    code = "VECTOR_STORE_ERROR"


class GenerationError(RAGError):
    """Raised when the LLM fails to generate or stream an answer."""

    code = "GENERATION_ERROR"


class EmbeddingRateLimitError(RAGError):
    """Raised when Gemini embedding/chat quota (RPM, TPM, or RPD) is exhausted."""

    code = "GEMINI_RATE_LIMITED"

    def __init__(
        self,
        message: str = (
            "The AI service is temporarily rate-limited. "
            "Please try again after the indicated delay."
        ),
        *,
        code: str = "GEMINI_RATE_LIMITED",
        retry_after_seconds: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.code = code
        self.retryable = True
        self.retry_after_seconds = retry_after_seconds


class EmbeddingError(RAGError):
    """Raised for non-rate-limit embedding failures (auth, model, dimension, transient 5xx)."""

    code = "EMBEDDING_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str = "EMBEDDING_ERROR",
        retryable: bool = False,
        status_code: int = 502,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.code = code
        self.retryable = retryable
        self.status_code = status_code


class DatabaseError(RAGError):
    """Raised on PostgreSQL connectivity, migration, timeout, or constraint failures."""

    code = "DATABASE_UNAVAILABLE"

    def __init__(
        self,
        message: str,
        *,
        code: str = "DATABASE_UNAVAILABLE",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.code = code
