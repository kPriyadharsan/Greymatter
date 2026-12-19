"""Document upload, listing, inspection, and deletion endpoints."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from psychobos.api.deps import get_rag_service
from psychobos.api.schemas import (
    DeleteDocumentResponse,
    DocumentListResponse,
    DocumentSummaryResponse,
    DocumentUploadResponse,
)
from psychobos.rag import FileTooLargeError, IngestionError, RAGService

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


def _parse_tags(raw_tags: str | None) -> list[str]:
    """Accept either a JSON array string or a comma-separated string of tags."""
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
        return [t.strip() for t in parsed if t.strip()]
    return [part.strip() for part in text.split(",") if part.strip()]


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
    rag: RAGService = Depends(get_rag_service),
) -> DocumentUploadResponse:
    """Upload and ingest a `.pdf`, `.txt`, or `.md` document into Qdrant."""
    max_bytes = rag.settings.max_upload_bytes
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise FileTooLargeError(
            f"File '{file.filename or 'upload'}' exceeds max upload size of "
            f"{rag.settings.max_upload_mb} MB."
        )

    parsed_tags = _parse_tags(tags)
    result = rag.ingest_bytes(
        data,
        filename=file.filename or "upload",
        source=file.filename or "upload",
        tags=parsed_tags,
        overwrite=overwrite,
    )
    if result.status == "skipped":
        response.status_code = status.HTTP_200_OK

    return DocumentUploadResponse(**result.model_dump())


@router.get("", response_model=DocumentListResponse)
def list_documents(
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tag: str | None = Query(default=None),
    rag: RAGService = Depends(get_rag_service),
) -> DocumentListResponse:
    """List indexed documents with optional tag filtering and pagination."""
    result = rag.list_documents(limit=limit, offset=offset, tag=tag)
    return DocumentListResponse(
        items=[DocumentSummaryResponse(**item.model_dump()) for item in result.items],
        total=result.total,
        limit=result.limit,
        offset=result.offset,
    )


@router.get("/{doc_id}", response_model=DocumentSummaryResponse)
def get_document(
    doc_id: str,
    rag: RAGService = Depends(get_rag_service),
) -> DocumentSummaryResponse:
    """Return metadata for a single indexed document."""
    summary = rag.get_document(doc_id)
    return DocumentSummaryResponse(**summary.model_dump())


@router.delete("/{doc_id}", response_model=DeleteDocumentResponse)
def delete_document(
    doc_id: str,
    rag: RAGService = Depends(get_rag_service),
) -> DeleteDocumentResponse:
    """Delete a document and all of its vectors from Qdrant."""
    result = rag.delete_document(doc_id)
    return DeleteDocumentResponse(**result.model_dump())
