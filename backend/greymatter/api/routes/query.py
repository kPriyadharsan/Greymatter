"""Authenticated, owner-scoped RAG query & SSE streaming with shared chat quota guards."""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from greymatter.api.deps import (
    get_db_manager,
    get_quota_coordinator,
    get_rag_service,
    require_csrf,
    require_current_user,
)
from greymatter.api.schemas import (
    QueryRequest,
    QueryResponse,
    SourceCitationResponse,
    TokenUsageResponse,
)
from greymatter.db import DatabaseManager, classify_db_error
from greymatter.db.models import UserRecord
from greymatter.db.repositories import (
    ConversationRepository,
    DocumentRepository,
    MessageRepository,
)
from greymatter.rag import DocumentNotFoundError, QueryFilters, RAGError, RAGService
from greymatter.rag.quota import (
    QuotaCoordinator,
    chat_quota_limits,
    estimate_tokens,
    quota_error_from_reservation,
)

router = APIRouter(prefix="/api/v1/query", tags=["query"])
logger = logging.getLogger("greymatter.query")

_SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "X-Accel-Buffering": "no",
}
_STREAM_DONE = object()


async def _iterate_sync_stream(
    factory: Callable[[], Iterator[tuple[str, Any]]],
) -> AsyncIterator[tuple[str, Any]]:
    """Run a synchronous generator on a worker thread and yield items incrementally."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[object] = asyncio.Queue()
    stop_event = threading.Event()

    def _produce() -> None:
        iterator: Iterator[tuple[str, Any]] | None = None
        try:
            iterator = factory()
            for item in iterator:
                if stop_event.is_set():
                    break
                loop.call_soon_threadsafe(queue.put_nowait, ("item", item))
        except Exception as exc:
            if not stop_event.is_set():
                loop.call_soon_threadsafe(queue.put_nowait, ("error", exc))
        finally:
            close_fn = getattr(iterator, "close", None)
            if callable(close_fn):
                close_fn()
            loop.call_soon_threadsafe(queue.put_nowait, _STREAM_DONE)

    worker = loop.run_in_executor(None, _produce)
    try:
        while True:
            entry = await queue.get()
            if entry is _STREAM_DONE:
                break
            kind, value = entry  # type: ignore[misc]
            if kind == "error":
                raise value  # type: ignore[misc]
            yield value  # type: ignore[misc]
    finally:
        stop_event.set()
        if not worker.done():
            await asyncio.shield(worker)


def _to_domain_filters(payload: QueryRequest) -> QueryFilters | None:
    if payload.filters is None:
        return None
    return QueryFilters(doc_ids=payload.filters.doc_ids, tags=payload.filters.tags)


def _format_sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _estimate_chat_tokens(rag: RAGService, payload: QueryRequest) -> int:
    # Estimate prompt overhead + top_k chunk text + max output tokens conservatively.
    top_k = payload.top_k or rag.settings.default_top_k
    context_estimate = top_k * estimate_tokens("x" * rag.settings.chunk_size)
    return (
        estimate_tokens(payload.question)
        + context_estimate
        + rag.settings.gemini_chat_max_output_tokens
        + 250  # system prompt & XML framing overhead
    )


@router.post("", response_model=QueryResponse)
async def query_rag(
    payload: QueryRequest,
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
    quota: QuotaCoordinator = Depends(get_quota_coordinator),
) -> QueryResponse:
    """Run semantic retrieval & Gemini generation within shared chat RPM/TPM/RPD budgets."""
    conv_id = payload.conversation_id

    # Reserve chat quota BEFORE persisting user messages or calling Gemini.
    limits = chat_quota_limits(rag.settings)
    reservation = await quota.reserve_async(
        limits,
        requests=1,
        estimated_tokens=_estimate_chat_tokens(rag, payload),
    )
    if not reservation.allowed:
        raise quota_error_from_reservation(reservation, limits)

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

    # Authoritative active versions from Neon (NEVER fall back to user_id-only search).
    try:
        async with db.session() as session:
            retrieval_ctx = await DocumentRepository(session).get_active_retrieval_context(user.id)
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    try:
        result = await asyncio.to_thread(
            rag.query,
            payload.question,
            user_id=str(user.id),
            top_k=payload.top_k,
            score_threshold=payload.score_threshold,
            filters=_to_domain_filters(payload),
            include_snippets=payload.include_snippets,
            active_version_ids=retrieval_ctx.active_version_ids,
            active_version_by_doc=retrieval_ctx.active_version_by_doc,
            doc_metadata=retrieval_ctx.doc_metadata,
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
    quota: QuotaCoordinator = Depends(get_quota_coordinator),
) -> StreamingResponse:
    """Stream citations & tokens; emits sanitized pre-stream SSE error if quota is exhausted."""
    conv_id = payload.conversation_id

    limits = chat_quota_limits(rag.settings)
    reservation = await quota.reserve_async(
        limits,
        requests=1,
        estimated_tokens=_estimate_chat_tokens(rag, payload),
    )
    if not reservation.allowed:
        err = quota_error_from_reservation(reservation, limits)

        async def quota_error_stream() -> AsyncIterator[str]:
            yield _format_sse(
                "error",
                {
                    "code": err.code,
                    "message": err.message,
                    "retryable": True,
                    "retry_after_seconds": err.retry_after_seconds,
                },
            )

        return StreamingResponse(
            quota_error_stream(),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )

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

    # Authoritative active versions from Neon (NEVER fall back to user_id-only search).
    try:
        async with db.session() as session:
            retrieval_ctx = await DocumentRepository(session).get_active_retrieval_context(user.id)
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
            async for event_name, event_data in _iterate_sync_stream(
                lambda: rag.stream_query(
                    payload.question,
                    user_id=str(user.id),
                    top_k=payload.top_k,
                    score_threshold=payload.score_threshold,
                    filters=_to_domain_filters(payload),
                    include_snippets=payload.include_snippets,
                    active_version_ids=retrieval_ctx.active_version_ids,
                    active_version_by_doc=retrieval_ctx.active_version_by_doc,
                    doc_metadata=retrieval_ctx.doc_metadata,
                )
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
        except Exception as exc:
            failed = True
            err_message = "An unexpected error occurred while generating the answer."
            logger.warning("Unexpected SSE streaming error (%s)", type(exc).__name__)
            yield _format_sse("error", {"code": "GENERATION_ERROR", "message": err_message})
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
        headers=_SSE_HEADERS,
    )
