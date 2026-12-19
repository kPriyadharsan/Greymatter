"""FastAPI dependency providers."""

from __future__ import annotations

from fastapi import Request

from psychobos.db import DatabaseManager
from psychobos.rag import RAGService


def get_rag_service(request: Request) -> RAGService:
    """Return the app-scoped RAGService initialized in FastAPI lifespan."""
    return request.app.state.rag_service


def get_db_manager(request: Request) -> DatabaseManager:
    """Return the app-scoped DatabaseManager initialized in FastAPI lifespan."""
    return request.app.state.db_manager
