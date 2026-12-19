"""Optional live integration tests for real Gemini & Qdrant server instances.

These tests are strictly skipped unless the required environment variables are
already set in the local environment / `.env`. They never substitute fake models.
"""

from __future__ import annotations

import os
import uuid

import pytest

from psychobos.core.config import Settings, is_configured_value
from psychobos.rag import QueryFilters, RAGService
from psychobos.rag.providers import build_chat_model, build_embeddings

HAS_GEMINI = is_configured_value(os.getenv("GOOGLE_API_KEY")) and is_configured_value(
    os.getenv("GEMINI_CHAT_MODEL")
)
HAS_QDRANT_SERVER = (
    os.getenv("QDRANT_MODE") == "server" and is_configured_value(os.getenv("QDRANT_URL"))
)


@pytest.mark.skipif(
    not HAS_GEMINI,
    reason="Live Gemini test skipped: GOOGLE_API_KEY and GEMINI_CHAT_MODEL are not configured.",
)
def test_live_gemini_embeddings_and_chat() -> None:
    settings = Settings()
    embeddings = build_embeddings(settings)
    vec = embeddings.embed_query("PSYCHOBOS embedding smoke check")
    assert len(vec) == settings.gemini_embedding_dim

    llm = build_chat_model(settings)
    response = llm.invoke("Reply with the single word: READY")
    assert response.content


@pytest.mark.skipif(
    not (HAS_GEMINI and HAS_QDRANT_SERVER),
    reason=(
        "Live Qdrant + Gemini test skipped: requires GOOGLE_API_KEY, GEMINI_CHAT_MODEL, "
        "QDRANT_MODE=server, and QDRANT_URL."
    ),
)
def test_live_qdrant_and_gemini_end_to_end() -> None:
    base = Settings()
    test_collection = f"psychobos_live_test_{uuid.uuid4().hex[:8]}"
    settings = base.model_copy(update={"qdrant_collection": test_collection})

    rag = RAGService(settings)
    try:
        health = rag.health()
        assert health.qdrant_ready is True

        ingested = rag.ingest_bytes(
            b"PSYCHOBOS live integration document. Project codename is HELIOS-42.",
            filename="live_check.txt",
            tags=["live-test"],
        )
        assert ingested.status == "indexed"

        result = rag.query(
            "What is the project codename in the document?",
            top_k=3,
            filters=QueryFilters(tags=["live-test"]),
        )
        assert "HELIOS-42" in result.answer
        assert result.citation_status in {"cited", "uncited"}

        deleted = rag.delete_document(ingested.doc_id)
        assert deleted.deleted_chunks == ingested.chunk_count
    finally:
        import contextlib

        with contextlib.suppress(Exception):
            rag._store._client.delete_collection(test_collection)
        rag.close()
