"""Authenticated, owner-scoped document library CRUD, metadata, and versioning routes."""

from __future__ import annotations

import contextlib
import json
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from greymatter.api.deps import get_db_manager, get_rag_service, require_csrf, require_current_user
from greymatter.api.schemas import (
    DeleteDocumentResponse,
    DocumentListResponse,
    DocumentMetadataUpdateRequest,
    DocumentSummaryResponse,
    DocumentUploadResponse,
    DocumentVersionListResponse,
    DocumentVersionResponse,
)
from greymatter.db import DatabaseManager, classify_db_error
from greymatter.db.models import DOCUMENT_CATEGORIES, UserRecord
from greymatter.db.repositories import DocumentRepository
from greymatter.db.repositories.document_repository import _MISSING
from greymatter.rag import (
    DocumentNotFoundError,
    FileTooLargeError,
    IngestionError,
    RAGError,
    RAGService,
    VectorStoreError,
)
from greymatter.rag.chunker import make_doc_id
from greymatter.rag.exceptions import DatabaseError
from greymatter.rag.loaders import compute_content_hash, normalize_extension, sanitize_filename

logger = logging.getLogger("greymatter.documents")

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


def _parse_year(raw_year: str | None) -> int | None:
    if raw_year is None or not raw_year.strip():
        return None
    try:
        year = int(raw_year.strip())
    except ValueError as exc:
        raise IngestionError("Publication year must be a valid integer.") from exc
    if year < 1000 or year > 2200:
        raise IngestionError("Publication year must be between 1000 and 2200.")
    return year


def _default_title_from_filename(filename: str) -> str:
    stem = Path(filename).stem.replace("_", " ").replace("-", " ").strip()
    return " ".join(stem.split()) or filename


def _validate_category(raw_category: str | None) -> str:
    if not raw_category or not raw_category.strip():
        return "Other"
    cleaned = raw_category.strip()
    for allowed in DOCUMENT_CATEGORIES:
        if cleaned.lower() == allowed.lower():
            return allowed
    raise IngestionError(
        f"Invalid category '{cleaned}'. Expected one of: {', '.join(DOCUMENT_CATEGORIES)}."
    )


def _chunking_snapshot(rag: RAGService) -> dict[str, int]:
    return {
        "chunk_size": rag.settings.chunk_size,
        "chunk_overlap": rag.settings.chunk_overlap,
        "embedding_dim": rag.settings.gemini_embedding_dim,
    }


