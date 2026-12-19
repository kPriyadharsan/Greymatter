"""Offline unit tests for MilvusStore, provider selection, and placeholder detection."""

from __future__ import annotations

import math
from typing import Any

import pytest
from langchain_core.documents import Document

from psychobos.core.config import Settings, is_configured_value
from psychobos.rag import ConfigurationError, QueryFilters, RAGService, VectorStoreError
from psychobos.rag.milvus_store import MilvusStore, build_milvus_filter, create_milvus_client
from tests_helpers import DeterministicEmbeddings, FakeChatModel


class _FakeSchema:
    def __init__(self) -> None:
        self.fields: list[dict[str, Any]] = []

    def add_field(self, field_name: str, datatype: Any, **kwargs: Any) -> None:
        params: dict[str, Any] = {}
        if "dim" in kwargs:
            params["dim"] = kwargs["dim"]
        self.fields.append({"name": field_name, "type": datatype, "params": params})


class _FakeIndexParams:
    def __init__(self) -> None:
        self.indexes: list[dict[str, Any]] = []

    def add_index(self, **kwargs: Any) -> None:
        self.indexes.append(kwargs)


class _FakeMilvusClient:
    """Minimal in-memory fake matching the pymilvus.MilvusClient API used by MilvusStore."""

    def __init__(self) -> None:
        self.collections: dict[str, dict[str, Any]] = {}
        self.rows: dict[str, dict[str, dict[str, Any]]] = {}
        self.closed = False

    def has_collection(self, collection_name: str) -> bool:
        return collection_name in self.collections

    def create_schema(
        self,
        auto_id: bool = False,
        enable_dynamic_field: bool = True,
    ) -> _FakeSchema:
        return _FakeSchema()

    def prepare_index_params(self) -> _FakeIndexParams:
        return _FakeIndexParams()

    def create_collection(
        self,
        collection_name: str,
        schema: _FakeSchema,
        index_params: _FakeIndexParams,
    ) -> None:
        self.collections[collection_name] = {
            "fields": schema.fields,
            "indexes": index_params.indexes,
        }
        self.rows[collection_name] = {}

    def describe_collection(self, collection_name: str) -> dict[str, Any]:
        return self.collections[collection_name]

    def upsert(self, collection_name: str, data: list[dict[str, Any]]) -> None:
        bucket = self.rows[collection_name]
        for row in data:
            bucket[row["id"]] = dict(row)

    def get_collection_stats(self, collection_name: str) -> dict[str, int]:
        return {"row_count": len(self.rows.get(collection_name, {}))}

    def _matches(self, row: dict[str, Any], expr: str) -> bool:
        if not expr:
            return True
        if 'doc_id == "' in expr:
            target = expr.split('doc_id == "', 1)[1].rstrip('"')
            return row.get("doc_id") == target
        if "json_contains_any(tags," in expr:
            import json

            raw = expr.split("json_contains_any(tags,", 1)[1].rstrip(") ").strip()
            wanted = set(json.loads(raw))
            return bool(wanted & set(row.get("tags") or []))
        return True

    def query(
        self,
        collection_name: str,
        filter: str = "",
        output_fields: list[str] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        matched = [
            row
            for row in self.rows.get(collection_name, {}).values()
            if self._matches(row, filter)
        ]
        return matched[:limit]

    def search(
        self,
        collection_name: str,
        data: list[list[float]],
        limit: int = 5,
        output_fields: list[str] | None = None,
        filter: str = "",
    ) -> list[list[dict[str, Any]]]:
        qvec = data[0]
        scored: list[dict[str, Any]] = []
        for row in self.rows.get(collection_name, {}).values():
            if not self._matches(row, filter):
                continue
            rvec = row["vector"]
            dot = sum(a * b for a, b in zip(qvec, rvec, strict=True))
            denom = math.sqrt(sum(a * a for a in qvec)) * math.sqrt(sum(b * b for b in rvec))
            cosine = dot / denom if denom > 0 else 0.0
            scored.append({"id": row["id"], "distance": cosine, "entity": row})
        scored.sort(key=lambda h: h["distance"], reverse=True)
        return [scored[:limit]]

    def delete(
        self,
        collection_name: str,
        ids: list[str] | None = None,
        filter: str = "",
    ) -> None:
        bucket = self.rows.get(collection_name, {})
        if ids is not None:
            for pid in ids:
                bucket.pop(pid, None)
            return
        to_delete = [pid for pid, row in bucket.items() if self._matches(row, filter)]
        for pid in to_delete:
            bucket.pop(pid, None)

    def close(self) -> None:
        self.closed = True


def _milvus_settings(dim: int = 16) -> Settings:
    return Settings(
        vector_store_provider="milvus",
        zilliz_cloud_uri="https://example-cluster.serverless.zillizcloud.com",
        zilliz_cloud_token="real-looking-token-for-unit-test",
        milvus_collection_name="test_milvus_docs",
        gemini_chat_model="fake-gemini-model",
        gemini_embedding_dim=dim,
    )


def test_placeholder_detection() -> None:
    assert is_configured_value(None) is False
    assert is_configured_value("") is False
    assert is_configured_value("your_gemini_api_key_here") is False
    assert is_configured_value("paste_token_here") is False
    assert is_configured_value("placeholder_value") is False
    assert is_configured_value("actual-config-value") is True


def test_create_milvus_client_rejects_placeholders() -> None:
    bad = Settings(
        vector_store_provider="milvus",
        zilliz_cloud_uri="https://your_cluster_endpoint_here",
        zilliz_cloud_token="your_zilliz_api_key_here",
    )
    with pytest.raises(ConfigurationError, match="ZILLIZ_CLOUD_URI"):
        create_milvus_client(bad)


def test_build_milvus_filter() -> None:
    assert build_milvus_filter(None) is None
    expr = build_milvus_filter(QueryFilters(doc_ids=["d1", 'd"2'], tags=["finance"]))
    assert expr is not None
    assert 'doc_id in ["d1", "d\\"2"]' in expr
    assert 'json_contains_any(tags, ["finance"])' in expr


def test_milvus_store_full_lifecycle() -> None:
    fake_client = _FakeMilvusClient()
    settings = _milvus_settings(dim=16)
    embeddings = DeterministicEmbeddings(16)
    store = MilvusStore(settings, client=fake_client, embeddings=embeddings)

    store.ensure_collection()
    assert fake_client.has_collection("test_milvus_docs")
    assert store.count_points() == 0

    docs = [
        Document(
            page_content="Zilliz Cloud runs managed Milvus vector search.",
            metadata={
                "doc_id": "doc-1",
                "filename": "zilliz.txt",
                "file_type": "txt",
                "content_hash": "sha256:aaa",
                "source": "zilliz.txt",
                "chunk_index": 0,
                "page": None,
                "page_count": None,
                "tags": ["db", "cloud"],
                "ingested_at": "2026-12-19T10:00:00+00:00",
            },
        ),
        Document(
            page_content="Stale chunk to remove later.",
            metadata={
                "doc_id": "doc-1",
                "filename": "zilliz.txt",
                "file_type": "txt",
                "content_hash": "sha256:aaa",
                "source": "zilliz.txt",
                "chunk_index": 1,
                "page": None,
                "page_count": None,
                "tags": ["db", "cloud"],
                "ingested_at": "2026-12-19T10:00:00+00:00",
            },
        ),
    ]
    store.add_documents(docs, ["c1", "c2"])
    assert store.count_points() == 2

    hits = store.similarity_search_with_score(
        "managed Milvus search",
        k=2,
        filters=QueryFilters(tags=["cloud"]),
    )
    assert len(hits) == 2
    assert hits[0][0].metadata["filename"] == "zilliz.txt"

    summary = store.get_document("doc-1")
    assert summary is not None and summary.chunk_count == 2

    listed = store.list_documents(tag="cloud")
    assert listed.total == 1

    removed_stale = store.delete_stale_chunks("doc-1", {"c1"})
    assert removed_stale == 1
    assert store.count_points() == 1

    deleted = store.delete_document("doc-1")
    assert deleted == 1
    assert store.count_points() == 0

    store.close()
    assert fake_client.closed is True


def test_milvus_dimension_mismatch_does_not_drop_collection() -> None:
    fake_client = _FakeMilvusClient()
    settings_16 = _milvus_settings(dim=16)
    store_16 = MilvusStore(settings_16, client=fake_client, embeddings=DeterministicEmbeddings(16))
    store_16.ensure_collection()

    settings_32 = _milvus_settings(dim=32)
    store_32 = MilvusStore(settings_32, client=fake_client, embeddings=DeterministicEmbeddings(32))
    with pytest.raises(VectorStoreError, match="vector dim 16"):
        store_32.ensure_collection()
    assert fake_client.has_collection("test_milvus_docs")


def test_rag_service_uses_milvus_provider_and_reports_safe_health() -> None:
    fake_client = _FakeMilvusClient()
    settings = _milvus_settings(dim=16)
    store = MilvusStore(settings, client=fake_client, embeddings=DeterministicEmbeddings(16))
    rag = RAGService(settings, vector_store=store, chat_model=FakeChatModel())
    try:
        health = rag.health()
        assert health.status == "ok"
        assert health.vector_store_provider == "milvus"
        assert health.collection == "test_milvus_docs"
        assert "real-looking-token" not in health.model_dump_json()

        ingested = rag.ingest_bytes(b"Milvus adapter works through RAGService.", filename="m.txt")
        assert ingested.status == "indexed"
        result = rag.query("How does the Milvus adapter work?")
        assert result.citation_status == "cited"
    finally:
        rag.close()
