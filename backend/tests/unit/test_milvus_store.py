"""Offline unit tests for MilvusStore, Zilliz config validation, and placeholder detection."""

from __future__ import annotations

import pytest
from langchain_core.documents import Document

from greymatter.core.config import Settings, is_configured_value
from greymatter.rag import ConfigurationError, QueryFilters, RAGService, VectorStoreError
from greymatter.rag.milvus_store import MilvusStore, build_milvus_filter, create_milvus_client
from tests_helpers import DeterministicEmbeddings, FakeChatModel, FakeMilvusClient


def _milvus_settings(dim: int = 16) -> Settings:
    return Settings(
        _env_file=None,
        zilliz_cloud_uri="https://example-cluster.serverless.zillizcloud.com",
        zilliz_cloud_token="real-looking-token-for-unit-test",
        milvus_collection_name="test_milvus_docs",
        google_api_key="real-looking-google-key",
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
        _env_file=None,
        zilliz_cloud_uri="https://your_cluster_endpoint_here",
        zilliz_cloud_token="your_zilliz_api_key_here",
    )
    with pytest.raises(ConfigurationError, match="ZILLIZ_CLOUD_URI"):
        create_milvus_client(bad)


def test_build_milvus_filter() -> None:
    assert build_milvus_filter(None) is None
    expr = build_milvus_filter(
        QueryFilters(doc_ids=["d1", 'd"2'], tags=["finance"]),
        user_id="u-1",
    )
    assert expr is not None
    assert 'user_id == "u-1"' in expr
    assert 'doc_id in ["d1", "d\\"2"]' in expr
    assert 'json_contains_any(tags, ["finance"])' in expr


def test_milvus_store_full_lifecycle() -> None:
    fake_client = FakeMilvusClient()
    settings = _milvus_settings(dim=16)
    store = MilvusStore(settings, client=fake_client, embeddings=DeterministicEmbeddings(16))

    store.ensure_collection()
    assert fake_client.has_collection("test_milvus_docs")
    assert store.get_vector_dim() == 16
    assert store.count_points() == 0

    docs = [
        Document(
            page_content="Zilliz Cloud runs managed Milvus vector search.",
            metadata={
                "doc_id": "doc-1",
                "user_id": "u-1",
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
                "user_id": "u-1",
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
        user_id="u-1",
        k=2,
        filters=QueryFilters(tags=["cloud"]),
    )
    assert len(hits) == 2
    assert hits[0][0].metadata["filename"] == "zilliz.txt"

    summary = store.get_document("doc-1")
    assert summary is not None and summary.chunk_count == 2

    listed = store.list_documents(tag="cloud")
    assert listed.total == 1

    assert store.delete_stale_chunks("doc-1", {"c1"}) == 1
    assert store.count_points() == 1

    assert store.delete_document("doc-1") == 1
    assert store.count_points() == 0

    store.close()
    assert fake_client.closed is True


def test_milvus_dimension_mismatch_does_not_drop_collection() -> None:
    fake_client = FakeMilvusClient()
    MilvusStore(
        _milvus_settings(dim=16),
        client=fake_client,
        embeddings=DeterministicEmbeddings(16),
    ).ensure_collection()

    with pytest.raises(VectorStoreError, match="vector dim 16"):
        MilvusStore(
            _milvus_settings(dim=32),
            client=fake_client,
            embeddings=DeterministicEmbeddings(32),
        ).ensure_collection()
    assert fake_client.has_collection("test_milvus_docs")


def test_rag_service_reports_safe_zilliz_health() -> None:
    settings = _milvus_settings(dim=16)
    rag = RAGService(
        settings,
        milvus_client=FakeMilvusClient(),
        embeddings=DeterministicEmbeddings(16),
        chat_model=FakeChatModel(),
    )
    try:
        health = rag.health()
        assert health.status == "ok"
        assert health.provider == "Zilliz Cloud"
        assert health.collection == "test_milvus_docs"
        assert health.vector_dim == 16
        assert health.gemini_configured is True
        assert "real-looking-token" not in health.model_dump_json()
        assert "real-looking-google-key" not in health.model_dump_json()

        ingested = rag.ingest_bytes(
            b"Milvus adapter works through RAGService.",
            filename="m.txt",
            user_id="u-1",
        )
        assert ingested.status == "indexed"
        result = rag.query("How does the Milvus adapter work?", user_id="u-1")
        assert result.citation_status == "cited"
    finally:
        rag.close()
