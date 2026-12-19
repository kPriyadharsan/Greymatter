"""Repository encapsulating all PostgreSQL document & version queries."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from psychobos.db.models.document import DocumentRecord
from psychobos.db.models.document_version import DocumentVersionRecord
from psychobos.rag.models import DocumentListResult, DocumentSummary


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _to_summary(record: DocumentRecord) -> DocumentSummary:
    return DocumentSummary(
        doc_id=record.doc_id,
        filename=record.filename,
        file_type=record.file_type,
        content_hash=record.content_hash,
        source=record.source,
        chunk_count=record.chunk_count,
        page_count=record.page_count,
        tags=list(record.tags or []),
        ingested_at=record.indexed_at or record.updated_at or record.created_at,
        status=record.status,
        file_size_bytes=record.file_size_bytes,
        active_version_id=str(record.active_version_id) if record.active_version_id else None,
        last_error=record.last_error,
    )


class DocumentRepository:
    """Async repository for `documents` and `document_versions` tables."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, doc_id: str) -> DocumentRecord | None:
        return await self._session.get(DocumentRecord, doc_id)

    async def get_summary(self, doc_id: str) -> DocumentSummary | None:
        record = await self.get(doc_id)
        return _to_summary(record) if record is not None else None

    async def list_documents(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        tag: str | None = None,
    ) -> DocumentListResult:
        stmt = select(DocumentRecord).order_by(DocumentRecord.updated_at.desc())
        rows = (await self._session.execute(stmt)).scalars().all()

        if tag:
            normalized = tag.strip()
            rows = [r for r in rows if normalized in (r.tags or [])]

        total = len(rows)
        page = rows[offset : offset + limit]
        return DocumentListResult(
            items=[_to_summary(r) for r in page],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def begin_ingestion(
        self,
        *,
        doc_id: str,
        filename: str,
        file_type: str,
        content_hash: str,
        file_size_bytes: int,
        source: str,
        tags: list[str],
        page_count: int | None,
    ) -> tuple[DocumentRecord, DocumentVersionRecord]:
        """Create or update document to `processing` and create next `DocumentVersionRecord`."""
        now = _utcnow()
        doc = await self.get(doc_id)
        if doc is None:
            doc = DocumentRecord(
                doc_id=doc_id,
                filename=filename,
                file_type=file_type,
                content_hash=content_hash,
                file_size_bytes=file_size_bytes,
                source=source,
                tags=list(tags),
                page_count=page_count,
                chunk_count=0,
                status="pending",
                created_at=now,
                updated_at=now,
            )
            self._session.add(doc)
            await self._session.flush()
            next_version = 1
        else:
            # Keep previous active_version_id and chunk_count intact until new version succeeds.
            max_ver = await self._session.scalar(
                select(func.max(DocumentVersionRecord.version_number)).where(
                    DocumentVersionRecord.doc_id == doc_id
                )
            )
            next_version = int(max_ver or 0) + 1
            if doc.status != "indexed":
                doc.status = "processing"
            doc.updated_at = now

        version = DocumentVersionRecord(
            id=uuid.uuid4(),
            doc_id=doc_id,
            version_number=next_version,
            content_hash=content_hash,
            file_size_bytes=file_size_bytes,
            chunk_count=0,
            status="processing",
            created_at=now,
        )
        self._session.add(version)
        await self._session.commit()
        await self._session.refresh(doc)
        await self._session.refresh(version)
        return doc, version

    async def mark_indexed(
        self,
        *,
        doc_id: str,
        version_id: uuid.UUID,
        filename: str,
        file_type: str,
        content_hash: str,
        file_size_bytes: int,
        source: str,
        tags: list[str],
        page_count: int | None,
        chunk_count: int,
    ) -> DocumentRecord:
        """Promote the completed version to active and mark document `indexed`."""
        now = _utcnow()
        doc = await self.get(doc_id)
        version = await self._session.get(DocumentVersionRecord, version_id)
        if doc is None or version is None:
            raise ValueError(f"Document '{doc_id}' or version '{version_id}' missing.")

        version.status = "indexed"
        version.chunk_count = chunk_count
        version.completed_at = now
        version.last_error = None

        doc.filename = filename
        doc.file_type = file_type
        doc.content_hash = content_hash
        doc.file_size_bytes = file_size_bytes
        doc.source = source
        doc.tags = list(tags)
        doc.page_count = page_count
        doc.chunk_count = chunk_count
        doc.status = "indexed"
        doc.active_version_id = version.id
        doc.indexed_at = now
        doc.updated_at = now
        doc.last_error = None

        await self._session.commit()
        await self._session.refresh(doc)
        return doc

    async def mark_failed(
        self,
        *,
        doc_id: str,
        version_id: uuid.UUID | None,
        error_message: str,
    ) -> None:
        """Record sanitized failure without clobbering a previously indexed active version."""
        now = _utcnow()
        safe_error = error_message[:1000]
        if version_id is not None:
            version = await self._session.get(DocumentVersionRecord, version_id)
            if version is not None:
                version.status = "failed"
                version.completed_at = now
                version.last_error = safe_error

        doc = await self.get(doc_id)
        if doc is not None:
            if doc.active_version_id is None:
                doc.status = "failed"
            doc.last_error = safe_error
            doc.updated_at = now
        await self._session.commit()

    async def mark_deleting(self, doc_id: str) -> DocumentRecord | None:
        doc = await self.get(doc_id)
        if doc is None:
            return None
        doc.status = "deleting"
        doc.updated_at = _utcnow()
        await self._session.commit()
        await self._session.refresh(doc)
        return doc

    async def delete_record(self, doc_id: str) -> bool:
        doc = await self.get(doc_id)
        if doc is None:
            return False
        await self._session.delete(doc)
        await self._session.commit()
        return True

    async def upsert_from_backfill(self, summary: DocumentSummary) -> bool:
        """Idempotently insert a document record reconstructed from Zilliz metadata.

        Returns True if inserted, False if a record already existed.
        """
        existing = await self.get(summary.doc_id)
        if existing is not None:
            return False

        now = _utcnow()
        doc = DocumentRecord(
            doc_id=summary.doc_id,
            filename=summary.filename,
            file_type=summary.file_type,
            content_hash=summary.content_hash,
            file_size_bytes=summary.file_size_bytes or 0,
            source=summary.source,
            tags=list(summary.tags or []),
            page_count=summary.page_count,
            chunk_count=summary.chunk_count,
            status="indexed",
            created_at=summary.ingested_at or now,
            updated_at=now,
            indexed_at=summary.ingested_at or now,
        )
        self._session.add(doc)
        await self._session.flush()

        version = DocumentVersionRecord(
            id=uuid.uuid4(),
            doc_id=summary.doc_id,
            version_number=1,
            content_hash=summary.content_hash,
            file_size_bytes=summary.file_size_bytes or 0,
            chunk_count=summary.chunk_count,
            status="indexed",
            created_at=summary.ingested_at or now,
            completed_at=summary.ingested_at or now,
        )
        self._session.add(version)
        await self._session.flush()
        doc.active_version_id = version.id
        await self._session.commit()
        return True
