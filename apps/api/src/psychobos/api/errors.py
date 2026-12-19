"""Exception handlers mapping RAG domain errors to consistent HTTP error envelopes."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from psychobos.rag import (
    ConfigurationError,
    DocumentNotFoundError,
    FileTooLargeError,
    GenerationError,
    IngestionError,
    RAGError,
    UnsupportedFileTypeError,
    VectorStoreError,
)
from psychobos.rag.exceptions import DatabaseError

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
    if isinstance(exc, DatabaseError):
        return 409 if exc.code == "CONSTRAINT_VIOLATION" else 503
    for err_cls, status_code in _STATUS_MAP:
        if isinstance(exc, err_cls):
            return status_code
    return 500


def register_error_handlers(app: FastAPI) -> None:
    """Register FastAPI handlers for all RAG domain exceptions."""

    @app.exception_handler(RAGError)
    async def handle_rag_error(_request: Request, exc: RAGError) -> JSONResponse:
        status_code = _status_for_error(exc)
        return JSONResponse(
            status_code=status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )
