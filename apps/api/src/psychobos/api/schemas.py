"""Pydantic DTOs for FastAPI requests and responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorBody


class QdrantHealth(BaseModel):
    mode: str
    collection: str
    ready: bool
    points_count: int | None = None
    detail: str | None = None


class ModelsHealth(BaseModel):
    chat: str
    embedding: str
    embedding_dim: int


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    vector_store_provider: str = "qdrant"
    gemini_configured: bool = False
    qdrant: QdrantHealth
    models: ModelsHealth


class DocumentSummaryResponse(BaseModel):
    doc_id: str
    filename: str
    file_type: str
    content_hash: str
    source: str
    chunk_count: int
    page_count: int | None = None
    tags: list[str] = Field(default_factory=list)
    ingested_at: datetime


class DocumentUploadResponse(BaseModel):
    doc_id: str
    filename: str
    file_type: str
    content_hash: str
    chunk_count: int
    page_count: int | None = None
    tags: list[str] = Field(default_factory=list)
    status: Literal["indexed", "skipped"]
    ingested_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentSummaryResponse]
    total: int
    limit: int
    offset: int


class DeleteDocumentResponse(BaseModel):
    doc_id: str
    deleted_chunks: int


class QueryFiltersRequest(BaseModel):
    doc_ids: list[str] | None = None
    tags: list[str] | None = None


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    top_k: int | None = Field(default=None, gt=0, le=50)
    score_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    filters: QueryFiltersRequest | None = None
    include_snippets: bool = True


class SourceCitationResponse(BaseModel):
    index: int
    source_id: str = ""
    doc_id: str
    filename: str
    page: int | None = None
    chunk_index: int
    score: float
    snippet: str | None = None
    cited: bool = False


class TokenUsageResponse(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None


class QueryResponse(BaseModel):
    answer: str
    sources: list[SourceCitationResponse]
    cited_indices: list[int] = Field(default_factory=list)
    invalid_citation_indices: list[int] = Field(default_factory=list)
    citation_status: Literal["cited", "uncited", "no_sources", "invalid_citations"] = "no_sources"
    citation_warning: str | None = None
    model: str
    usage: TokenUsageResponse
    latency_ms: int
