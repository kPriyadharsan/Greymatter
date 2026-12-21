"""Text chunking and deterministic document/chunk ID generation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

_ID_NAMESPACE = uuid.UUID("7f3b9a84-2a7e-4d5b-9c31-6e8b4f10a9d2")


def make_doc_id(content_hash: str, *, user_id: str | None = None) -> str:
    """Derive a deterministic document ID scoped to ``user_id`` when provided."""
    if user_id:
        return str(uuid.uuid5(_ID_NAMESPACE, f"doc:{user_id}:{content_hash}"))
    return str(uuid.uuid5(_ID_NAMESPACE, f"doc:{content_hash}"))


def make_chunk_id(doc_id: str, chunk_index: int, *, version_id: str | None = None) -> str:
    """Derive a deterministic Milvus primary key for a chunk (version-scoped when set)."""
    if version_id:
        return str(uuid.uuid5(_ID_NAMESPACE, f"chunk:{doc_id}:{version_id}:{chunk_index}"))
    return str(uuid.uuid5(_ID_NAMESPACE, f"chunk:{doc_id}:{chunk_index}"))


def chunk_documents(
    docs: list[Document],
    *,
    doc_id: str,
    version_id: str | None = None,
    user_id: str | None = None,
    content_hash: str,
    filename: str,
    file_type: str,
    source: str,
    tags: list[str] | None = None,
    page_count: int | None = None,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    ingested_at: datetime | None = None,
) -> tuple[list[Document], list[str]]:
    """Split documents into overlapping chunks enriched with standardized metadata.

    Returns ``(chunk_documents, chunk_ids)``.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    raw_chunks = splitter.split_documents(docs)
    timestamp = (ingested_at or datetime.now(UTC)).isoformat()
    normalized_tags = sorted({t.strip() for t in (tags or []) if t.strip()})

    enriched: list[Document] = []
    chunk_ids: list[str] = []

    for chunk in raw_chunks:
        text = chunk.page_content.strip()
        if not text:
            continue
        chunk_index = len(enriched)
        metadata = {
            "doc_id": doc_id,
            "version_id": version_id,
            "user_id": user_id,
            "content_hash": content_hash,
            "filename": filename,
            "file_type": file_type,
            "source": source,
            "page": chunk.metadata.get("page"),
            "page_count": page_count,
            "chunk_index": chunk_index,
            "tags": list(normalized_tags),
            "ingested_at": timestamp,
        }
        enriched.append(Document(page_content=text, metadata=metadata))
        chunk_ids.append(make_chunk_id(doc_id, chunk_index, version_id=version_id))

    return enriched, chunk_ids
