"""Live integration test for Zilliz Cloud (Milvus) + Google Gemini.

Skips cleanly whenever `.env` values are missing or still contain placeholders.
Never modifies or deletes `MILVUS_COLLECTION_NAME` — creates and cleans up its
own isolated `psychobos_live_test_<unique_id>` collection.
"""

from __future__ import annotations

import uuid

import pytest

from psychobos.core.config import Settings, is_configured_value
from psychobos.rag import QueryFilters, RAGService
from psychobos.rag.milvus_store import MilvusStore


def _live_settings() -> Settings:
    return Settings()


def _has_real_zilliz_and_gemini() -> bool:
    s = _live_settings()
    return all(
        [
            is_configured_value(s.google_api_key),
            is_configured_value(s.gemini_chat_model),
            is_configured_value(s.zilliz_cloud_uri),
            is_configured_value(s.zilliz_cloud_token),
        ]
    )


@pytest.mark.skipif(
    not _has_real_zilliz_and_gemini(),
    reason=(
        "Live Zilliz + Gemini test skipped: replace placeholders in root .env for "
        "GOOGLE_API_KEY, GEMINI_CHAT_MODEL, ZILLIZ_CLOUD_URI, and ZILLIZ_CLOUD_TOKEN."
    ),
)
def test_live_zilliz_cloud_and_gemini_end_to_end() -> None:
    base = _live_settings()
    test_collection = f"psychobos_live_test_{uuid.uuid4().hex[:8]}"
    assert test_collection != base.milvus_collection_name

    settings = base.model_copy(
        update={
            "vector_store_provider": "milvus",
            "milvus_collection_name": test_collection,
        }
    )
    rag = RAGService(settings)
    created = False
    try:
        health = rag.health()
        assert health.qdrant_ready is True
        assert health.vector_store_provider == "milvus"
        created = True

        token = f"SOLARIS-{uuid.uuid4().hex[:6].upper()}"
        ingested = rag.ingest_bytes(
            (
                f"PSYCHOBOS live Zilliz verification document. "
                f"The unique launch verification codename is {token}."
            ).encode(),
            filename="zilliz_live_check.txt",
            tags=["live-test"],
        )
        assert ingested.status == "indexed"
        assert ingested.chunk_count >= 1

        result = rag.query(
            "What is the unique launch verification codename mentioned in the document?",
            top_k=3,
            filters=QueryFilters(tags=["live-test"]),
        )
        assert token in result.answer
        assert len(result.sources) >= 1
        assert result.sources[0].filename == "zilliz_live_check.txt"
        assert result.citation_status in {"cited", "uncited"}

        deleted = rag.delete_document(ingested.doc_id)
        assert deleted.deleted_chunks == ingested.chunk_count
    finally:
        if created and isinstance(rag._store, MilvusStore):
            client = rag._store._get_client()
            if client.has_collection(collection_name=test_collection):
                client.drop_collection(collection_name=test_collection)
        rag.close()
