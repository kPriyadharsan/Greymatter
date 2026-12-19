"""Pydantic DTOs for FastAPI requests and responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorBody


class VectorDbHealth(BaseModel):
    provider: str
    collection: str
    ready: bool
    vector_dim: int | None = None
    points_count: int | None = None
    detail: str | None = None


class DatabaseHealth(BaseModel):
    provider: str = "PostgreSQL"
    ready: bool
    migrations_ready: bool
    server_version: str | None = None
    detail: str | None = None


class ModelsHealth(BaseModel):
    chat: str
    embedding: str
    embedding_dim: int


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    gemini_configured: bool = False
    vector_db: VectorDbHealth
    database: DatabaseHealth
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
    status: str = "indexed"
    file_size_bytes: int | None = None
    active_version_id: str | None = None
    last_error: str | None = None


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
    conversation_id: UUID | None = None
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
    conversation_id: UUID | None = None
    model: str
    usage: TokenUsageResponse
    latency_ms: int


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ConversationSummaryResponse(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    items: list[ConversationSummaryResponse]
    total: int
    limit: int
    offset: int


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sequence: int
    role: Literal["user", "assistant"]
    content: str
    status: Literal["complete", "interrupted", "failed"]
    citations: list[SourceCitationResponse] = Field(default_factory=list)
    model: str | None = None
    citation_status: str | None = None
    citation_warning: str | None = None
    latency_ms: int | None = None
    created_at: datetime


class ConversationDetailResponse(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime
    messages: list[MessageResponse] = Field(default_factory=list)


class DeleteConversationResponse(BaseModel):
    id: UUID
    deleted: bool


class AuthUserResponse(BaseModel):
    id: UUID
    email: str
    email_verified: bool
    display_name: str
    picture_url: str | None = None


class AuthMeResponse(BaseModel):
    authenticated: bool
    oauth_configured: bool = False
    user: AuthUserResponse | None = None
    csrf_token: str | None = None


class LogoutResponse(BaseModel):
    logged_out: bool
