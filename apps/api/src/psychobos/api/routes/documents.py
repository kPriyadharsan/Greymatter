"""Authenticated, owner-scoped document CRUD endpoints (PostgreSQL + Zilliz Cloud)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from psychobos.api.deps import get_db_manager, get_rag_service, require_csrf, require_current_user
from psychobos.api.schemas import (
    DeleteDocumentResponse,
    DocumentListResponse,
    DocumentSummaryResponse,
    DocumentUploadResponse,
)
from psychobos.db import DatabaseManager, classify_db_error
from psychobos.db.models import UserRecord
from psychobos.db.repositories import DocumentRepository
from psychobos.rag import (
    DocumentNotFoundError,
    FileTooLargeError,
    IngestionError,
    RAGError,
    RAGService,
    VectorStoreError,
)
from psychobos.rag.chunker import make_doc_id
from psychobos.rag.loaders import compute_content_hash, normalize_extension, sanitize_filename

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


def _parse_tags(raw_tags: str | None) -> list[str]:
    if not raw_tags or not raw_tags.strip():
        return []
    text = raw_tags.strip()
    if text.startswith("["):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise IngestionError(f"Invalid JSON in 'tags' field: {exc}") from exc
        if not isinstance(parsed, list) or not all(isinstance(t, str) for t in parsed):
            raise IngestionError("Field 'tags' JSON must be a list of strings.")
        return sorted({t.strip() for t in parsed if t.strip()})
    return sorted({part.strip() for part in text.split(",") if part.strip()})


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    response: Response,
    file: UploadFile = File(...),
    tags: str | None = Form(default=None),
    overwrite: bool = Form(default=False),
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
) -> DocumentUploadResponse:
    """Upload and ingest a document scoped strictly to the verified session user."""
    max_bytes = rag.settings.max_upload_bytes
    data = await file.read(max_bytes + 1)
    safe_name = sanitize_filename(file.filename or "upload")
    if len(data) > max_bytes:
        raise FileTooLargeError(
            f"File '{safe_name}' exceeds max upload size of {rag.settings.max_upload_mb} MB."
        )

    ext = normalize_extension(safe_name)
    file_type = ext.lstrip(".")
    parsed_tags = _parse_tags(tags)
    content_hash = compute_content_hash(data)
    prefixed_hash = f"sha256:{content_hash}"
    user_id_str = str(user.id)
    doc_id = make_doc_id(content_hash, user_id=user_id_str)

    version_id = None
    try:
        async with db.session() as session:
            repo = DocumentRepository(session)
            existing = await repo.get_by_content_hash(prefixed_hash, user_id=user.id)
            if existing is not None and existing.status == "indexed" and not overwrite:
                response.status_code = status.HTTP_200_OK
                return DocumentUploadResponse(
                    doc_id=existing.doc_id,
                    filename=existing.filename,
                    file_type=existing.file_type,
                    content_hash=existing.content_hash,
                    chunk_count=existing.chunk_count,
                    page_count=existing.page_count,
                    tags=list(existing.tags or []),
                    status="skipped",
                    ingested_at=existing.indexed_at or existing.updated_at,
                )

            target_doc_id = existing.doc_id if existing is not None else doc_id
            _, version = await repo.begin_ingestion(
                doc_id=target_doc_id,
                user_id=user.id,
                filename=safe_name,
                file_type=file_type,
                content_hash=prefixed_hash,
                file_size_bytes=len(data),
                source=safe_name,
                tags=parsed_tags,
                page_count=None,
            )
            version_id = version.id
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    try:
        result = rag.ingest_bytes(
            data,
            filename=safe_name,
            user_id=user_id_str,
            source=safe_name,
            tags=parsed_tags,
            overwrite=overwrite,
        )
    except Exception as exc:
        safe_err = exc.message if isinstance(exc, RAGError) else type(exc).__name__
        try:
            async with db.session() as session:
                await DocumentRepository(session).mark_failed(
                    doc_id=target_doc_id,
                    user_id=user.id,
                    version_id=version_id,
                    error_message=safe_err,
                )
        except Exception:
            pass
        raise

    try:
        async with db.session() as session:
            await DocumentRepository(session).mark_indexed(
                doc_id=result.doc_id,
                user_id=user.id,
                version_id=version_id,
                filename=result.filename,
                file_type=result.file_type,
                content_hash=result.content_hash,
                file_size_bytes=len(data),
                source=safe_name,
                tags=result.tags,
                page_count=result.page_count,
                chunk_count=result.chunk_count,
            )
    except Exception as exc:
        raise classify_db_error(exc) from exc

    if result.status == "skipped":
        response.status_code = status.HTTP_200_OK

    return DocumentUploadResponse(
        doc_id=result.doc_id,
        filename=result.filename,
        file_type=result.file_type,
        content_hash=result.content_hash,
        chunk_count=result.chunk_count,
        page_count=result.page_count,
        tags=result.tags,
        status=result.status,
        ingested_at=result.ingested_at or datetime.now(UTC),
    )


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tag: str | None = Query(default=None),
    user: UserRecord = Depends(require_current_user),
    db: DatabaseManager = Depends(get_db_manager),
) -> DocumentListResponse:
    """List documents owned by the authenticated user."""
    try:
        async with db.session() as session:
            result = await DocumentRepository(session).list_documents(
                user_id=user.id,
                limit=limit,
                offset=offset,
                tag=tag,
            )
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    return DocumentListResponse(
        items=[DocumentSummaryResponse(**item.model_dump()) for item in result.items],
        total=result.total,
        limit=result.limit,
        offset=result.offset,
    )


@router.get("/{doc_id}", response_model=DocumentSummaryResponse)
async def get_document(
    doc_id: str,
    user: UserRecord = Depends(require_current_user),
    db: DatabaseManager = Depends(get_db_manager),
) -> DocumentSummaryResponse:
    """Return metadata for a document owned by the authenticated user (404 otherwise)."""
    try:
        async with db.session() as session:
            summary = await DocumentRepository(session).get_summary(doc_id, user_id=user.id)
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    if summary is None:
        raise DocumentNotFoundError(f"Document '{doc_id}' not found.")
    return DocumentSummaryResponse(**summary.model_dump())


@router.delete("/{doc_id}", response_model=DeleteDocumentResponse)
async def delete_document(
    doc_id: str,
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
) -> DeleteDocumentResponse:
    """Safely delete owned vectors from Zilliz Cloud before deleting PostgreSQL metadata."""
    try:
        async with db.session() as session:
            marked = await DocumentRepository(session).mark_deleting(doc_id, user_id=user.id)
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    if marked is None:
        raise DocumentNotFoundError(f"Document '{doc_id}' not found.")

    deleted_chunks = 0
    try:
        result = rag.delete_document(doc_id, user_id=str(user.id))
        deleted_chunks = result.deleted_chunks
    except DocumentNotFoundError:
        deleted_chunks = 0
    except VectorStoreError:
        raise

    try:
        async with db.session() as session:
            await DocumentRepository(session).delete_record(doc_id, user_id=user.id)
    except Exception as exc:
        raise classify_db_error(exc) from exc

    return DeleteDocumentResponse(doc_id=doc_id, deleted_chunks=deleted_chunks)
