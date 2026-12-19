"""SQLAlchemy declarative base and portable column types."""

from __future__ import annotations

from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase

# Uses JSONB on PostgreSQL (Neon) and standard JSON on SQLite (offline tests).
PortableJSON = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    """Shared SQLAlchemy 2.x declarative base for all ORM models."""
