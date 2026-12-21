"""Zilliz Cloud (Milvus) vector store backed by pymilvus.MilvusClient."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from pymilvus import DataType, MilvusClient

from greymatter.core.config import Settings, is_configured_value
from greymatter.rag.embeddings_runner import (
    embed_documents_batched,
    embed_documents_batched_async,
)
from greymatter.rag.exceptions import ConfigurationError, VectorStoreError
from greymatter.rag.models import DocumentListResult, DocumentSummary, QueryFilters
from greymatter.rag.quota import QuotaCoordinator

logger = logging.getLogger("greymatter.milvus")
_VERSION_FILTER_BATCH_SIZE = 100


def _sanitized_milvus_error(action: str, exc: Exception) -> VectorStoreError:
    """Log only exception type internally; return a safe redacted VectorStoreError."""
    logger.warning("Milvus %s failed (%s)", action, type(exc).__name__)
    return VectorStoreError(f"Vector store error while {action}.")

_OUTPUT_FIELDS = [
    "id",
    "text",
    "doc_id",
    "version_id",
    "user_id",
    "filename",
    "file_type",
    "content_hash",
    "source",
    "chunk_index",
    "page",
    "page_count",
    "tags",
    "ingested_at",
]


def _escape_milvus_str(value: str) -> str:
    """Escape a string literal safely for use inside Milvus filter expressions."""
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _user_id_expr(user_id: str) -> str:
    return f'user_id == "{_escape_milvus_str(user_id)}"'


def _doc_id_expr(doc_id: str, *, user_id: str | None = None) -> str:
    base = f'doc_id == "{_escape_milvus_str(doc_id)}"'
    if user_id:
        return f"{_user_id_expr(user_id)} and {base}"
    return base


def _doc_version_expr(doc_id: str, version_id: str, *, user_id: str | None = None) -> str:
    base = (
        f'doc_id == "{_escape_milvus_str(doc_id)}" and '
        f'version_id == "{_escape_milvus_str(version_id)}"'
    )
    if user_id:
        return f"{_user_id_expr(user_id)} and {base}"
    return base


def build_milvus_filter(
    filters: QueryFilters | None = None,
    *,
    user_id: str | None = None,
    version_ids: list[str] | None = None,
) -> str | None:
    """Convert owner ``user_id``, active ``version_ids``, and QueryFilters into Milvus expr."""
    clauses: list[str] = []
    if user_id:
        clauses.append(_user_id_expr(user_id))
    if version_ids is not None:
        quoted_vers = ", ".join(f'"{_escape_milvus_str(v)}"' for v in version_ids)
        clauses.append(f"version_id in [{quoted_vers}]")
    if filters and filters.doc_ids:
        quoted = ", ".join(f'"{_escape_milvus_str(d)}"' for d in filters.doc_ids)
        clauses.append(f"doc_id in [{quoted}]")
    if filters and filters.tags:
        tags_json = json.dumps(filters.tags)
        clauses.append(f"json_contains_any(tags, {tags_json})")

    return " and ".join(clauses) if clauses else None


def _parse_timestamp(raw: object) -> datetime:
    if isinstance(raw, str):
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            pass
    return datetime.now(UTC)


def create_milvus_client(settings: Settings) -> MilvusClient:
    """Create a MilvusClient connected to Zilliz Cloud without mutating the URI."""
    if not is_configured_value(settings.zilliz_cloud_uri):
        raise ConfigurationError(
            "ZILLIZ_CLOUD_URI is missing or still set to a placeholder. "
            "Set it in your .env file to the public endpoint from Zilliz Cloud."
        )
    if not is_configured_value(settings.zilliz_cloud_token):
        raise ConfigurationError(
            "ZILLIZ_CLOUD_TOKEN is missing or still set to a placeholder. "
            "Set it in your .env file to your Zilliz Cloud API key."
        )

    assert settings.zilliz_cloud_uri is not None
    assert settings.zilliz_cloud_token is not None

    try:
        return MilvusClient(
            uri=settings.zilliz_cloud_uri.strip(),
            token=settings.zilliz_cloud_token.strip(),
            timeout=30,
        )
    except Exception as exc:
        raise VectorStoreError(
            f"Failed to connect to Zilliz Cloud (Milvus): {type(exc).__name__}"
        ) from exc


class MilvusStore:
    """Manages a single Zilliz Cloud / Milvus collection using COSINE similarity."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: Any | None = None,
        embeddings: Embeddings | None = None,
        embeddings_factory: Callable[[], Embeddings] | None = None,
        quota_coordinator: QuotaCoordinator | None = None,
    ) -> None:
        self._settings = settings
        self._client = client
        self._embeddings = embeddings
        self._embeddings_factory = embeddings_factory
        self._quota_coordinator = quota_coordinator

    def set_quota_coordinator(self, coordinator: QuotaCoordinator) -> None:
        self._quota_coordinator = coordinator

    @property
    def collection_name(self) -> str:
        return self._settings.milvus_collection_name

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = create_milvus_client(self._settings)
        return self._client

    def _get_embeddings(self) -> Embeddings:
        if self._embeddings is None:
            if self._embeddings_factory is None:
                raise VectorStoreError("No embeddings provider configured.")
            self._embeddings = self._embeddings_factory()
        return self._embeddings

    def get_vector_dim(self) -> int | None:
        """Return the active collection's configured vector dimension, if available."""
        client = self._get_client()
        try:
            if not client.has_collection(collection_name=self.collection_name):
                return None
            info = client.describe_collection(collection_name=self.collection_name)
            for field in info.get("fields", []):
                if field.get("name") == "vector":
                    dim = field.get("params", {}).get("dim")
                    return int(dim) if dim is not None else None
        except Exception:
            return None
        return None

    def ensure_collection(self) -> None:
        """Create the collection if missing and verify vector dimension compatibility."""
        client = self._get_client()
        try:
            if not client.has_collection(collection_name=self.collection_name):
                schema = client.create_schema(auto_id=False, enable_dynamic_field=True)
                schema.add_field(
                    field_name="id",
                    datatype=DataType.VARCHAR,
                    is_primary=True,
                    max_length=128,
                )
                schema.add_field(
                    field_name="vector",
                    datatype=DataType.FLOAT_VECTOR,
                    dim=self._settings.gemini_embedding_dim,
                )
                schema.add_field(
                    field_name="text",
                    datatype=DataType.VARCHAR,
                    max_length=65535,
                )
                schema.add_field(
                    field_name="doc_id",
                    datatype=DataType.VARCHAR,
                    max_length=128,
                )
                schema.add_field(
                    field_name="version_id",
                    datatype=DataType.VARCHAR,
                    max_length=64,
                    nullable=True,
                )
                schema.add_field(
                    field_name="user_id",
                    datatype=DataType.VARCHAR,
                    max_length=128,
                    nullable=True,
                )
                schema.add_field(
                    field_name="filename",
                    datatype=DataType.VARCHAR,
                    max_length=512,
                )
                schema.add_field(
                    field_name="file_type",
                    datatype=DataType.VARCHAR,
                    max_length=32,
                )
                schema.add_field(
                    field_name="content_hash",
                    datatype=DataType.VARCHAR,
                    max_length=128,
                )
                schema.add_field(
                    field_name="source",
                    datatype=DataType.VARCHAR,
                    max_length=1024,
                )
                schema.add_field(field_name="chunk_index", datatype=DataType.INT64)
                schema.add_field(field_name="page", datatype=DataType.INT64, nullable=True)
                schema.add_field(field_name="page_count", datatype=DataType.INT64, nullable=True)
                schema.add_field(field_name="tags", datatype=DataType.JSON)
                schema.add_field(
                    field_name="ingested_at",
                    datatype=DataType.VARCHAR,
                    max_length=64,
                )

                index_params = client.prepare_index_params()
                index_params.add_index(
                    field_name="vector",
                    index_type="AUTOINDEX",
                    metric_type="COSINE",
                )

                client.create_collection(
                    collection_name=self.collection_name,
                    schema=schema,
                    index_params=index_params,
                )
                return

            info = client.describe_collection(collection_name=self.collection_name)
            field_names = {f.get("name") for f in info.get("fields", [])}
            for field in info.get("fields", []):
                if field.get("name") == "vector":
                    existing_dim = field.get("params", {}).get("dim")
                    if existing_dim is not None and int(existing_dim) != (
                        self._settings.gemini_embedding_dim
                    ):
                        raise VectorStoreError(
                            f"Collection '{self.collection_name}' has vector dim {existing_dim}, "
                            f"but GEMINI_EMBEDDING_DIM={self._settings.gemini_embedding_dim}. "
                            "Do not modify the existing collection in place; create a new "
                            "collection or update GEMINI_EMBEDDING_DIM."
                        )
            # Non-destructive schema upgrades if an older collection lacks nullable columns.
            for col_name, max_len in (("user_id", 128), ("version_id", 64)):
                if col_name not in field_names:
                    if not hasattr(client, "add_collection_field"):
                        raise VectorStoreError(
                            f"Collection '{self.collection_name}' lacks required '{col_name}' "
                            "field and this client cannot add it non-destructively."
                        )
                    client.add_collection_field(
                        collection_name=self.collection_name,
                        field_name=col_name,
                        data_type=DataType.VARCHAR,
                        max_length=max_len,
                        nullable=True,
                    )
        except (VectorStoreError, ConfigurationError):
            raise
        except Exception as exc:
            raise _sanitized_milvus_error("verifying collection schema", exc) from exc

    def _build_rows(
        self,
        docs: list[Document],
        ids: list[str],
        vectors: list[list[float]],
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for point_id, doc, vector in zip(ids, docs, vectors, strict=True):
            if len(doc.page_content.encode("utf-8")) > 65535:
                raise VectorStoreError(
                    "Chunk text exceeds Milvus VARCHAR max length of 65,535 bytes. "
                    "Reduce CHUNK_SIZE in configuration."
                )
            meta = doc.metadata or {}
            rows.append(
                {
                    "id": point_id,
                    "vector": vector,
                    "text": doc.page_content,
                    "doc_id": str(meta.get("doc_id", "")),
                    "version_id": str(meta["version_id"]) if meta.get("version_id") else None,
                    "user_id": str(meta["user_id"]) if meta.get("user_id") else None,
                    "filename": str(meta.get("filename", "unknown")),
                    "file_type": str(meta.get("file_type", "unknown")),
                    "content_hash": str(meta.get("content_hash", "")),
                    "source": str(meta.get("source", "")),
                    "chunk_index": int(meta.get("chunk_index", 0)),
                    "page": meta.get("page"),
                    "page_count": meta.get("page_count"),
                    "tags": list(meta.get("tags") or []),
                    "ingested_at": str(meta.get("ingested_at") or datetime.now(UTC).isoformat()),
                }
            )
        return rows

    def add_documents(self, docs: list[Document], ids: list[str]) -> list[str]:
        """Embed chunks in paced, retry-aware batches and validate before upserting."""
        if not docs:
            return []
        self.ensure_collection()
        client = self._get_client()
        embeddings = self._get_embeddings()

        texts = [doc.page_content for doc in docs]
        vectors, _stats = embed_documents_batched(
            embeddings,
            texts,
            settings=self._settings,
            quota_coordinator=self._quota_coordinator,
        )

        rows = self._build_rows(docs, ids, vectors)
        try:
            client.upsert(collection_name=self.collection_name, data=rows)
            return ids
        except Exception as exc:
            raise _sanitized_milvus_error("upserting document chunks", exc) from exc

    async def aadd_documents(
        self,
        docs: list[Document],
        ids: list[str],
        *,
        allow_local_fallback: bool | None = None,
    ) -> list[str]:
        """Async embed + upsert using shared Neon ``reserve_async`` without event-loop blocks."""
        if not docs:
            return []
        await asyncio.to_thread(self.ensure_collection)
        client = self._get_client()
        embeddings = self._get_embeddings()

        texts = [doc.page_content for doc in docs]
        vectors, _stats = await embed_documents_batched_async(
            embeddings,
            texts,
            settings=self._settings,
            quota_coordinator=self._quota_coordinator,
            allow_local_fallback=allow_local_fallback,
        )

        rows = self._build_rows(docs, ids, vectors)
        try:
            await asyncio.to_thread(
                client.upsert,
                collection_name=self.collection_name,
                data=rows,
            )
            return ids
        except Exception as exc:
            raise _sanitized_milvus_error("upserting document chunks", exc) from exc

    def similarity_search_with_score(
        self,
        query: str,
        *,
        user_id: str,
        k: int,
        score_threshold: float | None = None,
        filters: QueryFilters | None = None,
        active_version_ids: list[str] | None = None,
    ) -> list[tuple[Document, float]]:
        """Run COSINE similarity search strictly scoped to ``user_id`` and active versions."""
        uid = user_id.strip() if user_id else ""
        if not uid:
            raise VectorStoreError(
                "Refusing to run vector search without a verified owner user_id."
            )

        # Fail closed: if active versions were queried from Neon and are empty, never search!
        allowed_versions: set[str] | None = None
        version_batches: list[list[str] | None]
        if active_version_ids is not None:
            cleaned_versions = list(
                dict.fromkeys(v.strip() for v in active_version_ids if v.strip())
            )
            if not cleaned_versions:
                return []
            allowed_versions = set(cleaned_versions)
            version_batches = [
                cleaned_versions[i : i + _VERSION_FILTER_BATCH_SIZE]
                for i in range(0, len(cleaned_versions), _VERSION_FILTER_BATCH_SIZE)
            ]
        else:
            version_batches = [None]

        self.ensure_collection()
        client = self._get_client()
        embeddings = self._get_embeddings()

        query_vec = embeddings.embed_query(query)
        results: list[tuple[Document, float]] = []
        seen_ids: set[str] = set()

        try:
            for batch in version_batches:
                expr = build_milvus_filter(filters, user_id=uid, version_ids=batch)
                assert expr is not None
                raw_results = client.search(
                    collection_name=self.collection_name,
                    data=[query_vec],
                    limit=k,
                    output_fields=_OUTPUT_FIELDS,
                    filter=expr,
                )
                hits = raw_results[0] if raw_results else []
                for hit in hits:
                    hit_id = str(hit.get("id", ""))
                    if hit_id and hit_id in seen_ids:
                        continue
                    score = float(hit.get("distance", 0.0))
                    if score_threshold is not None and score < score_threshold:
                        continue
                    entity = hit.get("entity") or {}
                    # Defense-in-depth: never return unowned or inactive-version chunks.
                    if entity.get("user_id") != uid:
                        continue
                    entity_version = entity.get("version_id")
                    if allowed_versions is not None and entity_version not in allowed_versions:
                        continue
                    if hit_id:
                        seen_ids.add(hit_id)
                    metadata = {
                        "doc_id": entity.get("doc_id", ""),
                        "version_id": entity_version,
                        "user_id": entity.get("user_id"),
                        "filename": entity.get("filename", "unknown"),
                        "file_type": entity.get("file_type", "unknown"),
                        "content_hash": entity.get("content_hash", ""),
                        "source": entity.get("source", ""),
                        "chunk_index": entity.get("chunk_index", 0),
                        "page": entity.get("page"),
                        "page_count": entity.get("page_count"),
                        "tags": list(entity.get("tags") or []),
                        "ingested_at": entity.get("ingested_at"),
                    }
                    doc = Document(page_content=str(entity.get("text", "")), metadata=metadata)
                    results.append((doc, score))
        except Exception as exc:
            raise _sanitized_milvus_error("running similarity search", exc) from exc

        results.sort(key=lambda item: item[1], reverse=True)
        return results[:k]

    def count_points(self) -> int:
        """Return total number of stored chunks in the collection."""
        client = self._get_client()
        try:
            if not client.has_collection(collection_name=self.collection_name):
                return 0
            stats = client.get_collection_stats(collection_name=self.collection_name)
            return int(stats.get("row_count", 0))
        except Exception as exc:
            raise _sanitized_milvus_error("reading collection stats", exc) from exc

    def get_document(self, doc_id: str, *, user_id: str | None = None) -> DocumentSummary | None:
        """Aggregate chunk metadata for a single document ID (scoped if user_id set)."""
        client = self._get_client()
        try:
            if not client.has_collection(collection_name=self.collection_name):
                return None
            rows = client.query(
                collection_name=self.collection_name,
                filter=_doc_id_expr(doc_id, user_id=user_id),
                output_fields=_OUTPUT_FIELDS,
                limit=16384,
            )
        except Exception as exc:
            raise _sanitized_milvus_error("querying document metadata", exc) from exc

        if not rows:
            return None

        first = rows[0]
        return DocumentSummary(
            doc_id=doc_id,
            filename=str(first.get("filename", "unknown")),
            file_type=str(first.get("file_type", "unknown")),
            content_hash=str(first.get("content_hash", "")),
            source=str(first.get("source", "")),
            chunk_count=len(rows),
            page_count=first.get("page_count"),
            tags=list(first.get("tags") or []),
            ingested_at=_parse_timestamp(first.get("ingested_at")),
        )

    def list_documents(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        tag: str | None = None,
    ) -> DocumentListResult:
        """Query collection metadata and aggregate unique documents with pagination."""
        client = self._get_client()
        try:
            if not client.has_collection(collection_name=self.collection_name):
                return DocumentListResult(items=[], total=0, limit=limit, offset=offset)
            expr = f"json_contains_any(tags, {json.dumps([tag])})" if tag else ""
            rows = client.query(
                collection_name=self.collection_name,
                filter=expr,
                output_fields=_OUTPUT_FIELDS,
                limit=16384,
            )
        except Exception as exc:
            raise _sanitized_milvus_error("listing documents", exc) from exc

        docs_map: dict[str, DocumentSummary] = {}
        for row in rows:
            doc_id = row.get("doc_id")
            if not doc_id:
                continue
            key = str(doc_id)
            existing = docs_map.get(key)
            if existing is None:
                docs_map[key] = DocumentSummary(
                    doc_id=key,
                    filename=str(row.get("filename", "unknown")),
                    file_type=str(row.get("file_type", "unknown")),
                    content_hash=str(row.get("content_hash", "")),
                    source=str(row.get("source", "")),
                    chunk_count=1,
                    page_count=row.get("page_count"),
                    tags=list(row.get("tags") or []),
                    ingested_at=_parse_timestamp(row.get("ingested_at")),
                )
            else:
                existing.chunk_count += 1

        ordered = sorted(docs_map.values(), key=lambda d: d.ingested_at, reverse=True)
        total = len(ordered)
        return DocumentListResult(
            items=ordered[offset : offset + limit],
            total=total,
            limit=limit,
            offset=offset,
        )

    def delete_stale_chunks(
        self,
        doc_id: str,
        keep_ids: set[str],
        *,
        user_id: str | None = None,
    ) -> int:
        """Delete chunks for ``doc_id`` whose IDs are not in ``keep_ids``."""
        client = self._get_client()
        try:
            if not client.has_collection(collection_name=self.collection_name):
                return 0
            rows = client.query(
                collection_name=self.collection_name,
                filter=_doc_id_expr(doc_id, user_id=user_id),
                output_fields=["id"],
                limit=16384,
            )
            stale_ids = [str(r["id"]) for r in rows if str(r["id"]) not in keep_ids]
            if not stale_ids:
                return 0
            client.delete(collection_name=self.collection_name, ids=stale_ids)
            return len(stale_ids)
        except Exception as exc:
            raise _sanitized_milvus_error("deleting stale chunks", exc) from exc

    def delete_version_vectors(
        self,
        doc_id: str,
        version_id: str,
        *,
        user_id: str | None = None,
    ) -> int:
        """Delete only the vectors belonging to a specific ``version_id`` of ``doc_id``."""
        client = self._get_client()
        flt = _doc_version_expr(doc_id, version_id, user_id=user_id)
        try:
            if not client.has_collection(collection_name=self.collection_name):
                return 0
            rows = client.query(
                collection_name=self.collection_name,
                filter=flt,
                output_fields=["id"],
                limit=16384,
            )
            if not rows:
                return 0
            client.delete(collection_name=self.collection_name, filter=flt)
            return len(rows)
        except Exception as exc:
            raise _sanitized_milvus_error("deleting version vectors", exc) from exc

    def delete_document(self, doc_id: str, *, user_id: str | None = None) -> int:
        """Delete all chunks belonging to ``doc_id`` (and ``user_id`` when provided)."""
        client = self._get_client()
        flt = _doc_id_expr(doc_id, user_id=user_id)
        try:
            if not client.has_collection(collection_name=self.collection_name):
                return 0
            rows = client.query(
                collection_name=self.collection_name,
                filter=flt,
                output_fields=["id"],
                limit=16384,
            )
            if not rows:
                return 0
            client.delete(collection_name=self.collection_name, filter=flt)
            return len(rows)
        except Exception as exc:
            raise _sanitized_milvus_error("deleting document vectors", exc) from exc

    def count_and_claim_legacy_vectors(
        self,
        doc_ids: list[str],
        *,
        user_id: str,
        dry_run: bool = True,
    ) -> int:
        """Preview or assign ``user_id`` strictly to NULL-owned vectors for given doc IDs."""
        if not doc_ids:
            return 0
        self.ensure_collection()
        client = self._get_client()
        if not client.has_collection(collection_name=self.collection_name):
            return 0

        total_updated = 0
        fields_with_vector = [*_OUTPUT_FIELDS, "vector"]
        for doc_id in doc_ids:
            rows = client.query(
                collection_name=self.collection_name,
                filter=_doc_id_expr(doc_id),
                output_fields=fields_with_vector,
                limit=16384,
            )
            unowned = [r for r in rows if not r.get("user_id")]
            if not unowned:
                continue
            total_updated += len(unowned)
            if not dry_run:
                patched = [{**r, "user_id": user_id} for r in unowned]
                client.upsert(collection_name=self.collection_name, data=patched)
        return total_updated

    def iter_all_documents(self, *, page_size: int = 500) -> list[DocumentSummary]:
        """Paginate through all Milvus chunks to reconstruct document summaries for backfill."""
        client = self._get_client()
        try:
            if not client.has_collection(collection_name=self.collection_name):
                return []

            docs_map: dict[str, DocumentSummary] = {}
            offset = 0
            while True:
                rows = client.query(
                    collection_name=self.collection_name,
                    filter="",
                    output_fields=_OUTPUT_FIELDS,
                    limit=page_size,
                    offset=offset,
                )
                if not rows:
                    break
                for row in rows:
                    doc_id = row.get("doc_id")
                    if not doc_id:
                        continue
                    key = str(doc_id)
                    existing = docs_map.get(key)
                    if existing is None:
                        docs_map[key] = DocumentSummary(
                            doc_id=key,
                            filename=str(row.get("filename", "unknown")),
                            file_type=str(row.get("file_type", "unknown")),
                            content_hash=str(row.get("content_hash", "")),
                            source=str(row.get("source", "")),
                            chunk_count=1,
                            page_count=row.get("page_count"),
                            tags=list(row.get("tags") or []),
                            ingested_at=_parse_timestamp(row.get("ingested_at")),
                            status="indexed",
                        )
                    else:
                        existing.chunk_count += 1
                if len(rows) < page_size:
                    break
                offset += len(rows)
            return list(docs_map.values())
        except Exception as exc:
            raise _sanitized_milvus_error("scanning metadata for backfill", exc) from exc

    def close(self) -> None:
        """Close the underlying MilvusClient cleanly."""
        if self._client is not None:
            with contextlib.suppress(Exception):
                self._client.close()
