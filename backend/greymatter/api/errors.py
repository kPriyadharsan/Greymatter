"""Exception handlers mapping RAG/Auth/DB errors to consistent HTTP error envelopes."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from greymatter.auth.google_oidc import OAuthError
from greymatter.auth.security import SecurityError
from greymatter.rag import (
    ConfigurationError,
    DocumentNotFoundError,
    EmbeddingError,
    EmbeddingRateLimitError,
    FileTooLargeError,
    GenerationError,
    IngestionError,
    RAGError,
    UnsupportedFileTypeError,
    VectorStoreError,
)
from greymatter.rag.exceptions import DatabaseError

_STATUS_MAP: list[tuple[type[RAGError], int]] = [
    (UnsupportedFileTypeError, 415),
    (FileTooLargeError, 413),
    (DocumentNotFoundError, 404),
    (IngestionError, 422),
    (ConfigurationError, 503),
    (VectorStoreError, 503),
    (GenerationError, 502),
]


def _status_for_error(exc: RAGError) -> int:
    if isinstance(exc, EmbeddingRateLimitError):
        return 429
    if isinstance(exc, EmbeddingError):
        return exc.status_code
    if isinstance(exc, (SecurityError, OAuthError)):
        return exc.status_code
    if isinstance(exc, DatabaseError):
        return 409 if exc.code == "CONSTRAINT_VIOLATION" else 503
    for err_cls, status_code in _STATUS_MAP:
        if isinstance(exc, err_cls):
            return status_code
    return 500


def register_error_handlers(app: FastAPI) -> None:
    """Register FastAPI handlers for all domain, auth, and database exceptions."""

    @app.exception_handler(RAGError)
    async def handle_rag_error(_request: Request, exc: RAGError) -> JSONResponse:
        status_code = _status_for_error(exc)
        error_payload: dict[str, object] = {
            "code": exc.code,
            "message": exc.message,
            "details": exc.details,
        }
        headers: dict[str, str] = {}

        if isinstance(exc, EmbeddingRateLimitError):
            error_payload["retryable"] = True
            if exc.retry_after_seconds is not None:
                error_payload["retry_after_seconds"] = exc.retry_after_seconds
                headers["Retry-After"] = str(exc.retry_after_seconds)
        elif isinstance(exc, EmbeddingError):
            error_payload["retryable"] = exc.retryable

        return JSONResponse(
            status_code=status_code,
            content={"error": error_payload},
            headers=headers or None,
        )
