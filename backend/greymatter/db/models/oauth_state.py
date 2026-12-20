"""Short-lived OAuth state ORM model supporting PKCE (S256), nonce, and replay prevention."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from greymatter.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class OAuthStateRecord(Base):
    """Single-use Google OAuth Authorization Code + PKCE state record."""

    __tablename__ = "oauth_states"
    __table_args__ = (
        Index("ix_oauth_states_state_hash", "state_hash", unique=True),
        Index("ix_oauth_states_expires_at", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    state_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    nonce: Mapped[str] = mapped_column(String(128), nullable=False)
    pkce_verifier: Mapped[str] = mapped_column(String(256), nullable=False)
    return_to: Mapped[str] = mapped_column(String(512), nullable=False, default="/")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
