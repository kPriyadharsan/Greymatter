"""FastAPI dependency providers."""

from __future__ import annotations

from fastapi import Request

from psychobos.rag import RAGService


def get_rag_service(request: Request) -> RAGService:
    """Return the app-scoped RAGService initialized in FastAPI lifespan."""
    return request.app.state.rag_service