async def _run_staged_version_ingestion(
    *,
    rag: RAGService,
    db: DatabaseManager,
    user: UserRecord,
    doc_id: str,
    version_id: uuid.UUID,
    version_number: int,
    data: bytes,
    safe_name: str,
    file_type: str,
    prefixed_hash: str,
    tags_to_store: list[str] | object,
    title_val: str | object,
    author_val: str | None | object,
    subtitle_val: str | None | object,
    category_val: str | object,
    year_val: int | None | object,
    description_val: str | None | object,
) -> DocumentUploadResponse:
    """Ingest a new version under version-specific vector IDs, activate atomically, then clean."""
    user_id_str = str(user.id)
    version_id_str = str(version_id)
    effective_tags = tags_to_store if isinstance(tags_to_store, list) else []

    try:
        result = await rag.aingest_version_bytes(
            data,
            doc_id=doc_id,
            version_id=version_id_str,
            filename=safe_name,
            user_id=user_id_str,
            source=safe_name,
            tags=effective_tags,
            allow_local_fallback=False,
        )
    except Exception as exc:
        safe_err = exc.message if isinstance(exc, RAGError) else type(exc).__name__
        # Clean up any partial staging vectors for this failed attempt only.
        try:
            await rag.adelete_version_vectors(doc_id, version_id_str, user_id=user_id_str)
        except Exception as cleanup_exc:
            logger.warning(
                "Staging vector cleanup failed for doc=%s version=%s: %s",
                doc_id,
                version_id_str,
                type(cleanup_exc).__name__,
            )
        try:
            async with db.session() as session:
                await DocumentRepository(session).mark_failed(
                    doc_id=doc_id,
                    user_id=user.id,
                    version_id=version_id,
                    error_message=safe_err,
                )
        except Exception:
            pass
        raise

    previous_active_version_id: uuid.UUID | None = None
    try:
        async with db.session() as session:
            updated_doc, previous_active_version_id = await DocumentRepository(
                session
            ).activate_version(
                doc_id=doc_id,
                user_id=user.id,
                version_id=version_id,
                filename=result.filename,
                file_type=result.file_type,
                content_hash=prefixed_hash,
                file_size_bytes=len(data),
                source=safe_name,
                page_count=result.page_count,
                chunk_count=result.chunk_count,
                text_bytes=result.text_bytes,
                embedding_bytes=result.embedding_bytes,
                embedding_model=result.embedding_model,
                chunking_config=_chunking_snapshot(rag),
                tags=tags_to_store,
                title=title_val,
                author=author_val,
                subtitle=subtitle_val,
                category=category_val,
                publication_year=year_val,
                description=description_val,
            )
    except Exception as exc:
        # Neon activation failed: clean up staging vectors so old active version remains truth.
        with contextlib.suppress(Exception):
            await rag.adelete_version_vectors(doc_id, version_id_str, user_id=user_id_str)
        try:
            async with db.session() as session:
                await DocumentRepository(session).mark_failed(
                    doc_id=doc_id,
                    user_id=user.id,
                    version_id=version_id,
                    error_message="Failed to activate new document version in database.",
                )
        except Exception:
            pass
        raise classify_db_error(exc) from exc

    # Strictly AFTER Neon commits the new active version, clean up previous version's vectors.
    if previous_active_version_id is not None and previous_active_version_id != version_id:
        try:
            await rag.adelete_version_vectors(
                doc_id,
                str(previous_active_version_id),
                user_id=user_id_str,
            )
        except Exception as cleanup_exc:
            logger.warning(
                "Post-activation cleanup deferred for doc=%s superseded_version=%s: %s",
                doc_id,
                previous_active_version_id,
                type(cleanup_exc).__name__,
            )

    return DocumentUploadResponse(
        doc_id=updated_doc.doc_id,
        version_id=version_id_str,
        version_number=version_number,
        title=updated_doc.title or updated_doc.filename,
        author=updated_doc.author,
        category=updated_doc.category or "Other",
        filename=updated_doc.filename,
        file_type=updated_doc.file_type,
        content_hash=updated_doc.content_hash,
        chunk_count=updated_doc.chunk_count,
        page_count=updated_doc.page_count,
        tags=list(updated_doc.tags or []),
        status="indexed",
        ingested_at=updated_doc.indexed_at or datetime.now(UTC),
    )


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    response: Response,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    author: str | None = Form(default=None),
    subtitle: str | None = Form(default=None),
    category: str | None = Form(default=None),
    publication_year: str | None = Form(default=None),
    description: str | None = Form(default=None),
    tags: str | None = Form(default=None),
    overwrite: bool = Form(default=False),
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
) -> DocumentUploadResponse:
    """Create and ingest a new private library document for the authenticated user."""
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
    parsed_year = _parse_year(publication_year)
    parsed_category = _validate_category(category)
    resolved_title = (title.strip() if title else "") or _default_title_from_filename(safe_name)
    clean_author = author.strip() or None if author is not None else None
    clean_subtitle = subtitle.strip() or None if subtitle is not None else None
    clean_description = description.strip() or None if description is not None else None

    content_hash = compute_content_hash(data)
    prefixed_hash = f"sha256:{content_hash}"
    doc_id = make_doc_id(content_hash, user_id=str(user.id))

    try:
        async with db.session() as session:
            repo = DocumentRepository(session)
            existing = await repo.get_by_content_hash(prefixed_hash, user_id=user.id)
            if existing is not None and existing.status == "indexed" and not overwrite:
                response.status_code = status.HTTP_200_OK
                return DocumentUploadResponse(
                    doc_id=existing.doc_id,
                    version_id=(
                        str(existing.active_version_id) if existing.active_version_id else None
                    ),
                    title=existing.title or existing.filename,
                    author=existing.author,
                    category=existing.category or "Other",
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
                title=resolved_title,
                author=clean_author,
                subtitle=clean_subtitle,
                category=parsed_category,
                publication_year=parsed_year,
                description=clean_description,
                embedding_model=rag.settings.gemini_embedding_model,
                chunking_config=_chunking_snapshot(rag),
            )
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    return await _run_staged_version_ingestion(
        rag=rag,
        db=db,
        user=user,
        doc_id=target_doc_id,
        version_id=version.id,
        version_number=version.version_number,
        data=data,
        safe_name=safe_name,
        file_type=file_type,
        prefixed_hash=prefixed_hash,
        tags_to_store=parsed_tags,
        title_val=resolved_title if existing is None or title is not None else _MISSING,
        author_val=clean_author if existing is None or author is not None else _MISSING,
        subtitle_val=clean_subtitle if existing is None or subtitle is not None else _MISSING,
        category_val=parsed_category if existing is None or category is not None else _MISSING,
        year_val=parsed_year if existing is None or publication_year is not None else _MISSING,
        description_val=(
            clean_description if existing is None or description is not None else _MISSING
        ),
    )


