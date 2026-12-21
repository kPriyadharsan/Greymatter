"""High-level RAGService orchestrating ingestion, retrieval, and Gemini generation."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage

from greymatter.core.config import Settings
from greymatter.rag.chunker import chunk_documents, make_doc_id
from greymatter.rag.citations import validate_citations
from greymatter.rag.exceptions import (
    ConfigurationError,
    DocumentNotFoundError,
    FileTooLargeError,
    GenerationError,
    IngestionError,
    VectorStoreError,
)
from greymatter.rag.loaders import compute_content_hash, load_bytes, load_path, sanitize_filename
from greymatter.rag.milvus_store import MilvusStore
from greymatter.rag.models import (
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
from greymatter.rag.prompts import RAG_PROMPT, format_context, sanitize_question
from greymatter.rag.providers import build_chat_model, build_embeddings
from greymatter.rag.quota import QuotaCoordinator

logger = logging.getLogger("greymatter.rag")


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
    doc_metadata: dict[str, tuple[str, str | None]] | None = None,
    max_snippet_chars: int = 320,
) -> list[SourceCitation]:
    citations: list[SourceCitation] = []
    for index, (doc, score) in enumerate(scored_docs, start=1):
        meta = doc.metadata or {}
        snippet: str | None = None
        if include_snippets:
            text = doc.page_content.strip()
            snippet = text[:max_snippet_chars] + ("..." if len(text) > max_snippet_chars else "")
        doc_id = str(meta.get("doc_id", ""))
        chunk_index = int(meta.get("chunk_index", 0))
        version_id = str(meta["version_id"]) if meta.get("version_id") else None
        filename = str(meta.get("filename", "unknown"))
        title: str | None = None
        author: str | None = None
        if doc_metadata and doc_id in doc_metadata:
            title, author = doc_metadata[doc_id]
        else:
            title = filename
        citations.append(
            SourceCitation(
                index=index,
                source_id=f"{doc_id}:{chunk_index}" if doc_id else f"chunk:{index}",
                doc_id=doc_id,
                version_id=version_id,
                title=title,
                author=author,
                filename=filename,
                page=meta.get("page"),
                chunk_index=chunk_index,
                score=round(float(score), 4),
                snippet=snippet,
                cited=False,
            )
        )
    return citations


class RAGService:
    """Public facade used by both FastAPI routes and the CLI."""

    def __init__(
        self,
        settings: Settings,
        *,
        store: MilvusStore | None = None,
        milvus_client: Any | None = None,
        embeddings: Embeddings | None = None,
        chat_model: BaseChatModel | None = None,
        embeddings_factory: Callable[[], Embeddings] | None = None,
        chat_model_factory: Callable[[], BaseChatModel] | None = None,
        quota_coordinator: QuotaCoordinator | None = None,
    ) -> None:
        self._settings = settings
        self._embeddings_factory = embeddings_factory or (lambda: build_embeddings(settings))
        self._chat_model_factory = chat_model_factory or (lambda: build_chat_model(settings))
        self._chat_model = chat_model
        self._store: MilvusStore = store or MilvusStore(
            settings,
            client=milvus_client,
            embeddings=embeddings,
            embeddings_factory=self._embeddings_factory,
            quota_coordinator=quota_coordinator,
        )

    def set_quota_coordinator(self, coordinator: QuotaCoordinator) -> None:
        self._store.set_quota_coordinator(coordinator)

    @property
    def settings(self) -> Settings:
        return self._settings

    def _get_chat_model(self) -> BaseChatModel:
        if self._chat_model is None:
            self._chat_model = self._chat_model_factory()
        return self._chat_model

    def health(self) -> HealthStatus:
        """Inspect Zilliz Cloud connectivity and report safe configuration."""
        try:
            self._store.ensure_collection()
            points_count = self._store.count_points()
            vector_dim = self._store.get_vector_dim()
            return HealthStatus(
                status="ok",
                provider="Zilliz Cloud",
                collection=self._store.collection_name,
                ready=True,
                vector_dim=vector_dim,
                points_count=points_count,
                chat_model=self._settings.gemini_chat_model or "<unset>",
                embedding_model=self._settings.gemini_embedding_model,
                embedding_dim=self._settings.gemini_embedding_dim,
                gemini_configured=self._settings.gemini_configured,
            )
        except (VectorStoreError, ConfigurationError) as exc:
            return HealthStatus(
                status="degraded",
                provider="Zilliz Cloud",
                collection=self._store.collection_name,
                ready=False,
                vector_dim=None,
                points_count=None,
                chat_model=self._settings.gemini_chat_model or "<unset>",
                embedding_model=self._settings.gemini_embedding_model,
                embedding_dim=self._settings.gemini_embedding_dim,
                gemini_configured=self._settings.gemini_configured,
                detail=exc.message,
            )

    def ingest_bytes(
        self,
        data: bytes,
        *,
        filename: str,
        user_id: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
        overwrite: bool = False,
    ) -> IngestionResult:
        """Validate, chunk, embed, and upsert raw document bytes."""
        safe_name = sanitize_filename(filename)
        if len(data) > self._settings.max_upload_bytes:
            raise FileTooLargeError(
                f"File '{safe_name}' exceeds max upload size of {self._settings.max_upload_mb} MB.",
                details={"size_bytes": len(data), "max_bytes": self._settings.max_upload_bytes},
            )

        docs, file_type, page_count = load_bytes(data, filename=safe_name, source=source)
        return self._index_loaded(
            docs=docs,
            data=data,
            filename=safe_name,
            user_id=user_id,
            file_type=file_type,
            source=source or safe_name,
            page_count=page_count,
            tags=tags,
            overwrite=overwrite,
        )

    async def aingest_version_bytes(
        self,
        data: bytes,
        *,
        doc_id: str,
        version_id: str,
        filename: str,
        user_id: str,
        source: str | None = None,
        tags: list[str] | None = None,
        allow_local_fallback: bool | None = None,
    ) -> IngestionResult:
        """Async staging ingestion for a single version using version-scoped chunk IDs."""
        safe_name = sanitize_filename(filename)
        if len(data) > self._settings.max_upload_bytes:
            raise FileTooLargeError(
                f"File '{safe_name}' exceeds max upload size of {self._settings.max_upload_mb} MB.",
                details={"size_bytes": len(data), "max_bytes": self._settings.max_upload_bytes},
            )

        docs, file_type, page_count = await asyncio.to_thread(
            load_bytes, data, filename=safe_name, source=source
        )
        content_hash = compute_content_hash(data)
        prefixed_hash = f"sha256:{content_hash}"
        ingested_at = datetime.now(UTC)
        chunks, chunk_ids = await asyncio.to_thread(
            chunk_documents,
            docs,
            doc_id=doc_id,
            version_id=version_id,
            user_id=user_id,
            content_hash=prefixed_hash,
            filename=safe_name,
            file_type=file_type,
            source=source or safe_name,
            tags=tags,
            page_count=page_count,
            chunk_size=self._settings.chunk_size,
            chunk_overlap=self._settings.chunk_overlap,
            ingested_at=ingested_at,
        )
        if not chunks:
            raise IngestionError(f"Document '{safe_name}' produced no non-empty chunks.")

        await self._store.aadd_documents(
            chunks,
            chunk_ids,
            allow_local_fallback=allow_local_fallback,
        )

        text_bytes = sum(len(chunk.page_content.encode("utf-8")) for chunk in chunks)
        embedding_bytes = len(chunks) * self._settings.gemini_embedding_dim * 4

        return IngestionResult(
            doc_id=doc_id,
            version_id=version_id,
            filename=safe_name,
            file_type=file_type,
            content_hash=prefixed_hash,
            chunk_count=len(chunks),
            page_count=page_count,
            text_bytes=text_bytes,
            embedding_bytes=embedding_bytes,
            embedding_model=self._settings.gemini_embedding_model,
            tags=list(chunks[0].metadata["tags"]),
            status="indexed",
            ingested_at=ingested_at,
        )

    async def adelete_version_vectors(
        self,
        doc_id: str,
        version_id: str,
        *,
        user_id: str,
    ) -> int:
        """Delete only the vectors belonging to a specific staging/superseded version."""
        return await asyncio.to_thread(
            self._store.delete_version_vectors,
            doc_id,
            version_id,
            user_id=user_id,
        )

    async def adelete_document(self, doc_id: str, *, user_id: str) -> DeleteDocumentResult:
        """Offload full document deletion (all versions) to a worker thread."""
        deleted = await asyncio.to_thread(
            self._store.delete_document,
            doc_id,
            user_id=user_id,
        )
        if deleted == 0:
            raise DocumentNotFoundError(f"Document '{doc_id}' not found.")
        return DeleteDocumentResult(doc_id=doc_id, deleted_chunks=deleted)

    def ingest_file(
        self,
        path: str | Path,
        *,
        user_id: str | None = None,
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
            user_id=user_id,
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
        user_id: str | None = None,
        file_type: str,
        source: str,
        page_count: int | None,
        tags: list[str] | None,
        overwrite: bool,
    ) -> IngestionResult:
        content_hash = compute_content_hash(data)
        prefixed_hash = f"sha256:{content_hash}"
        doc_id = make_doc_id(content_hash, user_id=user_id)

        existing = self._store.get_document(doc_id, user_id=user_id)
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

        # Build and upsert chunks BEFORE removing stale trailing points so an
        # embedding or Milvus failure never destroys a previously indexed document.
        ingested_at = datetime.now(UTC)
        chunks, chunk_ids = chunk_documents(
            docs,
            doc_id=doc_id,
            user_id=user_id,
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

        if existing is not None and overwrite:
            self._store.delete_stale_chunks(doc_id, set(chunk_ids), user_id=user_id)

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

    def get_document(self, doc_id: str, *, user_id: str | None = None) -> DocumentSummary:
        """Return metadata for a single indexed document or raise DocumentNotFoundError."""
        summary = self._store.get_document(doc_id, user_id=user_id)
        if summary is None:
            raise DocumentNotFoundError(f"Document '{doc_id}' not found.")
        return summary

    def delete_document(self, doc_id: str, *, user_id: str | None = None) -> DeleteDocumentResult:
        """Delete a document and all of its vectors from Zilliz Cloud."""
        deleted = self._store.delete_document(doc_id, user_id=user_id)
        if deleted == 0:
            raise DocumentNotFoundError(f"Document '{doc_id}' not found.")
        return DeleteDocumentResult(doc_id=doc_id, deleted_chunks=deleted)

    def _retrieve(
        self,
        question: str,
        *,
        user_id: str,
        top_k: int | None = None,
        score_threshold: float | None = None,
        filters: QueryFilters | None = None,
        active_version_ids: list[str] | None = None,
        active_version_by_doc: dict[str, str] | None = None,
    ) -> list[tuple[Document, float]]:
        k = top_k if top_k is not None else self._settings.default_top_k
        threshold = (
            score_threshold
            if score_threshold is not None
            else self._settings.default_score_threshold
        )
        hits = self._store.similarity_search_with_score(
            question,
            user_id=user_id,
            k=k,
            score_threshold=threshold,
            filters=filters,
            active_version_ids=active_version_ids,
        )
        if active_version_by_doc is not None:
            hits = [
                (doc, score)
                for doc, score in hits
                if active_version_by_doc.get(str((doc.metadata or {}).get("doc_id", "")))
                == (doc.metadata or {}).get("version_id")
            ]
        return hits

    def query(
        self,
        question: str,
        *,
        user_id: str,
        top_k: int | None = None,
        score_threshold: float | None = None,
        filters: QueryFilters | None = None,
        include_snippets: bool = True,
        active_version_ids: list[str] | None = None,
        active_version_by_doc: dict[str, str] | None = None,
        doc_metadata: dict[str, tuple[str, str | None]] | None = None,
    ) -> QueryResult:
        """Run retrieval + grounded Gemini generation strictly scoped to ``user_id``."""
        start = time.perf_counter()
        cleaned_question = question.strip()
        if not cleaned_question:
            raise IngestionError("Question must not be empty.")

        scored_docs = self._retrieve(
            cleaned_question,
            user_id=user_id,
            top_k=top_k,
            score_threshold=score_threshold,
            filters=filters,
            active_version_ids=active_version_ids,
            active_version_by_doc=active_version_by_doc,
        )
        if not scored_docs:
            latency_ms = int((time.perf_counter() - start) * 1000)
            return QueryResult(
                answer=(
                    "I couldn't find enough information about this in the uploaded document "
                    "to give you a reliable answer."
                ),
                sources=[],
                cited_indices=[],
                invalid_citation_indices=[],
                citation_status="no_sources",
                citation_warning=None,
                model=self._settings.gemini_chat_model or "none",
                usage=TokenUsage(),
                latency_ms=latency_ms,
            )

        raw_citations = _to_citations(
            scored_docs,
            include_snippets=include_snippets,
            doc_metadata=doc_metadata,
        )
        context = format_context([doc for doc, _ in scored_docs])
        messages = RAG_PROMPT.format_messages(
            context=context,
            question=sanitize_question(cleaned_question),
        )

        llm = self._get_chat_model()
        try:
            response = llm.invoke(messages)
        except Exception as exc:
            # Never expose raw provider SDK exception text (may contain tokens/URLs).
            logger.warning("Gemini generation failed (%s)", type(exc).__name__)
            raise GenerationError(
                "Gemini generation failed. Please try again shortly."
            ) from exc

        answer = _extract_text(response.content)
        annotated_sources, validation = validate_citations(answer, raw_citations)
        latency_ms = int((time.perf_counter() - start) * 1000)
        return QueryResult(
            answer=answer,
            sources=annotated_sources,
            cited_indices=validation.cited_indices,
            invalid_citation_indices=validation.invalid_indices,
            citation_status=validation.citation_status,
            citation_warning=validation.warning,
            model=self._settings.gemini_chat_model or getattr(llm, "model", "unknown"),
            usage=_extract_usage(response),
            latency_ms=latency_ms,
        )

    def stream_query(
        self,
        question: str,
        *,
        user_id: str,
        top_k: int | None = None,
        score_threshold: float | None = None,
        filters: QueryFilters | None = None,
        include_snippets: bool = True,
        active_version_ids: list[str] | None = None,
        active_version_by_doc: dict[str, str] | None = None,
        doc_metadata: dict[str, tuple[str, str | None]] | None = None,
    ) -> Iterator[tuple[str, dict[str, Any] | list[dict[str, Any]]]]:
        """Yield structured SSE events strictly scoped to ``user_id``."""
        start = time.perf_counter()
        cleaned_question = question.strip()
        if not cleaned_question:
            yield "error", {"code": "INVALID_QUERY", "message": "Question must not be empty."}
            return

        scored_docs = self._retrieve(
            cleaned_question,
            user_id=user_id,
            top_k=top_k,
            score_threshold=score_threshold,
            filters=filters,
            active_version_ids=active_version_ids,
            active_version_by_doc=active_version_by_doc,
        )
        if not scored_docs:
            yield "sources", []
            yield (
                "token",
                {
                    "text": (
                        "I couldn't find enough information about this in the uploaded document "
                        "to give you a reliable answer."
                    )
                },
            )
            latency_ms = int((time.perf_counter() - start) * 1000)
            yield "done", {
                "model": self._settings.gemini_chat_model or "none",
                "usage": TokenUsage().model_dump(),
                "latency_ms": latency_ms,
                "cited_indices": [],
                "invalid_citation_indices": [],
                "citation_status": "no_sources",
                "citation_warning": None,
            }
            return

        raw_citations = _to_citations(
            scored_docs,
            include_snippets=include_snippets,
            doc_metadata=doc_metadata,
        )
        yield "sources", [c.model_dump() for c in raw_citations]

        context = format_context([doc for doc, _ in scored_docs])
        messages = RAG_PROMPT.format_messages(
            context=context,
            question=sanitize_question(cleaned_question),
        )
        llm = self._get_chat_model()

        last_chunk: BaseMessage | None = None
        full_answer_parts: list[str] = []
        try:
            for chunk in llm.stream(messages):
                last_chunk = chunk
                delta = _extract_text(chunk.content)
                if delta:
                    full_answer_parts.append(delta)
                    yield "token", {"text": delta}
        except Exception as exc:
            logger.warning("Gemini streaming failed (%s)", type(exc).__name__)
            yield (
                "error",
                {
                    "code": "GENERATION_ERROR",
                    "message": "Gemini streaming failed. Please try again shortly.",
                },
            )
            return

        full_answer = "".join(full_answer_parts)
        _, validation = validate_citations(full_answer, raw_citations)
        latency_ms = int((time.perf_counter() - start) * 1000)
        usage = _extract_usage(last_chunk)
        yield "done", {
            "model": self._settings.gemini_chat_model or getattr(llm, "model", "unknown"),
            "usage": usage.model_dump(),
            "latency_ms": latency_ms,
            "cited_indices": validation.cited_indices,
            "invalid_citation_indices": validation.invalid_indices,
            "citation_status": validation.citation_status,
            "citation_warning": validation.warning,
        }

    def close(self) -> None:
        """Release underlying Milvus client resources."""
        self._store.close()
