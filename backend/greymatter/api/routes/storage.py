"""Authenticated per-user storage estimate endpoint (derived from Neon metadata)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from greymatter.api.deps import get_db_manager, get_rag_service, require_current_user
from greymatter.api.schemas import StorageSummaryResponse
from greymatter.db import DatabaseManager, classify_db_error
from greymatter.db.models import UserRecord
from greymatter.db.repositories import DocumentRepository
from greymatter.rag import RAGError, RAGService

router = APIRouter(prefix="/api/v1/storage", tags=["storage"])


@router.get("/summary", response_model=StorageSummaryResponse)
async def get_storage_summary(
    user: UserRecord = Depends(require_current_user),
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
) -> StorageSummaryResponse:
    """Return estimated per-user indexed text & embedding storage (never reveals other users)."""
    try:
        async with db.session() as session:
            summary = await DocumentRepository(session).get_storage_summary(
                user.id,
                embedding_dim=rag.settings.gemini_embedding_dim,
            )
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    return StorageSummaryResponse(**summary.model_dump())
