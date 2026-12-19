"""Pure domain models for the RAG package (independent of FastAPI and LangChain types)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".txt", ".md"})


class DocumentSummary(BaseModel):
    """Metadata summary for an indexed document."""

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


class DocumentListResult(BaseModel):
    """Paginated list of indexed documents."""

    items: list[DocumentSummary]
    total: int
    limit: int
    offset: int


class IngestionResult(BaseModel):
    """Outcome of ingesting a single document."""

    doc_id: str
    filename: str
    file_type: str
    content_hash: str
    chunk_count: int
    page_count: int | None = None
    tags: list[str] = Field(default_factory=list)
    status: Literal["indexed", "skipped"]
    ingested_at: datetime


class DeleteDocumentResult(BaseModel):
    """Outcome of deleting a document and its vectors."""

    doc_id: str
    deleted_chunks: int


class QueryFilters(BaseModel):
    """Optional metadata filters applied during vector retrieval."""

    doc_ids: list[str] | None = None
    tags: list[str] | None = None


CitationStatus = Literal["cited", "uncited", "no_sources", "invalid_citations"]


class SourceCitation(BaseModel):
    """A single retrieved chunk mapped to a 1-based citation index."""

    index: int
    source_id: str = ""
    doc_id: str
    filename: str
    page: int | None = None
    chunk_index: int
    score: float
    snippet: str | None = None
    cited: bool = False


class TokenUsage(BaseModel):
    """Token counts returned by the chat model when available."""

    input_tokens: int | None = None
    output_tokens: int | None = None


class QueryResult(BaseModel):
    """Complete result for a non-streaming RAG query with validated citations."""

    answer: str
    sources: list[SourceCitation]
    cited_indices: list[int] = Field(default_factory=list)
    invalid_citation_indices: list[int] = Field(default_factory=list)
    citation_status: CitationStatus = "no_sources"
    citation_warning: str | None = None
    model: str
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: int


class HealthStatus(BaseModel):
    """Zilliz Cloud and Gemini configuration status (never includes secrets)."""

    status: Literal["ok", "degraded"]
    provider: str = "Zilliz Cloud"
    collection: str
    ready: bool
    vector_dim: int | None = None
    points_count: int | None = None
    chat_model: str
    embedding_model: str
    embedding_dim: int
    gemini_configured: bool = False
    detail: str | None = None
