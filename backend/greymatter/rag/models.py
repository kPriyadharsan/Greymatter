"""Pure domain models for the RAG package (independent of FastAPI and LangChain types)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".txt", ".md"})

DocumentCategory = Literal["Book", "Research Paper", "Notes", "Documentation", "Other"]
DOCUMENT_CATEGORY_VALUES: tuple[str, ...] = (
    "Book",
    "Research Paper",
    "Notes",
    "Documentation",
    "Other",
)


class DocumentSummary(BaseModel):
    """Metadata summary for an indexed library document."""

    doc_id: str
    title: str = ""
    author: str | None = None
    subtitle: str | None = None
    category: str = "Other"
    publication_year: int | None = None
    description: str | None = None
    filename: str
    file_type: str
    content_hash: str
    source: str
    chunk_count: int
    page_count: int | None = None
    tags: list[str] = Field(default_factory=list)
    ingested_at: datetime
    created_at: datetime | None = None
    updated_at: datetime | None = None
    status: str = "indexed"
    file_size_bytes: int | None = None
    active_version_id: str | None = None
    active_version_number: int | None = None
    version_count: int = 0
    last_error: str | None = None


class DocumentVersionSummary(BaseModel):
    """Metadata summary for a single document ingestion version."""

    id: str
    doc_id: str
    version_number: int
    filename: str
    content_hash: str
    file_size_bytes: int
    page_count: int | None = None
    chunk_count: int
    embedding_model: str | None = None
    chunking_config: dict[str, Any] = Field(default_factory=dict)
    text_bytes: int = 0
    embedding_bytes: int = 0
    status: str
    is_active: bool = False
    created_at: datetime
    completed_at: datetime | None = None
    last_error: str | None = None


class StorageSummary(BaseModel):
    """Per-user estimated storage usage summary (derived from Neon metadata)."""

    documents_count: int
    active_versions_count: int
    previous_versions_count: int
    failed_versions_count: int
    active_chunks_count: int
    estimated_text_bytes: int
    estimated_embedding_bytes: int
    estimated_total_bytes: int
    embedding_dim: int
    bytes_per_float: int = 4
    is_estimate: bool = True


class DocumentListResult(BaseModel):
    """Paginated list of indexed documents."""

    items: list[DocumentSummary]
    total: int
    limit: int
    offset: int


class IngestionResult(BaseModel):
    """Outcome of ingesting a single document version."""

    doc_id: str
    version_id: str | None = None
    filename: str
    file_type: str
    content_hash: str
    chunk_count: int
    page_count: int | None = None
    text_bytes: int = 0
    embedding_bytes: int = 0
    embedding_model: str | None = None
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
    version_id: str | None = None
    title: str | None = None
    author: str | None = None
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
