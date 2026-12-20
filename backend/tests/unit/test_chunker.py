"""Unit tests for chunking and deterministic ID generation."""

from __future__ import annotations

from langchain_core.documents import Document

from greymatter.rag.chunker import chunk_documents, make_chunk_id, make_doc_id


def test_deterministic_ids() -> None:
    d1 = make_doc_id("abc123")
    d2 = make_doc_id("abc123")
    d3 = make_doc_id("xyz789")
    assert d1 == d2
    assert d1 != d3
    assert make_chunk_id(d1, 0) == make_chunk_id(d2, 0)
    assert make_chunk_id(d1, 0) != make_chunk_id(d1, 1)


def test_chunk_documents_metadata_and_tags() -> None:
    text = ("Paragraph one about Zilliz Cloud vector storage. " * 6) + "\n\n" + (
        "Paragraph two about Gemini embeddings. " * 6
    )
    docs = [Document(page_content=text, metadata={"page": 1})]
    chunks, ids = chunk_documents(
        docs,
        doc_id="doc-1",
        content_hash="sha256:deadbeef",
        filename="guide.md",
        file_type="md",
        source="guide.md",
        tags=["rag", " design ", "rag", ""],
        chunk_size=120,
        chunk_overlap=20,
    )
    assert len(chunks) > 1
    assert len(chunks) == len(ids)
    assert len(set(ids)) == len(ids)
    for i, chunk in enumerate(chunks):
        assert chunk.metadata["doc_id"] == "doc-1"
        assert chunk.metadata["chunk_index"] == i
        assert chunk.metadata["tags"] == ["design", "rag"]
        assert chunk.metadata["page"] == 1
