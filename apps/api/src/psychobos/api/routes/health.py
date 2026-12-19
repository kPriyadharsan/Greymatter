"""Health and readiness endpoint reporting Zilliz Cloud and PostgreSQL independently."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from psychobos.api.deps import get_db_manager, get_rag_service
from psychobos.api.schemas import (
    DatabaseHealth,
    HealthResponse,
    ModelsHealth,
    VectorDbHealth,
)
from psychobos.db import DatabaseManager
from psychobos.rag import RAGService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(
    response: Response,
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
) -> HealthResponse:
    """Report liveness, Zilliz Cloud readiness, PostgreSQL readiness, and safe model IDs."""
    info = rag.health()
    db_info = await db.check_health()
    db_healthy = bool(db_info["ready"] and db_info["migrations_ready"])
    overall_ok = bool(info.ready and db_healthy)

    if not overall_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if overall_ok else "degraded",
        gemini_configured=info.gemini_configured,
        vector_db=VectorDbHealth(
            provider=info.provider,
            collection=info.collection,
            ready=info.ready,
            vector_dim=info.vector_dim,
            points_count=info.points_count,
            detail=info.detail,
        ),
        database=DatabaseHealth(**db_info),
        models=ModelsHealth(
            chat=info.chat_model,
            embedding=info.embedding_model,
            embedding_dim=info.embedding_dim,
        ),
    )