@router.post(
    "/{doc_id}/versions",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document_version(
    doc_id: str,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    author: str | None = Form(default=None),
    subtitle: str | None = Form(default=None),
    category: str | None = Form(default=None),
    publication_year: str | None = Form(default=None),
    description: str | None = Form(default=None),
    tags: str | None = Form(default=None),
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
) -> DocumentUploadResponse:
    """Update an existing owned document with a new file version (preserves doc_id)."""
    max_bytes = rag.settings.max_upload_bytes
    data = await file.read(max_bytes + 1)
    safe_name = sanitize_filename(file.filename or "upload")
    if len(data) > max_bytes:
        raise FileTooLargeError(
            f"File '{safe_name}' exceeds max upload size of {rag.settings.max_upload_mb} MB."
        )

    ext = normalize_extension(safe_name)
    file_type = ext.lstrip(".")
    content_hash = compute_content_hash(data)
    prefixed_hash = f"sha256:{content_hash}"

    title_val: str | object = _MISSING if title is None else title.strip()
    if title is not None and not str(title_val):
        raise IngestionError("Document title must not be empty.")
    author_val: str | None | object = (
        _MISSING if author is None else (author.strip() or None)
    )
    subtitle_val: str | None | object = (
        _MISSING if subtitle is None else (subtitle.strip() or None)
    )
    category_val: str | object = _MISSING if category is None else _validate_category(category)
    year_val: int | None | object = (
        _MISSING if publication_year is None else _parse_year(publication_year)
    )
    description_val: str | None | object = (
        _MISSING if description is None else (description.strip() or None)
    )
    tags_val: list[str] | object = _MISSING if tags is None else _parse_tags(tags)

    try:
        async with db.session() as session:
            repo = DocumentRepository(session)
            existing = await repo.get(doc_id, user_id=user.id)
            if existing is None:
                raise DocumentNotFoundError(f"Document '{doc_id}' not found.")

            dup = await repo.get_by_content_hash(prefixed_hash, user_id=user.id)
            if dup is not None and dup.doc_id != doc_id:
                raise DatabaseError(
                    "This file matches the content of another document in your library.",
                    code="CONSTRAINT_VIOLATION",
                )

            effective_tags = (
                tags_val if isinstance(tags_val, list) else list(existing.tags or [])
            )
            _, version = await repo.begin_ingestion(
                doc_id=doc_id,
                user_id=user.id,
                filename=safe_name,
                file_type=file_type,
                content_hash=prefixed_hash,
                file_size_bytes=len(data),
                source=safe_name,
                tags=effective_tags,
                page_count=None,
                embedding_model=rag.settings.gemini_embedding_model,
                chunking_config=_chunking_snapshot(rag),
            )
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    return await _run_staged_version_ingestion(
        rag=rag,
        db=db,
        user=user,
        doc_id=doc_id,
        version_id=version.id,
        version_number=version.version_number,
        data=data,
        safe_name=safe_name,
        file_type=file_type,
        prefixed_hash=prefixed_hash,
        tags_to_store=tags_val,
        title_val=title_val,
        author_val=author_val,
        subtitle_val=subtitle_val,
        category_val=category_val,
        year_val=year_val,
        description_val=description_val,
    )


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tag: str | None = Query(default=None),
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    sort: str = Query(default="recent_updated", pattern="^(recent_added|recent_updated|title)$"),
    user: UserRecord = Depends(require_current_user),
    db: DatabaseManager = Depends(get_db_manager),
) -> DocumentListResponse:
    """List documents owned by the authenticated user with search, category, and sorting."""
    try:
        async with db.session() as session:
            result = await DocumentRepository(session).list_documents(
                user_id=user.id,
                limit=limit,
                offset=offset,
                tag=tag,
                search=search,
                category=category,
                sort=sort,
            )
    except ValueError as exc:
        raise IngestionError(str(exc)) from exc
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


