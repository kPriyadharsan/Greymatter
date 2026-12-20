"""DocumentVersion ORM model tracking staging, active, superseded, and failed versions."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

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

from greymatter.db.base import Base, PortableJSON

if TYPE_CHECKING:
    from greymatter.db.models.document import DocumentRecord

VERSION_STATUSES = ("pending", "processing", "indexed", "superseded", "failed")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class DocumentVersionRecord(Base):
    """Individual ingestion version for a document (never stores raw file bytes)."""

    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("doc_id", "version_number", name="uq_doc_version_number"),
        CheckConstraint(
            "status IN ('pending', 'processing', 'indexed', 'superseded', 'failed')",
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
    filename: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    chunking_config: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON, nullable=False, default=dict
    )
    text_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    embedding_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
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
