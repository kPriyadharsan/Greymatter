"""Shared Gemini quota bucket and rolling usage event ORM models."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from greymatter.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class QuotaBucketRecord(Base):
    """Row-level lock target identifying a shared Google project/model quota."""

    __tablename__ = "quota_buckets"

    quota_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class QuotaUsageEventRecord(Base):
    """Single reserved Gemini provider request (supports rolling 1m & 24h windows)."""

    __tablename__ = "quota_usage_events"
    __table_args__ = (
        Index("ix_quota_usage_key_created", "quota_key", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quota_key: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("quota_buckets.quota_key", ondelete="CASCADE"),
        nullable=False,
    )
    requests: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    estimated_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
