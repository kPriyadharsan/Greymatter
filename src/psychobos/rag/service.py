"""High-level RAGService orchestrating ingestion, retrieval, and Gemini generation."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage
from qdrant_client import QdrantClient

from psychobos.config import Settings
from psychobos.rag.chunker import chunk_documents, make_doc_id
from psychobos.rag.exceptions import (
    DocumentNotFoundError,
    FileTooLargeError,
    GenerationError,
    IngestionError,
    VectorStoreError,
)
from psychobos.rag.loaders import compute_content_hash, load_bytes, load_path
from psychobos.rag.models import (
    SUPPORTED_EXTENSIONS,
    DeleteDocumentResult,
    DocumentListResult,
    DocumentSummary,
    HealthStatus,
    IngestionResult,
    QueryFilters,
    QueryResult,
    SourceCitation,
    TokenUsage,
)
from psychobos.rag.prompts import RAG_PROMPT, format_context
from psychobos.rag.providers import build_chat_model, build_embeddings
from psychobos.rag.vectorstore import QdrantStore


def _extract_text(content: Any) -> str:
    """Extract plain text from LangChain AIMessage / AIMessageChunk content."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return str(content) if content is not None else ""


def _extract_usage(message: BaseMessage | None) -> TokenUsage:
    if message is None:
        return TokenUsage()
    usage = getattr(message, "usage_metadata", None)
    if isinstance(usage, dict):
        return TokenUsage(
            input_tokens=usage.get("input_tokens"),
            output_tokens=usage.get("output_tokens"),
        )
    return TokenUsage()


def _to_citations(
    scored_docs: list[tuple[Document, float]],
    *,
    include_snippets: bool,
    max_snippet_chars: int = 320,
) -> list[SourceCitation]:
    citations: list[SourceCitation] = []
    for index, (doc, score) in enumerate(scored_docs, start=1):
        meta = doc.metadata or {}
        snippet: str | None = None
        if include_snippets:
            text = doc.page_content.strip()
            snippet = text[:max_snippet_chars] + ("..." if len(text) > max_snippet_chars else "")
        citations.append(
            SourceCitation(
                index=index,
                doc_id=str(meta.get("doc_id", "")),
                filename=str(meta.get("filename", "unknown")),
                page=meta.get("page"),
                chunk_index=int(meta.get("chunk_index", 0)),
                score=round(float(score), 4),
                snippet=snippet,
            )
        )
    return citations


