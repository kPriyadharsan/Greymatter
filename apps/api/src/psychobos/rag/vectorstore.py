"""Qdrant client & LangChain QdrantVectorStore wrapper with metadata CRUD."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient, models

from psychobos.core.config import Settings
from psychobos.rag.exceptions import VectorStoreError
from psychobos.rag.models import DocumentListResult, DocumentSummary, QueryFilters


def create_qdrant_client(settings: Settings) -> QdrantClient:
    """Instantiate a QdrantClient for memory, local disk, or server mode."""
    try:
        if settings.qdrant_mode == "memory":
            return QdrantClient(location=":memory:")
        if settings.qdrant_mode == "local":
            storage_path = Path(settings.qdrant_path)
            storage_path.mkdir(parents=True, exist_ok=True)
            return QdrantClient(path=str(storage_path))
        return QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
        )
    except Exception as exc:
        raise VectorStoreError(
            f"Failed to initialize Qdrant client in '{settings.qdrant_mode}' mode: {exc}"
        ) from exc


def build_qdrant_filter(filters: QueryFilters | None) -> models.Filter | None:
    """Convert domain QueryFilters into a Qdrant payload Filter."""
    if not filters:
        return None

    must: list[models.Condition] = []
    if filters.doc_ids:
        must.append(
            models.FieldCondition(
                key="metadata.doc_id",
                match=models.MatchAny(any=filters.doc_ids),
            )
        )
    if filters.tags:
        must.append(
            models.FieldCondition(
                key="metadata.tags",
                match=models.MatchAny(any=filters.tags),
            )
        )

    return models.Filter(must=must) if must else None


def _doc_id_filter(doc_id: str) -> models.Filter:
    return models.Filter(
        must=[
            models.FieldCondition(
                key="metadata.doc_id",
                match=models.MatchValue(value=doc_id),
            )
        ]
    )


def _parse_timestamp(raw: object) -> datetime:
    if isinstance(raw, str):
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            pass
    return datetime.now(UTC)


class QdrantStore:
    """Manages a single Qdrant collection behind clean domain operations."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: QdrantClient | None = None,
        embeddings: Embeddings | None = None,
        embeddings_factory: Callable[[], Embeddings] | None = None,
    ) -> None:
        self._settings = settings
        self._client = client or create_qdrant_client(settings)
        self._embeddings = embeddings
        self._embeddings_factory = embeddings_factory
        self._vector_store: QdrantVectorStore | None = None

    @property
    def collection_name(self) -> str:
        return self._settings.qdrant_collection

    def ensure_collection(self) -> None:
        """Create the target collection if missing and verify vector dimensions."""
        try:
            if not self._client.collection_exists(self.collection_name):
                self._client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=models.VectorParams(
                        size=self._settings.gemini_embedding_dim,
                        distance=models.Distance.COSINE,
                    ),
                )
                return

            info = self._client.get_collection(self.collection_name)
            vectors_cfg = info.config.params.vectors
            if isinstance(vectors_cfg, models.VectorParams):
                existing_dim = vectors_cfg.size
                if existing_dim != self._settings.gemini_embedding_dim:
                    raise VectorStoreError(
                        f"Collection '{self.collection_name}' has vector dim {existing_dim}, "
                        f"but GEMINI_EMBEDDING_DIM={self._settings.gemini_embedding_dim}. "
                        "Recreate the collection or update GEMINI_EMBEDDING_DIM."
                    )
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStoreError(
                f"Failed to verify collection '{self.collection_name}': {exc}"
            ) from exc

    def _get_vector_store(self) -> QdrantVectorStore:
        self.ensure_collection()
        if self._vector_store is None:
            if self._embeddings is None:
                if self._embeddings_factory is None:
                    raise VectorStoreError("No embeddings provider configured.")
                self._embeddings = self._embeddings_factory()
            self._vector_store = QdrantVectorStore(
                client=self._client,
                collection_name=self.collection_name,
                embedding=self._embeddings,
            )
        return self._vector_store

    def add_documents(self, docs: list[Document], ids: list[str]) -> list[str]:
        """Embed and upsert document chunks into Qdrant."""
        if not docs:
            return []
        vs = self._get_vector_store()
        try:
            return vs.add_documents(documents=docs, ids=ids)
        except Exception as exc:
            raise VectorStoreError(f"Failed to store document chunks in Qdrant: {exc}") from exc

    def similarity_search_with_score(
        self,
        query: str,
        *,
        k: int,
        score_threshold: float | None = None,
        filters: QueryFilters | None = None,
    ) -> list[tuple[Document, float]]:
        """Run semantic similarity search with optional threshold and payload filters."""
        vs = self._get_vector_store()
        qdrant_filter = build_qdrant_filter(filters)
        try:
            return vs.similarity_search_with_score(
                query=query,
                k=k,
                filter=qdrant_filter,
                score_threshold=score_threshold,
            )
        except Exception as exc:
            raise VectorStoreError(f"Vector similarity search failed: {exc}") from exc

    def count_points(self) -> int:
        """Return total number of vector points in the collection."""
        try:
            if not self._client.collection_exists(self.collection_name):
                return 0
            result = self._client.count(collection_name=self.collection_name, exact=True)
            return int(result.count)
        except Exception as exc:
            raise VectorStoreError(f"Failed to count Qdrant points: {exc}") from exc

    def get_document(self, doc_id: str) -> DocumentSummary | None:
        """Aggregate payload metadata for a single document ID."""
        if not self._client.collection_exists(self.collection_name):
            return None

        flt = _doc_id_filter(doc_id)
        try:
            count_res = self._client.count(
                collection_name=self.collection_name,
                count_filter=flt,
                exact=True,
            )
            if count_res.count == 0:
                return None

            points, _ = self._client.scroll(
                collection_name=self.collection_name,
                scroll_filter=flt,
                limit=1,
                with_payload=True,
                with_vectors=False,
            )
        except Exception as exc:
            raise VectorStoreError(f"Failed to fetch document '{doc_id}': {exc}") from exc

        if not points:
            return None

        meta = (points[0].payload or {}).get("metadata") or {}
        return DocumentSummary(
            doc_id=doc_id,
            filename=str(meta.get("filename", "unknown")),
            file_type=str(meta.get("file_type", "unknown")),
            content_hash=str(meta.get("content_hash", "")),
            source=str(meta.get("source", "")),
            chunk_count=int(count_res.count),
            page_count=meta.get("page_count"),
            tags=list(meta.get("tags") or []),
            ingested_at=_parse_timestamp(meta.get("ingested_at")),
        )

    def list_documents(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        tag: str | None = None,
    ) -> DocumentListResult:
        """Scroll collection payloads and aggregate unique documents with pagination."""
        if not self._client.collection_exists(self.collection_name):
            return DocumentListResult(items=[], total=0, limit=limit, offset=offset)

        scroll_filter: models.Filter | None = None
        if tag:
            scroll_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="metadata.tags",
                        match=models.MatchValue(value=tag),
                    )
                ]
            )

        docs_map: dict[str, DocumentSummary] = {}
        next_offset: models.PointId | None = None

        try:
            while True:
                points, next_offset = self._client.scroll(
                    collection_name=self.collection_name,
                    scroll_filter=scroll_filter,
                    limit=256,
                    offset=next_offset,
                    with_payload=True,
                    with_vectors=False,
                )
                for point in points:
                    meta = (point.payload or {}).get("metadata") or {}
                    doc_id = meta.get("doc_id")
                    if not doc_id:
                        continue
                    existing = docs_map.get(doc_id)
                    if existing is None:
                        docs_map[doc_id] = DocumentSummary(
                            doc_id=str(doc_id),
                            filename=str(meta.get("filename", "unknown")),
                            file_type=str(meta.get("file_type", "unknown")),
                            content_hash=str(meta.get("content_hash", "")),
                            source=str(meta.get("source", "")),
                            chunk_count=1,
                            page_count=meta.get("page_count"),
                            tags=list(meta.get("tags") or []),
                            ingested_at=_parse_timestamp(meta.get("ingested_at")),
                        )
                    else:
                        existing.chunk_count += 1

                if next_offset is None:
                    break
        except Exception as exc:
            raise VectorStoreError(f"Failed to list documents from Qdrant: {exc}") from exc

        ordered = sorted(docs_map.values(), key=lambda d: d.ingested_at, reverse=True)
        total = len(ordered)
        page_items = ordered[offset : offset + limit]
        return DocumentListResult(items=page_items, total=total, limit=limit, offset=offset)

    def delete_stale_chunks(self, doc_id: str, keep_ids: set[str]) -> int:
        """Delete points for ``doc_id`` whose IDs are not in ``keep_ids``."""
        if not self._client.collection_exists(self.collection_name):
            return 0

        flt = _doc_id_filter(doc_id)
        stale_ids: list[str] = []
        next_offset: models.PointId | None = None

        try:
            while True:
                points, next_offset = self._client.scroll(
                    collection_name=self.collection_name,
                    scroll_filter=flt,
                    limit=256,
                    offset=next_offset,
                    with_payload=False,
                    with_vectors=False,
                )
                for point in points:
                    pid = str(point.id)
                    if pid not in keep_ids:
                        stale_ids.append(pid)
                if next_offset is None:
                    break

            if not stale_ids:
                return 0

            self._client.delete(
                collection_name=self.collection_name,
                points_selector=models.PointIdsList(points=stale_ids),
                wait=True,
            )
            return len(stale_ids)
        except Exception as exc:
            raise VectorStoreError(
                f"Failed to clean stale chunks for document '{doc_id}': {exc}"
            ) from exc

    def delete_document(self, doc_id: str) -> int:
        """Delete all vector points belonging to ``doc_id`` and return deleted count."""
        if not self._client.collection_exists(self.collection_name):
            return 0

        flt = _doc_id_filter(doc_id)
        try:
            count_res = self._client.count(
                collection_name=self.collection_name,
                count_filter=flt,
                exact=True,
            )
            deleted = int(count_res.count)
            if deleted == 0:
                return 0
            self._client.delete(
                collection_name=self.collection_name,
                points_selector=models.FilterSelector(filter=flt),
                wait=True,
            )
            return deleted
        except Exception as exc:
            raise VectorStoreError(f"Failed to delete document '{doc_id}': {exc}") from exc

    def close(self) -> None:
        """Close the underlying Qdrant client cleanly."""
        with contextlib.suppress(Exception):
            self._client.close()
