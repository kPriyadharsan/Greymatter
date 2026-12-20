"""Health and safe documentation info endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app import __version__
from app.core.config import get_settings

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/health")
async def health_check() -> dict[str, object]:
    """Return service liveness without exposing environment secrets."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": __version__,
        "environment": settings.app_env,
        "mode": "deterministic-simulation",
        "requires_api_keys": False,
        "requires_database": False,
    }


@router.get("/docs-info")
async def docs_info() -> dict[str, object]:
    """Return metadata about interactive API docs and safety guarantees."""
    return {
        "openapi_url": "/openapi.json",
        "swagger_ui": "/docs",
        "redoc_ui": "/redoc",
        "stateless_serverless": True,
        "arbitrary_code_execution": False,
        "description": (
            "Grey Matter — AI Agent Orchestration Playground API using deterministic workers. "
            "No paid LLM keys or databases are required."
        ),
    }
