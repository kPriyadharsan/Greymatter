"""DocumentVersion ORM model tracking ingestion attempts and active versions."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from psychobos.db.base import Base

if TYPE_CHECKING:
    from psychobos.db.models.document import DocumentRecord


def _utcnow() -> datetime:
    return datetime.now(UTC)


class DocumentVersionRecord(Base):
    """Individual ingestion version for a document."""

    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("doc_id", "version_number", name="uq_doc_version_number"),
        CheckConstraint(
            "status IN ('pending', 'processing', 'indexed', 'failed')",
            name="ck_document_versions_status",
        ),
        Index("ix_document_versions_doc_id", "doc_id"),
        Index("ix_document_versions_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doc_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("documents.doc_id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    document: Mapped[DocumentRecord] = relationship(
        "DocumentRecord",
        back_populates="versions",
        foreign_keys=[doc_id],
    )