class RAGService:
    """Public facade used by both FastAPI routes and the CLI."""

    def __init__(
        self,
        settings: Settings,
        *,
        qdrant_client: QdrantClient | None = None,
        embeddings: Embeddings | None = None,
        chat_model: BaseChatModel | None = None,
        embeddings_factory: Callable[[], Embeddings] | None = None,
        chat_model_factory: Callable[[], BaseChatModel] | None = None,
    ) -> None:
        self._settings = settings
        self._embeddings_factory = embeddings_factory or (lambda: build_embeddings(settings))
        self._chat_model_factory = chat_model_factory or (lambda: build_chat_model(settings))
        self._chat_model = chat_model
        self._store = QdrantStore(
            settings,
            client=qdrant_client,
            embeddings=embeddings,
            embeddings_factory=self._embeddings_factory,
        )

    @property
    def settings(self) -> Settings:
        return self._settings

    def _get_chat_model(self) -> BaseChatModel:
        if self._chat_model is None:
            self._chat_model = self._chat_model_factory()
        return self._chat_model

    def health(self) -> HealthStatus:
        """Inspect Qdrant connectivity and report current configuration."""
        try:
            self._store.ensure_collection()
            points_count = self._store.count_points()
            return HealthStatus(
                status="ok",
                qdrant_mode=self._settings.qdrant_mode,
                collection=self._settings.qdrant_collection,
                qdrant_ready=True,
                points_count=points_count,
                chat_model=self._settings.gemini_chat_model or "<unset>",
                embedding_model=self._settings.gemini_embedding_model,
                embedding_dim=self._settings.gemini_embedding_dim,
            )
        except VectorStoreError as exc:
            return HealthStatus(
                status="degraded",
                qdrant_mode=self._settings.qdrant_mode,
                collection=self._settings.qdrant_collection,
                qdrant_ready=False,
                points_count=None,
                chat_model=self._settings.gemini_chat_model or "<unset>",
                embedding_model=self._settings.gemini_embedding_model,
                embedding_dim=self._settings.gemini_embedding_dim,
                detail=exc.message,
            )

    def ingest_bytes(
        self,
        data: bytes,
        *,
        filename: str,
        source: str | None = None,
        tags: list[str] | None = None,
        overwrite: bool = False,
    ) -> IngestionResult:
        """Validate, chunk, embed, and upsert raw document bytes."""
        if len(data) > self._settings.max_upload_bytes:
            raise FileTooLargeError(
                f"File '{filename}' exceeds max upload size of {self._settings.max_upload_mb} MB.",
                details={"size_bytes": len(data), "max_bytes": self._settings.max_upload_bytes},
            )

        docs, file_type, page_count = load_bytes(data, filename=filename, source=source)
        return self._index_loaded(
            docs=docs,
            data=data,
            filename=filename,
            file_type=file_type,
            source=source or filename,
            page_count=page_count,
            tags=tags,
            overwrite=overwrite,
        )

    def ingest_file(
        self,
        path: str | Path,
        *,
        tags: list[str] | None = None,
        overwrite: bool = False,
    ) -> IngestionResult:
        """Load and index a single file from disk."""
        file_path = Path(path)
        docs, data, file_type, page_count = load_path(file_path)
        if len(data) > self._settings.max_upload_bytes:
            raise FileTooLargeError(
                f"File '{file_path.name}' exceeds max upload size of "
                f"{self._settings.max_upload_mb} MB."
            )
        return self._index_loaded(
            docs=docs,
            data=data,
            filename=file_path.name,
            file_type=file_type,
            source=str(file_path),
            page_count=page_count,
            tags=tags,
            overwrite=overwrite,
        )

    def ingest_directory(
        self,
        directory: str | Path,
        *,
        tags: list[str] | None = None,
        overwrite: bool = False,
        recursive: bool = True,
    ) -> list[IngestionResult]:
        """Ingest all supported files inside a directory."""
        dir_path = Path(directory)
        if not dir_path.is_dir():
            raise IngestionError(f"Directory not found: {dir_path}")

        pattern = "**/*" if recursive else "*"
        files = sorted(
            p
            for p in dir_path.glob(pattern)
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
        )
        return [self.ingest_file(p, tags=tags, overwrite=overwrite) for p in files]

    def _index_loaded(
        self,
        *,
        docs: list[Document],
        data: bytes,
        filename: str,
        file_type: str,
        source: str,
        page_count: int | None,
        tags: list[str] | None,
        overwrite: bool,
    ) -> IngestionResult:
        content_hash = compute_content_hash(data)
        prefixed_hash = f"sha256:{content_hash}"
        doc_id = make_doc_id(content_hash)

        existing = self._store.get_document(doc_id)
        if existing is not None and not overwrite:
            return IngestionResult(
                doc_id=existing.doc_id,
                filename=existing.filename,
                file_type=existing.file_type,
                content_hash=existing.content_hash,
                chunk_count=existing.chunk_count,
                page_count=existing.page_count,
                tags=existing.tags,
                status="skipped",
                ingested_at=existing.ingested_at,
            )

        if existing is not None and overwrite:
            self._store.delete_document(doc_id)

        ingested_at = datetime.now(UTC)
        chunks, chunk_ids = chunk_documents(
            docs,
            doc_id=doc_id,
            content_hash=prefixed_hash,
            filename=filename,
            file_type=file_type,
            source=source,
            tags=tags,
            page_count=page_count,
            chunk_size=self._settings.chunk_size,
            chunk_overlap=self._settings.chunk_overlap,
            ingested_at=ingested_at,
        )
        if not chunks:
            raise IngestionError(f"Document '{filename}' produced no non-empty chunks.")

        self._store.add_documents(chunks, chunk_ids)

        return IngestionResult(
            doc_id=doc_id,
            filename=filename,
            file_type=file_type,
            content_hash=prefixed_hash,
            chunk_count=len(chunks),
            page_count=page_count,
            tags=chunks[0].metadata["tags"],
            status="indexed",
            ingested_at=ingested_at,
        )

    def list_documents(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        tag: str | None = None,
    ) -> DocumentListResult:
        """List indexed documents with pagination."""
        return self._store.list_documents(limit=limit, offset=offset, tag=tag)

    def get_document(self, doc_id: str) -> DocumentSummary:
        """Return metadata for a single indexed document or raise DocumentNotFoundError."""
        summary = self._store.get_document(doc_id)
        if summary is None:
            raise DocumentNotFoundError(f"Document '{doc_id}' not found.")
        return summary

    def delete_document(self, doc_id: str) -> DeleteDocumentResult:
        """Delete a document and all of its vectors from Qdrant."""
        deleted = self._store.delete_document(doc_id)
        if deleted == 0:
            raise DocumentNotFoundError(f"Document '{doc_id}' not found.")
        return DeleteDocumentResult(doc_id=doc_id, deleted_chunks=deleted)

    def _retrieve(
        self,
        question: str,
        *,
        top_k: int | None = None,
        score_threshold: float | None = None,
        filters: QueryFilters | None = None,
    ) -> list[tuple[Document, float]]:
        k = top_k if top_k is not None else self._settings.default_top_k
        threshold = (
            score_threshold
            if score_threshold is not None
            else self._settings.default_score_threshold
        )
        return self._store.similarity_search_with_score(
            question,
            k=k,
            score_threshold=threshold,
            filters=filters,
        )

    def query(
        self,
        question: str,
        *,
        top_k: int | None = None,
        score_threshold: float | None = None,
        filters: QueryFilters | None = None,
        include_snippets: bool = True,
    ) -> QueryResult:
        """Run retrieval + grounded Gemini generation and return answer with citations."""
        start = time.perf_counter()
        scored_docs = self._retrieve(
            question,
            top_k=top_k,
            score_threshold=score_threshold,
            filters=filters,
        )
        citations = _to_citations(scored_docs, include_snippets=include_snippets)
        context = format_context([doc for doc, _ in scored_docs])
        messages = RAG_PROMPT.format_messages(context=context, question=question)

        llm = self._get_chat_model()
        try:
            response = llm.invoke(messages)
        except Exception as exc:
            raise GenerationError(f"Gemini generation failed: {exc}") from exc

        latency_ms = int((time.perf_counter() - start) * 1000)
        return QueryResult(
            answer=_extract_text(response.content),
            sources=citations,
            model=self._settings.gemini_chat_model or getattr(llm, "model", "unknown"),
            usage=_extract_usage(response),
            latency_ms=latency_ms,
        )

    def stream_query(
        self,
        question: str,
        *,
        top_k: int | None = None,
        score_threshold: float | None = None,
        filters: QueryFilters | None = None,
        include_snippets: bool = True,
    ) -> Iterator[tuple[str, dict[str, Any] | list[dict[str, Any]]]]:
        """Yield structured SSE events: ``sources``, ``token``..., ``done``."""
        start = time.perf_counter()
        scored_docs = self._retrieve(
            question,
            top_k=top_k,
            score_threshold=score_threshold,
            filters=filters,
        )
        citations = _to_citations(scored_docs, include_snippets=include_snippets)
        yield "sources", [c.model_dump() for c in citations]

        context = format_context([doc for doc, _ in scored_docs])
        messages = RAG_PROMPT.format_messages(context=context, question=question)
        llm = self._get_chat_model()

        last_chunk: BaseMessage | None = None
        try:
            for chunk in llm.stream(messages):
                last_chunk = chunk
                delta = _extract_text(chunk.content)
                if delta:
                    yield "token", {"text": delta}
        except Exception as exc:
            yield (
                "error",
                {"code": "GENERATION_ERROR", "message": f"Gemini streaming failed: {exc}"},
            )
            return

        latency_ms = int((time.perf_counter() - start) * 1000)
        usage = _extract_usage(last_chunk)
        yield "done", {
            "model": self._settings.gemini_chat_model or getattr(llm, "model", "unknown"),
            "usage": usage.model_dump(),
            "latency_ms": latency_ms,
        }

    def close(self) -> None:
        """Release underlying Qdrant client resources."""
        self._store.close()
