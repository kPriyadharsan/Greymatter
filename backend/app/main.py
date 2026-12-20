"""FastAPI application entrypoint compatible with Vercel Python zero-config & Uvicorn."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.health import router as health_router
from app.api.workflows import router as workflows_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers


def create_app() -> FastAPI:
    settings = get_settings()

    application = FastAPI(
        title="Grey Matter API",
        version=__version__,
        description=(
            "Grey Matter — AI Agent Orchestration Playground API. Explore AI agent orchestration, "
            "multi-step workflows, tool coordination and sandbox security through interactive "
            "deterministic demonstrations (sequential, parallel, conditional, retry, "
            "human-in-the-loop, and combined workflows plus a declarative sandbox simulator)."
        ),
        openapi_url="/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    allowed_origins = settings.parsed_cors_origins
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    register_error_handlers(application)
    application.include_router(health_router)
    application.include_router(workflows_router)

    @application.get("/", tags=["system"])
    async def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": __version__,
            "health": "/api/v1/health",
            "docs": "/docs",
        }

    return application


# Module-level ASGI app auto-discovered by Vercel Python runtime & Uvicorn.
app = create_app()
