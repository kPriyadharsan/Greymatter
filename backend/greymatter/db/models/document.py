"""Document ORM model (relational source of truth for private library metadata)."""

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
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from greymatter.db.base import Base, PortableJSON

if TYPE_CHECKING:
    from greymatter.db.models.document_version import DocumentVersionRecord

DOCUMENT_STATUSES = ("pending", "processing", "indexed", "failed", "deleting")
DOCUMENT_CATEGORIES = ("Book", "Research Paper", "Notes", "Documentation", "Other")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class DocumentRecord(Base):
    """Persistent metadata record for an indexed document (no binary bytes stored)."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'indexed', 'failed', 'deleting')",
            name="ck_documents_status",
        ),
        CheckConstraint(
            "category IN ('Book', 'Research Paper', 'Notes', 'Documentation', 'Other')",
            name="ck_documents_category",
        ),
        Index("ix_documents_status", "status"),
        Index("ix_documents_updated_at", "updated_at"),
        Index("ix_documents_user_id", "user_id"),
        Index("ix_documents_category", "category"),
        Index(
            "uq_documents_user_content_hash",
            "user_id",
            "content_hash",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
            sqlite_where=text("user_id IS NOT NULL"),
        ),
    )

    doc_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", name="fk_documents_user_id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    author: Mapped[str | None] = mapped_column(String(256), nullable=True)
    subtitle: Mapped[str | None] = mapped_column(String(512), nullable=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="Other")
    publication_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    file_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    source: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    tags: Mapped[list[str]] = mapped_column(PortableJSON, nullable=False, default=list)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    active_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "document_versions.id",
            name="fk_documents_active_version_id",
            ondelete="SET NULL",
            use_alter=True,
        ),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    versions: Mapped[list[DocumentVersionRecord]] = relationship(
        "DocumentVersionRecord",
        back_populates="document",
        foreign_keys="DocumentVersionRecord.doc_id",
        cascade="all, delete-orphan",
    )

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "title": self.title or self.filename,
            "author": self.author,
            "subtitle": self.subtitle,
            "category": self.category,
            "publication_year": self.publication_year,
            "description": self.description,
            "filename": self.filename,
            "file_type": self.file_type,
            "content_hash": self.content_hash,
            "file_size_bytes": self.file_size_bytes,
            "source": self.source,
            "tags": list(self.tags or []),
            "page_count": self.page_count,
            "chunk_count": self.chunk_count,
            "status": self.status,
            "active_version_id": str(self.active_version_id) if self.active_version_id else None,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "indexed_at": self.indexed_at,
            "last_error": self.last_error,
        }
