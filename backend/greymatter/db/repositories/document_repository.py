"""Repository encapsulating PostgreSQL document, version, and storage queries."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from greymatter.db.models.document import DOCUMENT_CATEGORIES, DocumentRecord
from greymatter.db.models.document_version import DocumentVersionRecord
from greymatter.rag.models import (
    DocumentListResult,
    DocumentSummary,
    DocumentVersionSummary,
    StorageSummary,
)

_MISSING: Any = object()


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _normalize_category(category: str | None) -> str:
    if not category:
        return "Other"
    cleaned = category.strip()
    for allowed in DOCUMENT_CATEGORIES:
        if cleaned.lower() == allowed.lower():
            return allowed
    raise ValueError(
        f"Invalid category '{category}'. Expected one of: {', '.join(DOCUMENT_CATEGORIES)}."
    )


def _to_summary(
    record: DocumentRecord,
    *,
    active_version_number: int | None = None,
    version_count: int = 0,
) -> DocumentSummary:
    return DocumentSummary(
        doc_id=record.doc_id,
        title=record.title or record.filename,
        author=record.author,
        subtitle=record.subtitle,
        category=record.category or "Other",
        publication_year=record.publication_year,
        description=record.description,
        filename=record.filename,
        file_type=record.file_type,
        content_hash=record.content_hash,
        source=record.source,
        chunk_count=record.chunk_count,
        page_count=record.page_count,
        tags=list(record.tags or []),
        ingested_at=record.indexed_at or record.updated_at or record.created_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
        status=record.status,
        file_size_bytes=record.file_size_bytes,
        active_version_id=str(record.active_version_id) if record.active_version_id else None,
        active_version_number=active_version_number,
        version_count=version_count,
        last_error=record.last_error,
    )


def _to_version_summary(
    version: DocumentVersionRecord,
    *,
    active_version_id: uuid.UUID | None,
) -> DocumentVersionSummary:
    return DocumentVersionSummary(
        id=str(version.id),
        doc_id=version.doc_id,
        version_number=version.version_number,
        filename=version.filename,
        content_hash=version.content_hash,
        file_size_bytes=version.file_size_bytes,
        page_count=version.page_count,
        chunk_count=version.chunk_count,
        embedding_model=version.embedding_model,
        chunking_config=dict(version.chunking_config or {}),
        text_bytes=version.text_bytes,
        embedding_bytes=version.embedding_bytes,
        status=version.status,
        is_active=(active_version_id is not None and version.id == active_version_id),
        created_at=version.created_at,
        completed_at=version.completed_at,
        last_error=version.last_error,
    )


@dataclass(frozen=True, slots=True)
class ActiveRetrievalContext:
    """Authoritative active versions and citation metadata for a user's indexed library."""

    active_version_ids: list[str]
    doc_metadata: dict[str, tuple[str, str | None]]  # doc_id -> (title, author)
    active_version_by_doc: dict[str, str]  # doc_id -> active version_id


