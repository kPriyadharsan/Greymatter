"""FastAPI application factory with clean RAGService lifespan management."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from psychobos import __version__
from psychobos.api.errors import register_error_handlers
from psychobos.api.routes import documents, health, query
from psychobos.core.config import Settings, get_settings
from psychobos.rag import RAGService


def create_app(
    *,
    settings: Settings | None = None,
    rag_service: RAGService | None = None,
) -> FastAPI:
    """Create and configure a FastAPI application instance.

    Accepts optional ``settings`` or pre-built ``rag_service`` for testing.
    """
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owns_service = rag_service is None
        service = rag_service or RAGService(resolved_settings)
        app.state.rag_service = service
        try:
            yield
        finally:
            if owns_service:
                service.close()

    app = FastAPI(
        title="PSYCHOBOS RAG API",
        version=__version__,
        description="Layered RAG API: FastAPI -> RAG Package -> LangChain -> Qdrant + Gemini.",
        lifespan=lifespan,
    )

    allow_credentials = "*" not in resolved_settings.cors_origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(documents.router)
    app.include_router(query.router)

    return app


app = create_app()
