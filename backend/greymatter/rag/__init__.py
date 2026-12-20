"""Public interface of the Grey Matter RAG package."""

from greymatter.rag.citations import (
    CitationValidation,
    extract_citation_indices,
    validate_citations,
)
from greymatter.rag.exceptions import (
    ConfigurationError,
    DocumentNotFoundError,
    EmbeddingError,
    EmbeddingRateLimitError,
    FileTooLargeError,
    GenerationError,
    IngestionError,
    RAGError,
    UnsupportedFileTypeError,
    VectorStoreError,
)
from greymatter.rag.models import (
    SUPPORTED_EXTENSIONS,
    CitationStatus,
    DeleteDocumentResult,
    DocumentListResult,
    DocumentSummary,
    HealthStatus,
    IngestionResult,
    QueryFilters,
    QueryResult,
    SourceCitation,
    TokenUsage,
)
from greymatter.rag.service import RAGService

__all__ = [
    "CitationStatus",
    "CitationValidation",
    "ConfigurationError",
    "DeleteDocumentResult",
    "DocumentListResult",
    "DocumentNotFoundError",
    "DocumentSummary",
    "EmbeddingError",
    "EmbeddingRateLimitError",
    "FileTooLargeError",
    "GenerationError",
    "HealthStatus",
    "IngestionError",
    "IngestionResult",
    "QueryFilters",
    "QueryResult",
    "RAGError",
    "RAGService",
    "SUPPORTED_EXTENSIONS",
    "SourceCitation",
    "TokenUsage",
    "UnsupportedFileTypeError",
    "VectorStoreError",
    "extract_citation_indices",
    "validate_citations",
]