class DocumentRepository:
    """Async repository for `documents` and `document_versions` scoped by ``user_id``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, doc_id: str, *, user_id: uuid.UUID) -> DocumentRecord | None:
        stmt = select(DocumentRecord).where(
            DocumentRecord.doc_id == doc_id,
            DocumentRecord.user_id == user_id,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_by_content_hash(
        self,
        content_hash: str,
        *,
        user_id: uuid.UUID,
    ) -> DocumentRecord | None:
        stmt = select(DocumentRecord).where(
            DocumentRecord.user_id == user_id,
            DocumentRecord.content_hash == content_hash,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def _version_stats_map(
        self,
        doc_ids: list[str],
        active_version_ids: dict[str, uuid.UUID | None],
    ) -> dict[str, tuple[int | None, int]]:
        if not doc_ids:
            return {}
        stmt = select(
            DocumentVersionRecord.doc_id,
            DocumentVersionRecord.id,
            DocumentVersionRecord.version_number,
        ).where(DocumentVersionRecord.doc_id.in_(doc_ids))
        rows = (await self._session.execute(stmt)).all()
        counts: dict[str, int] = {d: 0 for d in doc_ids}
        active_nums: dict[str, int | None] = {d: None for d in doc_ids}
        for doc_id, ver_id, ver_num in rows:
            counts[doc_id] = counts.get(doc_id, 0) + 1
            if active_version_ids.get(doc_id) == ver_id:
                active_nums[doc_id] = ver_num
        return {d: (active_nums[d], counts[d]) for d in doc_ids}

    async def get_summary(self, doc_id: str, *, user_id: uuid.UUID) -> DocumentSummary | None:
        record = await self.get(doc_id, user_id=user_id)
        if record is None:
            return None
        stats = await self._version_stats_map(
            [record.doc_id],
            {record.doc_id: record.active_version_id},
        )
        active_num, ver_count = stats.get(record.doc_id, (None, 0))
        return _to_summary(
            record,
            active_version_number=active_num,
            version_count=ver_count,
        )

    async def list_documents(
        self,
        *,
        user_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
        tag: str | None = None,
        search: str | None = None,
        category: str | None = None,
        sort: str = "recent_updated",
    ) -> DocumentListResult:
        stmt = select(DocumentRecord).where(DocumentRecord.user_id == user_id)

        if category and category.strip() and category.strip().lower() != "all":
            normalized_cat = _normalize_category(category)
            stmt = stmt.where(DocumentRecord.category == normalized_cat)

        if sort == "recent_added":
            stmt = stmt.order_by(DocumentRecord.created_at.desc())
        elif sort == "title":
            stmt = stmt.order_by(
                func.lower(DocumentRecord.title).asc(),
                DocumentRecord.created_at.desc(),
            )
        else:
            stmt = stmt.order_by(DocumentRecord.updated_at.desc())

        rows = list((await self._session.execute(stmt)).scalars().all())

        if tag:
            normalized_tag = tag.strip()
            rows = [r for r in rows if normalized_tag in (r.tags or [])]

        if search and search.strip():
            needle = search.strip().lower()
            rows = [
                r
                for r in rows
                if needle in (r.title or r.filename).lower()
                or needle in (r.author or "").lower()
                or needle in r.filename.lower()
            ]

        total = len(rows)
        page = rows[offset : offset + limit]
        stats = await self._version_stats_map(
            [r.doc_id for r in page],
            {r.doc_id: r.active_version_id for r in page},
        )
        items = [
            _to_summary(
                r,
                active_version_number=stats.get(r.doc_id, (None, 0))[0],
                version_count=stats.get(r.doc_id, (None, 0))[1],
            )
            for r in page
        ]
        return DocumentListResult(
            items=items,
            total=total,
            limit=limit,
            offset=offset,
        )

    async def list_versions(
        self,
        doc_id: str,
        *,
        user_id: uuid.UUID,
    ) -> list[DocumentVersionSummary] | None:
        doc = await self.get(doc_id, user_id=user_id)
        if doc is None:
            return None
        stmt = (
            select(DocumentVersionRecord)
            .where(DocumentVersionRecord.doc_id == doc_id)
            .order_by(DocumentVersionRecord.version_number.desc())
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_version_summary(v, active_version_id=doc.active_version_id) for v in rows]

    async def update_metadata(
        self,
        doc_id: str,
        *,
        user_id: uuid.UUID,
        title: str | object = _MISSING,
        author: str | None | object = _MISSING,
        subtitle: str | None | object = _MISSING,
        category: str | object = _MISSING,
        publication_year: int | None | object = _MISSING,
        description: str | None | object = _MISSING,
        tags: list[str] | object = _MISSING,
    ) -> DocumentSummary | None:
        doc = await self.get(doc_id, user_id=user_id)
        if doc is None:
            return None

        if title is not _MISSING:
            cleaned_title = str(title).strip()
            if not cleaned_title:
                raise ValueError("Document title must not be empty.")
            doc.title = cleaned_title
        if author is not _MISSING:
            doc.author = str(author).strip() or None if author is not None else None
        if subtitle is not _MISSING:
            doc.subtitle = str(subtitle).strip() or None if subtitle is not None else None
        if category is not _MISSING:
            doc.category = _normalize_category(str(category) if category is not None else None)
        if publication_year is not _MISSING:
            doc.publication_year = publication_year  # type: ignore[assignment]
        if description is not _MISSING:
            doc.description = (
                str(description).strip() or None if description is not None else None
            )
        if tags is not _MISSING:
            raw_tags = tags if isinstance(tags, list) else []
            doc.tags = sorted({t.strip() for t in raw_tags if t and t.strip()})

        doc.updated_at = _utcnow()
        await self._session.commit()
        return await self.get_summary(doc_id, user_id=user_id)

    async def begin_ingestion(
        self,
        *,
        doc_id: str,
        user_id: uuid.UUID,
        filename: str,
        file_type: str,
        content_hash: str,
        file_size_bytes: int,
        source: str,
        tags: list[str],
        page_count: int | None,
        title: str | None = None,
        author: str | None = None,
        subtitle: str | None = None,
        category: str | None = None,
        publication_year: int | None = None,
        description: str | None = None,
        embedding_model: str | None = None,
        chunking_config: dict[str, Any] | None = None,
    ) -> tuple[DocumentRecord, DocumentVersionRecord]:
        """Create a new owned doc or stage a new version for an existing owned doc."""
        now = _utcnow()
        doc = await self.get(doc_id, user_id=user_id)
        normalized_cat = _normalize_category(category) if category is not None else "Other"
        clean_title = (title or "").strip()

        if doc is None:
            doc = DocumentRecord(
                doc_id=doc_id,
                user_id=user_id,
                title=clean_title or filename,
                author=(author.strip() or None) if author else None,
                subtitle=(subtitle.strip() or None) if subtitle else None,
                category=normalized_cat,
                publication_year=publication_year,
                description=(description.strip() or None) if description else None,
                filename=filename,
                file_type=file_type,
                content_hash=content_hash,
                file_size_bytes=file_size_bytes,
                source=source,
                tags=list(tags),
                page_count=page_count,
                chunk_count=0,
                status="processing",
                created_at=now,
                updated_at=now,
            )
            self._session.add(doc)
            await self._session.flush()
            next_version = 1
        else:
            max_ver = await self._session.scalar(
                select(func.max(DocumentVersionRecord.version_number)).where(
                    DocumentVersionRecord.doc_id == doc_id
                )
            )
            next_version = int(max_ver or 0) + 1
            # Do NOT clobber active status or existing metadata while staging a replacement.
            if doc.active_version_id is None and doc.status != "indexed":
                doc.status = "processing"
            doc.updated_at = now

        version = DocumentVersionRecord(
            id=uuid.uuid4(),
            doc_id=doc_id,
            version_number=next_version,
            filename=filename,
            content_hash=content_hash,
            file_size_bytes=file_size_bytes,
            page_count=page_count,
            chunk_count=0,
            embedding_model=embedding_model,
            chunking_config=dict(chunking_config or {}),
            text_bytes=0,
            embedding_bytes=0,
            status="processing",
            created_at=now,
        )
        self._session.add(version)
        await self._session.commit()
        await self._session.refresh(doc)
        await self._session.refresh(version)
        return doc, version

    async def activate_version(
        self,
        *,
        doc_id: str,
        user_id: uuid.UUID,
        version_id: uuid.UUID,
        filename: str,
        file_type: str,
        content_hash: str,
        file_size_bytes: int,
        source: str,
        page_count: int | None,
        chunk_count: int,
        text_bytes: int,
        embedding_bytes: int,
        embedding_model: str | None,
        chunking_config: dict[str, Any] | None = None,
        tags: list[str] | object = _MISSING,
        title: str | object = _MISSING,
        author: str | None | object = _MISSING,
        subtitle: str | None | object = _MISSING,
        category: str | object = _MISSING,
        publication_year: int | None | object = _MISSING,
        description: str | None | object = _MISSING,
    ) -> tuple[DocumentRecord, uuid.UUID | None]:
        """Atomically activate ``version_id`` and mark any previous active version superseded.

        Returns ``(updated_doc, previous_active_version_id)`` so callers can clean up old
        vectors strictly AFTER Neon commits the switch.
        """
        now = _utcnow()
        doc = await self.get(doc_id, user_id=user_id)
        version = await self._session.get(DocumentVersionRecord, version_id)
        if doc is None or version is None or version.doc_id != doc_id:
            raise ValueError(f"Document '{doc_id}' or version '{version_id}' missing.")

        previous_active_id = (
            doc.active_version_id
            if doc.active_version_id is not None and doc.active_version_id != version.id
            else None
        )
        if previous_active_id is not None:
            prev_ver = await self._session.get(DocumentVersionRecord, previous_active_id)
            if prev_ver is not None and prev_ver.doc_id == doc_id:
                prev_ver.status = "superseded"

        version.status = "indexed"
        version.filename = filename
        version.page_count = page_count
        version.chunk_count = chunk_count
        version.text_bytes = max(0, text_bytes)
        version.embedding_bytes = max(0, embedding_bytes)
        version.embedding_model = embedding_model
        if chunking_config is not None:
            version.chunking_config = dict(chunking_config)
        version.completed_at = now
        version.last_error = None

        doc.filename = filename
        doc.file_type = file_type
        doc.content_hash = content_hash
        doc.file_size_bytes = file_size_bytes
        doc.source = source
        doc.page_count = page_count
        doc.chunk_count = chunk_count
        doc.status = "indexed"
        doc.active_version_id = version.id
        doc.indexed_at = now
        doc.updated_at = now
        doc.last_error = None

        if title is not _MISSING and str(title).strip():
            doc.title = str(title).strip()
        if author is not _MISSING:
            doc.author = str(author).strip() or None if author is not None else None
        if subtitle is not _MISSING:
            doc.subtitle = str(subtitle).strip() or None if subtitle is not None else None
        if category is not _MISSING and category is not None:
            doc.category = _normalize_category(str(category))
        if publication_year is not _MISSING:
            doc.publication_year = publication_year  # type: ignore[assignment]
        if description is not _MISSING:
            doc.description = (
                str(description).strip() or None if description is not None else None
            )
        if tags is not _MISSING:
            raw_tags = tags if isinstance(tags, list) else []
            doc.tags = sorted({t.strip() for t in raw_tags if t and t.strip()})

        await self._session.commit()
        await self._session.refresh(doc)
        return doc, previous_active_id

    async def mark_indexed(
        self,
        *,
        doc_id: str,
        user_id: uuid.UUID,
        version_id: uuid.UUID,
        filename: str,
        file_type: str,
        content_hash: str,
        file_size_bytes: int,
        source: str,
        tags: list[str],
        page_count: int | None,
        chunk_count: int,
        text_bytes: int = 0,
        embedding_bytes: int = 0,
        embedding_model: str | None = None,
    ) -> DocumentRecord:
        doc, _ = await self.activate_version(
            doc_id=doc_id,
            user_id=user_id,
            version_id=version_id,
            filename=filename,
            file_type=file_type,
            content_hash=content_hash,
            file_size_bytes=file_size_bytes,
            source=source,
            tags=tags,
            page_count=page_count,
            chunk_count=chunk_count,
            text_bytes=text_bytes,
            embedding_bytes=embedding_bytes,
            embedding_model=embedding_model,
        )
        return doc

    async def mark_failed(
        self,
        *,
        doc_id: str,
        user_id: uuid.UUID,
        version_id: uuid.UUID | None,
        error_message: str,
    ) -> None:
        now = _utcnow()
        safe_error = error_message[:1000]
        if version_id is not None:
            version = await self._session.get(DocumentVersionRecord, version_id)
            if version is not None and version.doc_id == doc_id:
                version.status = "failed"
                version.completed_at = now
                version.last_error = safe_error

        doc = await self.get(doc_id, user_id=user_id)
        if doc is not None:
            # Never degrade a document that still has a healthy active version.
            if doc.active_version_id is None:
                doc.status = "failed"
            doc.last_error = safe_error
            doc.updated_at = now
        await self._session.commit()

    async def get_active_retrieval_context(
        self,
        user_id: uuid.UUID,
    ) -> ActiveRetrievalContext:
        """Return authoritative active version IDs and title/author metadata for retrieval."""
        stmt = select(DocumentRecord).where(
            DocumentRecord.user_id == user_id,
            DocumentRecord.status == "indexed",
            DocumentRecord.active_version_id.is_not(None),
        )
        docs = (await self._session.execute(stmt)).scalars().all()
        active_version_ids: list[str] = []
        doc_metadata: dict[str, tuple[str, str | None]] = {}
        active_version_by_doc: dict[str, str] = {}
        for doc in docs:
            if doc.active_version_id is None:
                continue
            vid = str(doc.active_version_id)
            active_version_ids.append(vid)
            active_version_by_doc[doc.doc_id] = vid
            doc_metadata[doc.doc_id] = (doc.title or doc.filename, doc.author)
        return ActiveRetrievalContext(
            active_version_ids=active_version_ids,
            doc_metadata=doc_metadata,
            active_version_by_doc=active_version_by_doc,
        )

    async def get_storage_summary(
        self,
        user_id: uuid.UUID,
        *,
        embedding_dim: int,
    ) -> StorageSummary:
        """Compute per-user estimated storage metrics directly from Neon metadata."""
        docs_stmt = select(DocumentRecord).where(DocumentRecord.user_id == user_id)
        docs = (await self._session.execute(docs_stmt)).scalars().all()
        if not docs:
            return StorageSummary(
                documents_count=0,
                active_versions_count=0,
                previous_versions_count=0,
                failed_versions_count=0,
                active_chunks_count=0,
                estimated_text_bytes=0,
                estimated_embedding_bytes=0,
                estimated_total_bytes=0,
                embedding_dim=embedding_dim,
                bytes_per_float=4,
                is_estimate=True,
            )

        doc_ids = [d.doc_id for d in docs]
        active_ids = {d.active_version_id for d in docs if d.active_version_id is not None}

        vers_stmt = select(DocumentVersionRecord).where(
            DocumentVersionRecord.doc_id.in_(doc_ids)
        )
        versions = (await self._session.execute(vers_stmt)).scalars().all()

        active_versions_count = 0
        previous_versions_count = 0
        failed_versions_count = 0
        active_chunks = 0
        est_text_bytes = 0
        est_embed_bytes = 0
        bytes_per_float = 4

        for v in versions:
            if v.id in active_ids:
                active_versions_count += 1
                active_chunks += int(v.chunk_count or 0)
                est_text_bytes += int(v.text_bytes or 0)
                if v.embedding_bytes and v.embedding_bytes > 0:
                    est_embed_bytes += int(v.embedding_bytes)
                else:
                    est_embed_bytes += int(v.chunk_count or 0) * embedding_dim * bytes_per_float
            elif v.status == "superseded":
                previous_versions_count += 1
            elif v.status == "failed":
                failed_versions_count += 1

        return StorageSummary(
            documents_count=len(docs),
            active_versions_count=active_versions_count,
            previous_versions_count=previous_versions_count,
            failed_versions_count=failed_versions_count,
            active_chunks_count=active_chunks,
            estimated_text_bytes=est_text_bytes,
            estimated_embedding_bytes=est_embed_bytes,
            estimated_total_bytes=est_text_bytes + est_embed_bytes,
            embedding_dim=embedding_dim,
            bytes_per_float=bytes_per_float,
            is_estimate=True,
        )

    async def list_version_ids_for_doc(
        self,
        doc_id: str,
        *,
        user_id: uuid.UUID,
    ) -> list[str]:
        doc = await self.get(doc_id, user_id=user_id)
        if doc is None:
            return []
        stmt = select(DocumentVersionRecord.id).where(DocumentVersionRecord.doc_id == doc_id)
        return [str(v) for v in (await self._session.execute(stmt)).scalars().all()]

    async def mark_deleting(self, doc_id: str, *, user_id: uuid.UUID) -> DocumentRecord | None:
        doc = await self.get(doc_id, user_id=user_id)
        if doc is None:
            return None
        doc.status = "deleting"
        doc.updated_at = _utcnow()
        await self._session.commit()
        await self._session.refresh(doc)
        return doc

    async def delete_record(self, doc_id: str, *, user_id: uuid.UUID) -> bool:
        doc = await self.get(doc_id, user_id=user_id)
        if doc is None:
            return False
        await self._session.delete(doc)
        await self._session.commit()
        return True

    async def list_legacy_unowned(self) -> list[DocumentRecord]:
        """Return legacy documents whose ``user_id`` is currently NULL."""
        stmt = select(DocumentRecord).where(DocumentRecord.user_id.is_(None))
        return list((await self._session.execute(stmt)).scalars().all())

    async def claim_legacy_documents(self, user_id: uuid.UUID) -> list[str]:
        """Assign ``user_id`` only to documents where ``user_id IS NULL``."""
        legacy = await self.list_legacy_unowned()
        claimed_ids: list[str] = []
        now = _utcnow()
        for doc in legacy:
            doc.user_id = user_id
            doc.updated_at = now
            claimed_ids.append(doc.doc_id)
        if claimed_ids:
            await self._session.commit()
        return claimed_ids

    async def upsert_from_backfill(self, summary: DocumentSummary) -> bool:
        """Idempotently insert a legacy document record (kept unowned, user_id=None)."""
        existing = await self._session.get(DocumentRecord, summary.doc_id)
        if existing is not None:
            return False

        now = _utcnow()
        doc = DocumentRecord(
            doc_id=summary.doc_id,
            user_id=None,
            title=summary.title or summary.filename,
            author=summary.author,
            subtitle=summary.subtitle,
            category=summary.category or "Other",
            publication_year=summary.publication_year,
            description=summary.description,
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
            filename=summary.filename,
            content_hash=summary.content_hash,
            file_size_bytes=summary.file_size_bytes or 0,
            page_count=summary.page_count,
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
