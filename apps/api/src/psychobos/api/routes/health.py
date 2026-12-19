"""Health and readiness endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from psychobos.api.deps import get_rag_service
from psychobos.api.schemas import HealthResponse, ModelsHealth, QdrantHealth
from psychobos.rag import RAGService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    response: Response,
    rag: RAGService = Depends(get_rag_service),
) -> HealthResponse:
    """Report liveness, Qdrant readiness, and configured model identifiers."""
    info = rag.health()
    if not info.qdrant_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status=info.status,
        vector_store_provider=info.vector_store_provider,
        gemini_configured=info.gemini_configured,
        qdrant=QdrantHealth(
            mode=info.qdrant_mode,
            collection=info.collection,
            ready=info.qdrant_ready,
            points_count=info.points_count,
            detail=info.detail,
        ),
        models=ModelsHealth(
            chat=info.chat_model,
            embedding=info.embedding_model,
            embedding_dim=info.embedding_dim,
        ),
    )
