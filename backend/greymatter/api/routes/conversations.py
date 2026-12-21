"""Authenticated, owner-scoped conversation CRUD endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from greymatter.api.deps import get_db_manager, require_csrf, require_current_user
from greymatter.api.schemas import (
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
    ConversationUpdateRequest,
    DeleteConversationResponse,
    MessageResponse,
    SourceCitationResponse,
)
from greymatter.db import DatabaseManager, classify_db_error
from greymatter.db.models import UserRecord
from greymatter.db.repositories import ConversationRepository, MessageRepository
from greymatter.rag import DocumentNotFoundError, IngestionError, RAGError

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


@router.post(
    "",
    response_model=ConversationSummaryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    payload: ConversationCreateRequest | None = None,
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    db: DatabaseManager = Depends(get_db_manager),
) -> ConversationSummaryResponse:
    """Create a new conversation owned by the verified session user."""
    try:
        async with db.session() as session:
            record = await ConversationRepository(session).create(
                user_id=user.id,
                title=payload.title if payload else None,
            )
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    return ConversationSummaryResponse(
        id=record.id,
        title=record.title,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


@router.get("", response_model=ConversationListResponse)
async def list_conversations(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: UserRecord = Depends(require_current_user),
    db: DatabaseManager = Depends(get_db_manager),
) -> ConversationListResponse:
    """List conversations owned by the authenticated user."""
    try:
        async with db.session() as session:
            items, total = await ConversationRepository(session).list_conversations(
                user_id=user.id,
                limit=limit,
                offset=offset,
            )
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    return ConversationListResponse(
        items=[
            ConversationSummaryResponse(
                id=c.id,
                title=c.title,
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
            for c in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: UUID,
    user: UserRecord = Depends(require_current_user),
    db: DatabaseManager = Depends(get_db_manager),
) -> ConversationDetailResponse:
    """Return an owned conversation and its ordered messages (404 otherwise)."""
    try:
        async with db.session() as session:
            conv = await ConversationRepository(session).get(conversation_id, user_id=user.id)
            if conv is None:
                raise DocumentNotFoundError(f"Conversation '{conversation_id}' not found.")
            msgs = await MessageRepository(session).list_by_conversation(conversation_id)
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[
            MessageResponse(
                id=m.id,
                conversation_id=m.conversation_id,
                sequence=m.sequence,
                role=m.role,  # type: ignore[arg-type]
                content=m.content,
                status=m.status,  # type: ignore[arg-type]
                citations=[SourceCitationResponse(**c) for c in (m.citations or [])],
                model=m.model,
                citation_status=m.citation_status,
                citation_warning=m.citation_warning,
                latency_ms=m.latency_ms,
                created_at=m.created_at,
            )
            for m in msgs
        ],
    )


@router.patch("/{conversation_id}", response_model=ConversationSummaryResponse)
async def rename_conversation(
    conversation_id: UUID,
    payload: ConversationUpdateRequest,
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    db: DatabaseManager = Depends(get_db_manager),
) -> ConversationSummaryResponse:
    """Rename an owned conversation (404 if missing or owned by another user)."""
    try:
        async with db.session() as session:
            record = await ConversationRepository(session).rename(
                conversation_id,
                user_id=user.id,
                title=payload.title,
            )
    except ValueError as exc:
        raise IngestionError(str(exc)) from exc
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    if record is None:
        raise DocumentNotFoundError(f"Conversation '{conversation_id}' not found.")
    return ConversationSummaryResponse(
        id=record.id,
        title=record.title,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


@router.delete("/{conversation_id}", response_model=DeleteConversationResponse)
async def delete_conversation(
    conversation_id: UUID,
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    db: DatabaseManager = Depends(get_db_manager),
) -> DeleteConversationResponse:
    """Delete an owned conversation and cascade-delete all its messages."""
    try:
        async with db.session() as session:
            deleted = await ConversationRepository(session).delete(
                conversation_id,
                user_id=user.id,
            )
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    if not deleted:
        raise DocumentNotFoundError(f"Conversation '{conversation_id}' not found.")
    return DeleteConversationResponse(id=conversation_id, deleted=True)