@router.patch("/{doc_id}", response_model=DocumentSummaryResponse)
async def update_document_metadata(
    doc_id: str,
    payload: DocumentMetadataUpdateRequest,
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    db: DatabaseManager = Depends(get_db_manager),
) -> DocumentSummaryResponse:
    """Edit library metadata without re-embedding or modifying vectors."""
    fields = payload.model_fields_set
    try:
        async with db.session() as session:
            summary = await DocumentRepository(session).update_metadata(
                doc_id,
                user_id=user.id,
                title=payload.title if "title" in fields else _MISSING,
                author=payload.author if "author" in fields else _MISSING,
                subtitle=payload.subtitle if "subtitle" in fields else _MISSING,
                category=payload.category if "category" in fields else _MISSING,
                publication_year=(
                    payload.publication_year if "publication_year" in fields else _MISSING
                ),
                description=payload.description if "description" in fields else _MISSING,
                tags=payload.tags if "tags" in fields else _MISSING,
            )
    except ValueError as exc:
        raise IngestionError(str(exc)) from exc
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    if summary is None:
        raise DocumentNotFoundError(f"Document '{doc_id}' not found.")
    return DocumentSummaryResponse(**summary.model_dump())


@router.get("/{doc_id}/versions", response_model=DocumentVersionListResponse)
async def list_document_versions(
    doc_id: str,
    user: UserRecord = Depends(require_current_user),
    db: DatabaseManager = Depends(get_db_manager),
) -> DocumentVersionListResponse:
    """List version history for an owned document (no PDF download links)."""
    try:
        async with db.session() as session:
            versions = await DocumentRepository(session).list_versions(doc_id, user_id=user.id)
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    if versions is None:
        raise DocumentNotFoundError(f"Document '{doc_id}' not found.")
    return DocumentVersionListResponse(
        doc_id=doc_id,
        items=[DocumentVersionResponse(**v.model_dump()) for v in versions],
    )


@router.delete("/{doc_id}", response_model=DeleteDocumentResponse)
async def delete_document(
    doc_id: str,
    user: UserRecord = Depends(require_current_user),
    _csrf: None = Depends(require_csrf),
    rag: RAGService = Depends(get_rag_service),
    db: DatabaseManager = Depends(get_db_manager),
) -> DeleteDocumentResponse:
    """Mark deleting -> delete ALL versions' vectors from Zilliz -> delete Neon records."""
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
        result = await rag.adelete_document(doc_id, user_id=str(user.id))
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
