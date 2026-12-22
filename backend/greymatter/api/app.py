"""FastAPI application factory with clean RAG, DB, and Google OAuth lifecycle."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from greymatter import __version__
from greymatter.api.errors import register_error_handlers
from greymatter.api.logging_utils import install_access_log_redaction
from greymatter.api.routes import auth, conversations, documents, health, query, root, storage
from greymatter.auth import GoogleOAuthClient
from greymatter.core.config import Settings, get_settings
from greymatter.db import DatabaseManager
from greymatter.rag import RAGService
from greymatter.rag.quota import QuotaCoordinator


def create_app(
    *,
    settings: Settings | None = None,
    rag_service: RAGService | None = None,
    db_manager: DatabaseManager | None = None,
    oauth_client: GoogleOAuthClient | None = None,
) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    resolved_settings = settings or get_settings()
    install_access_log_redaction()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owns_rag = rag_service is None
        owns_db = db_manager is None
        service = rag_service or RAGService(resolved_settings)
        db = db_manager or DatabaseManager(resolved_settings)
        oauth = oauth_client or GoogleOAuthClient(resolved_settings)
        quota = QuotaCoordinator(resolved_settings, db_manager=db)
        service.set_quota_coordinator(quota)
        app.state.settings = resolved_settings
        app.state.rag_service = service
        app.state.db_manager = db
        app.state.oauth_client = oauth
        app.state.quota_coordinator = quota
        try:
            yield
        finally:
            if owns_db:
                await db.close()
            if owns_rag:
                service.close()

    app = FastAPI(
        title="Grey Matter API",
        version=__version__,
        description=(
            "Grey Matter — AI-powered document intelligence and private digital library. "
            "Layered RAG API (FastAPI -> LangChain -> Zilliz Cloud + Gemini) "
            "with Neon PostgreSQL persistence and Google-only OIDC authentication."
        ),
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
    app.include_router(root.router)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(documents.router)
    app.include_router(storage.router)
    app.include_router(conversations.router)
    app.include_router(query.router)

    return app


app = create_app()
