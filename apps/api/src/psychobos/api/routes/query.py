"""Authenticated, owner-scoped RAG query and SSE streaming endpoints."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from psychobos.api.deps import get_db_manager, get_rag_service, require_csrf, require_current_user
from psychobos.api.schemas import (
    QueryRequest,
    QueryResponse,
    SourceCitationResponse,
    TokenUsageResponse,
)
from psychobos.db import DatabaseManager, classify_db_error
from psychobos.db.models import UserRecord
from psychobos.db.repositories import ConversationRepository, MessageRepository
from psychobos.rag import DocumentNotFoundError, QueryFilters, RAGError, RAGService

router = APIRouter(prefix="/api/v1/query", tags=["query"])


def _to_domain_filters(payload: QueryRequest) -> QueryFilters | None:
    if payload.filters is None:
        return None
    return QueryFilters(doc_ids=payload.filters.doc_ids, tags=payload.filters.tags)


def _format_sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("", response_model=QueryResponse)
async def query_rag(
    payload: QueryRequest,
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
) -> QueryResponse:
    """Run semantic retrieval scoped strictly to the verified session user."""
    conv_id = payload.conversation_id

    if conv_id is not None:
        try:
            async with db.session() as session:
                conv_repo = ConversationRepository(session)
                conv = await conv_repo.get(conv_id, user_id=user.id)
                if conv is None:
                    raise DocumentNotFoundError(f"Conversation '{conv_id}' not found.")
                await MessageRepository(session).add_message(
                    conversation_id=conv_id,
                    role="user",
                    content=payload.question.strip(),
                    status="complete",
                )
                await conv_repo.touch(conv_id, user_id=user.id, title_candidate=payload.question)
        except RAGError:
            raise
        except Exception as exc:
            raise classify_db_error(exc) from exc

    try:
        result = rag.query(
            payload.question,
            user_id=str(user.id),
            top_k=payload.top_k,
            score_threshold=payload.score_threshold,
            filters=_to_domain_filters(payload),
            include_snippets=payload.include_snippets,
        )
    except Exception as exc:
        if conv_id is not None:
            safe_err = exc.message if isinstance(exc, RAGError) else type(exc).__name__
            try:
                async with db.session() as session:
                    await MessageRepository(session).add_message(
                        conversation_id=conv_id,
                        role="assistant",
                        content="",
                        status="failed",
                        citation_warning=safe_err,
                    )
            except Exception:
                pass
        raise

    if conv_id is not None:
        try:
            async with db.session() as session:
                await MessageRepository(session).add_message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=result.answer,
                    status="complete",
                    citations=[s.model_dump() for s in result.sources],
                    model=result.model,
                    citation_status=result.citation_status,
                    citation_warning=result.citation_warning,
                    latency_ms=result.latency_ms,
                )
                await ConversationRepository(session).touch(conv_id, user_id=user.id)
        except Exception as exc:
            raise classify_db_error(exc) from exc

    return QueryResponse(
        answer=result.answer,
        sources=[SourceCitationResponse(**s.model_dump()) for s in result.sources],
        cited_indices=result.cited_indices,
        invalid_citation_indices=result.invalid_citation_indices,
        citation_status=result.citation_status,
        citation_warning=result.citation_warning,
        conversation_id=conv_id,
        model=result.model,
        usage=TokenUsageResponse(**result.usage.model_dump()),
        latency_ms=result.latency_ms,
    )


@router.post("/stream")
async def stream_query_rag(
    payload: QueryRequest,
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
) -> StreamingResponse:
    """Stream citations and tokens scoped strictly to the verified session user."""
    conv_id = payload.conversation_id

    if conv_id is not None:
        try:
            async with db.session() as session:
                conv_repo = ConversationRepository(session)
                conv = await conv_repo.get(conv_id, user_id=user.id)
                if conv is None:
                    raise DocumentNotFoundError(f"Conversation '{conv_id}' not found.")
                await MessageRepository(session).add_message(
                    conversation_id=conv_id,
                    role="user",
                    content=payload.question.strip(),
                    status="complete",
                )
                await conv_repo.touch(conv_id, user_id=user.id, title_candidate=payload.question)
        except RAGError:
            raise
        except Exception as exc:
            raise classify_db_error(exc) from exc

    async def event_stream() -> AsyncIterator[str]:
        accumulated: list[str] = []
        raw_sources: list[dict[str, Any]] = []
        completed = False
        failed = False
        done_meta: dict[str, Any] = {}
        err_message: str | None = None

        try:
            for event_name, event_data in rag.stream_query(
                payload.question,
                user_id=str(user.id),
                top_k=payload.top_k,
                score_threshold=payload.score_threshold,
                filters=_to_domain_filters(payload),
                include_snippets=payload.include_snippets,
            ):
                if event_name == "sources" and isinstance(event_data, list):
                    raw_sources = event_data
                    yield _format_sse(event_name, event_data)
                elif event_name == "token" and isinstance(event_data, dict):
                    text_delta = event_data.get("text")
                    if isinstance(text_delta, str):
                        accumulated.append(text_delta)
                    yield _format_sse(event_name, event_data)
                elif event_name == "done" and isinstance(event_data, dict):
                    completed = True
                    done_meta = dict(event_data)
                    if conv_id is not None:
                        done_meta["conversation_id"] = str(conv_id)
                    yield _format_sse(event_name, done_meta)
                elif event_name == "error" and isinstance(event_data, dict):
                    failed = True
                    err_message = str(event_data.get("message", "Generation failed."))
                    yield _format_sse(event_name, event_data)
                else:
                    yield _format_sse(event_name, event_data)
        except RAGError as exc:
            failed = True
            err_message = exc.message
            yield _format_sse("error", {"code": exc.code, "message": exc.message})
        finally:
            if conv_id is not None:
                answer_text = "".join(accumulated)
                if completed:
                    cited_set = set(done_meta.get("cited_indices") or [])
                    annotated_sources = [
                        {**src, "cited": src.get("index") in cited_set} for src in raw_sources
                    ]
                    msg_status = "complete"
                elif failed:
                    annotated_sources = raw_sources
                    msg_status = "failed"
                else:
                    annotated_sources = raw_sources
                    msg_status = "interrupted"

                try:
                    async with db.session() as session:
                        await MessageRepository(session).add_message(
                            conversation_id=conv_id,
                            role="assistant",
                            content=answer_text,
                            status=msg_status,
                            citations=annotated_sources,
                            model=done_meta.get("model"),
                            citation_status=done_meta.get("citation_status"),
                            citation_warning=done_meta.get("citation_warning") or err_message,
                            latency_ms=done_meta.get("latency_ms"),
                        )
                        await ConversationRepository(session).touch(conv_id, user_id=user.id)
                except Exception:
                    pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
