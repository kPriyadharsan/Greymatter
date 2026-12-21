"""Live integration tests for Zilliz Cloud (Milvus) + Google Gemini.

Skips cleanly whenever `.env` values are missing or still contain placeholders.
Never modifies or deletes `MILVUS_COLLECTION_NAME` — creates and drops only its
own isolated `greymatter_live_test_<unique_id>` collection.
"""

from __future__ import annotations

import uuid

import pytest

from greymatter.core.config import Settings, is_configured_value
from greymatter.rag import QueryFilters, RAGService
from greymatter.rag.providers import build_chat_model, build_embeddings


def _live_settings() -> Settings:
    return Settings()


def _has_real_gemini() -> bool:
    s = _live_settings()
    return is_configured_value(s.google_api_key) and is_configured_value(s.gemini_chat_model)


def _has_real_zilliz_and_gemini() -> bool:
    s = _live_settings()
    return all(
        [
            _has_real_gemini(),
            is_configured_value(s.zilliz_cloud_uri),
            is_configured_value(s.zilliz_cloud_token),
        ]
    )


@pytest.mark.skipif(
    not _has_real_gemini(),
    reason="Live Gemini test skipped: GOOGLE_API_KEY and GEMINI_CHAT_MODEL not configured.",
)
def test_live_gemini_embeddings_and_chat() -> None:
    s = _live_settings()
    embeddings = build_embeddings(s)
    vec = embeddings.embed_query("Grey Matter embedding dimension verification.")
    assert len(vec) == s.gemini_embedding_dim
    assert all(isinstance(v, float) for v in vec)

    llm = build_chat_model(s)
    resp = llm.invoke("Reply with the single word: READY")
    assert resp.content


@pytest.mark.skipif(
    not _has_real_zilliz_and_gemini(),
    reason=(
        "Live Zilliz + Gemini test skipped: configure real GOOGLE_API_KEY, GEMINI_CHAT_MODEL, "
        "ZILLIZ_CLOUD_URI, and ZILLIZ_CLOUD_TOKEN in root .env."
    ),
)
def test_live_zilliz_cloud_and_gemini_end_to_end() -> None:
    base = _live_settings()
    test_collection = f"greymatter_live_test_{uuid.uuid4().hex[:8]}"
    assert test_collection != base.milvus_collection_name

    settings = base.model_copy(update={"milvus_collection_name": test_collection})
    rag = RAGService(settings)
    created = False
    try:
        health = rag.health()
        assert health.ready is True
        assert health.provider == "Zilliz Cloud"
        assert health.vector_dim == settings.gemini_embedding_dim
        created = True

        token = f"SOLARIS-{uuid.uuid4().hex[:6].upper()}"
        ingested = rag.ingest_bytes(
            (
                f"Grey Matter live Zilliz verification document. "
                f"The unique launch verification codename is {token}."
            ).encode(),
            filename="zilliz_live_check.txt",
            user_id="live-test-user",
            tags=["live-test"],
        )
        assert ingested.status == "indexed"
        assert ingested.chunk_count >= 1

        result = rag.query(
            "What is the unique launch verification codename mentioned in the document?",
            user_id="live-test-user",
            top_k=3,
            filters=QueryFilters(tags=["live-test"]),
        )
        assert token in result.answer
        assert len(result.sources) >= 1
        assert result.sources[0].filename == "zilliz_live_check.txt"
        assert result.citation_status in {"cited", "uncited"}

        # Streaming SSE smoke test
        events = list(
            rag.stream_query(
                "Repeat the unique launch verification codename from the document.",
                user_id="live-test-user",
                top_k=3,
                filters=QueryFilters(tags=["live-test"]),
            )
        )
        event_names = [name for name, _ in events]
        assert event_names[0] == "sources"
        assert "token" in event_names
        assert event_names[-1] == "done"

        deleted = rag.delete_document(ingested.doc_id, user_id="live-test-user")
        assert deleted.deleted_chunks == ingested.chunk_count
    finally:
        if created:
            client = rag._store._get_client()
            if client.has_collection(collection_name=test_collection):
                client.drop_collection(collection_name=test_collection)
        rag.close()
