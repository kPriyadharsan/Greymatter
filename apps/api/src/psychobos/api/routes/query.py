"""Grounded RAG query and SSE streaming endpoints."""

from __future__ import annotations

import json
from collections.abc import Iterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from psychobos.api.deps import get_rag_service
from psychobos.api.schemas import (
    QueryRequest,
    QueryResponse,
    SourceCitationResponse,
    TokenUsageResponse,
)
from psychobos.rag import QueryFilters, RAGError, RAGService

router = APIRouter(prefix="/api/v1/query", tags=["query"])


def _to_domain_filters(payload: QueryRequest) -> QueryFilters | None:
    if payload.filters is None:
        return None
    return QueryFilters(doc_ids=payload.filters.doc_ids, tags=payload.filters.tags)


def _format_sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("", response_model=QueryResponse)
def query_rag(
    payload: QueryRequest,
    rag: RAGService = Depends(get_rag_service),
) -> QueryResponse:
    """Run semantic retrieval and return a grounded Gemini answer with citations."""
    result = rag.query(
        payload.question,
        top_k=payload.top_k,
        score_threshold=payload.score_threshold,
        filters=_to_domain_filters(payload),
        include_snippets=payload.include_snippets,
    )
    return QueryResponse(
        answer=result.answer,
        sources=[SourceCitationResponse(**s.model_dump()) for s in result.sources],
        cited_indices=result.cited_indices,
        invalid_citation_indices=result.invalid_citation_indices,
        citation_status=result.citation_status,
        citation_warning=result.citation_warning,
        model=result.model,
        usage=TokenUsageResponse(**result.usage.model_dump()),
        latency_ms=result.latency_ms,
    )


@router.post("/stream")
def stream_query_rag(
    payload: QueryRequest,
    rag: RAGService = Depends(get_rag_service),
) -> StreamingResponse:
    """Stream retrieval citations and generated answer tokens as Server-Sent Events."""

    def event_stream() -> Iterator[str]:
        try:
            for event_name, event_data in rag.stream_query(
                payload.question,
                top_k=payload.top_k,
                score_threshold=payload.score_threshold,
                filters=_to_domain_filters(payload),
                include_snippets=payload.include_snippets,
            ):
                yield _format_sse(event_name, event_data)
        except RAGError as exc:
            yield _format_sse("error", {"code": exc.code, "message": exc.message})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
