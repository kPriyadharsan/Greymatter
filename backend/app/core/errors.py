"""Consistent domain errors and safe HTTP exception handlers (no stack traces leaked)."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("agent_flow.errors")


class PlaygroundError(Exception):
    """Base error mapped to a safe, predictable JSON error envelope."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "PLAYGROUND_ERROR",
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class WorkflowNotFoundError(PlaygroundError):
    def __init__(self, workflow_id: str) -> None:
        super().__init__(
            f"Unknown workflow '{workflow_id}'.",
            code="WORKFLOW_NOT_FOUND",
            status_code=404,
        )


class InvalidWorkflowInputError(PlaygroundError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="INVALID_WORKFLOW_INPUT",
            status_code=422,
            details=details,
        )


class StepTimeoutError(PlaygroundError):
    def __init__(self, step_name: str, timeout_seconds: float) -> None:
        super().__init__(
            f"Step '{step_name}' exceeded its {timeout_seconds}s execution timeout.",
            code="STEP_TIMEOUT",
            status_code=504,
        )


def register_error_handlers(app: FastAPI) -> None:
    """Attach safe exception handlers that never expose stack traces or environment secrets."""

    @app.exception_handler(PlaygroundError)
    async def handle_playground_error(_request: Request, exc: PlaygroundError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        safe_errors = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", [])),
                "message": err.get("msg", "Invalid value"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request payload failed validation.",
                    "details": {"fields": safe_errors},
                }
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected error occurred while processing the request.",
                    "details": {},
                }
            },
        )
