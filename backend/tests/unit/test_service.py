"""Unit tests for RAGService ingestion, retrieval, filtering, and deletion."""

from __future__ import annotations

import pytest

from greymatter.rag import DocumentNotFoundError, QueryFilters, RAGService


def test_ingest_skip_duplicate_and_overwrite(rag_service: RAGService) -> None:
    content = b"Zilliz Cloud stores document chunks as dense vectors."
    first = rag_service.ingest_bytes(content, filename="zilliz.txt", tags=["db"])
    assert first.status == "indexed"
    assert first.chunk_count >= 1
    assert first.content_hash.startswith("sha256:")

    second = rag_service.ingest_bytes(content, filename="zilliz.txt", tags=["db"])
    assert second.status == "skipped"
    assert second.doc_id == first.doc_id
    assert second.content_hash == first.content_hash

    third = rag_service.ingest_bytes(
        content,
        filename="zilliz.txt",
        tags=["db", "updated"],
        overwrite=True,
    )
    assert third.status == "indexed"
    assert third.tags == ["db", "updated"]


def test_query_and_filter_by_tag(rag_service: RAGService) -> None:
    rag_service.ingest_bytes(
        b"FastAPI handles HTTP validation and SSE streaming endpoints.",
        filename="api.md",
        user_id="u-1",
        tags=["api"],
    )
    rag_service.ingest_bytes(
        b"Gemini embeddings convert text chunks into dense vectors.",
        filename="gemini.md",
        user_id="u-1",
        tags=["llm"],
    )

    result = rag_service.query(
        "How does FastAPI stream responses?",
        user_id="u-1",
        top_k=3,
        filters=QueryFilters(tags=["api"]),
    )
    assert result.answer
    assert result.model == "fake-gemini-model"
    assert result.usage.input_tokens == 42
    assert result.usage.output_tokens == 8
    assert len(result.sources) == 1
    assert result.sources[0].filename == "api.md"


def test_list_get_delete_document(rag_service: RAGService) -> None:
    ingested = rag_service.ingest_bytes(b"Sample document for deletion.", filename="temp.txt")
    listed = rag_service.list_documents()
    assert listed.total == 1
    assert listed.items[0].doc_id == ingested.doc_id

    fetched = rag_service.get_document(ingested.doc_id)
    assert fetched.filename == "temp.txt"

    deleted = rag_service.delete_document(ingested.doc_id)
    assert deleted.deleted_chunks == ingested.chunk_count

    with pytest.raises(DocumentNotFoundError):
        rag_service.get_document(ingested.doc_id)
    with pytest.raises(DocumentNotFoundError):
        rag_service.delete_document(ingested.doc_id)


def test_stream_query_events(rag_service: RAGService) -> None:
    rag_service.ingest_bytes(
        b"LangChain orchestrates chunking and retrieval.",
        filename="lc.txt",
        user_id="u-1",
    )
    events = list(rag_service.stream_query("What does LangChain do?", user_id="u-1", top_k=2))
    names = [name for name, _ in events]
    assert names[0] == "sources"
    assert "token" in names
    assert names[-1] == "done"

    full_text = "".join(data["text"] for name, data in events if name == "token")
    assert full_text == "Grounded answer citing source [1]."


def test_overwrite_preserves_existing_doc_when_upsert_fails(
    rag_service: RAGService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = b"Important indexed document that must not be lost."
    first = rag_service.ingest_bytes(content, filename="safe.txt", tags=["v1"])
    assert first.status == "indexed"

    def fail_add(*_args: object, **_kwargs: object) -> list[str]:
        raise RuntimeError("Simulated embedding outage")

    monkeypatch.setattr(rag_service._store, "add_documents", fail_add)

    with pytest.raises(RuntimeError, match="Simulated embedding outage"):
        rag_service.ingest_bytes(content, filename="safe.txt", tags=["v2"], overwrite=True)

    still_there = rag_service.get_document(first.doc_id)
    assert still_there.tags == ["v1"]
    assert still_there.chunk_count == first.chunk_count
