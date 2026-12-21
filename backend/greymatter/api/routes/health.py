"""Health endpoint: minimal public liveness; full diagnostics only for authenticated users."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Response, status

from greymatter.api.deps import get_db_manager, get_optional_user, get_rag_service
from greymatter.api.schemas import (
    DatabaseHealth,
    HealthResponse,
    ModelsHealth,
    VectorDbHealth,
)
from greymatter.db import DatabaseManager
from greymatter.db.models import UserRecord
from greymatter.rag import RAGService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(
    response: Response,
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
    user: UserRecord | None = Depends(get_optional_user),
) -> HealthResponse:
    """Report liveness publicly; include detailed diagnostics only when signed in."""
    info = await asyncio.to_thread(rag.health)
    db_info = await db.check_health()
    db_healthy = bool(db_info["ready"] and db_info["migrations_ready"])
    overall_ok = bool(info.ready and db_healthy)

    if not overall_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    if user is None:
        return HealthResponse(
            status="ok" if overall_ok else "degraded",
            gemini_configured=info.gemini_configured,
            vector_db=VectorDbHealth(
                provider="Zilliz Cloud",
                collection="restricted",
                ready=info.ready,
                vector_dim=None,
                points_count=None,
                detail=None,
            ),
            database=DatabaseHealth(
                provider="PostgreSQL",
                ready=bool(db_info["ready"]),
                migrations_ready=bool(db_info["migrations_ready"]),
                server_version=None,
                detail=None,
            ),
            models=ModelsHealth(
                chat="restricted",
                embedding="restricted",
                embedding_dim=info.embedding_dim,
            ),
        )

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
