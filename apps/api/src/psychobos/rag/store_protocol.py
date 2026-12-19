"""Shared protocol implemented by QdrantStore and MilvusStore."""

from __future__ import annotations

from typing import Protocol

from langchain_core.documents import Document

from psychobos.rag.models import DocumentListResult, DocumentSummary, QueryFilters


class VectorStoreProtocol(Protocol):
    """Common vector-store operations consumed by RAGService."""

    @property
    def collection_name(self) -> str: ...

    def ensure_collection(self) -> None: ...

    def add_documents(self, docs: list[Document], ids: list[str]) -> list[str]: ...

    def similarity_search_with_score(
        self,
        query: str,
        *,
        k: int,
        score_threshold: float | None = None,
        filters: QueryFilters | None = None,
    ) -> list[tuple[Document, float]]: ...

    def count_points(self) -> int: ...

    def get_document(self, doc_id: str) -> DocumentSummary | None: ...

    def list_documents(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        tag: str | None = None,
    ) -> DocumentListResult: ...

    def delete_stale_chunks(self, doc_id: str, keep_ids: set[str]) -> int: ...

    def delete_document(self, doc_id: str) -> int: ...

    def close(self) -> None: ...
