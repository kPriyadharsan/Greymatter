"""Async SQLAlchemy 2.x engine/session lifecycle configured for Neon PostgreSQL."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError, SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from greymatter.core.config import Settings, is_configured_value, normalize_postgres_url
from greymatter.rag.exceptions import DatabaseError

logger = logging.getLogger("greymatter.db")
_REQUIRED_TABLES = ("documents", "document_versions", "conversations", "messages")


def classify_db_error(exc: Exception) -> DatabaseError:
    """Map SQLAlchemy/driver exceptions to safe, redacted DatabaseError categories."""
    raw = str(exc).lower()
    if isinstance(exc, IntegrityError):
        return DatabaseError(
            "Database constraint violation.",
            code="CONSTRAINT_VIOLATION",
        )
    if "proactoreventloop" in raw:
        return DatabaseError(
            "PostgreSQL async driver requires SelectorEventLoop on Windows. "
            "Launch with 'greymatter serve' or pass '--loop asyncio:SelectorEventLoop' to uvicorn.",
            code="DATABASE_EVENT_LOOP_UNSUPPORTED",
        )
    if isinstance(exc, ProgrammingError) and (
        "does not exist" in raw or "undefinedtable" in raw or "no such table" in raw
    ):
        return DatabaseError(
            "Database schema is missing required tables. Run 'uv run alembic upgrade head'.",
            code="MIGRATION_REQUIRED",
        )
    if "password authentication failed" in raw or "authentication failed" in raw:
        return DatabaseError(
            "PostgreSQL authentication failed. Verify DATABASE_URL credentials.",
            code="DATABASE_AUTH_FAILED",
        )
    if "timeout" in raw or "timed out" in raw:
        return DatabaseError(
            "PostgreSQL request timed out.",
            code="QUERY_TIMEOUT",
        )
    if isinstance(exc, (OperationalError, SQLAlchemyError)):
        return DatabaseError(
            "PostgreSQL database is unavailable.",
            code="DATABASE_UNAVAILABLE",
        )
    return DatabaseError(
        "Unexpected database error.",
        code="DATABASE_UNAVAILABLE",
    )


class DatabaseManager:
    """Manages a small bounded AsyncEngine safe for Neon PgBouncer & serverless."""

    def __init__(self, settings: Settings, *, engine: AsyncEngine | None = None) -> None:
        self._settings = settings
        self._engine = engine
        self._owns_engine = engine is None
        self._sessionmaker: async_sessionmaker[AsyncSession] | None = (
            async_sessionmaker(engine, expire_on_commit=False) if engine is not None else None
        )

    @property
    def is_configured(self) -> bool:
        return self._engine is not None or is_configured_value(self._settings.database_url)

    def _ensure_engine(self) -> async_sessionmaker[AsyncSession]:
        if self._sessionmaker is not None:
            return self._sessionmaker

        if not is_configured_value(self._settings.database_url):
            raise DatabaseError(
                "DATABASE_URL is not configured or still set to a placeholder.",
                code="DATABASE_UNAVAILABLE",
            )

        assert self._settings.database_url is not None
        normalized = normalize_postgres_url(self._settings.database_url)

        engine_kwargs: dict[str, Any] = {
            "pool_pre_ping": True,
            "pool_recycle": 300,
        }
        if normalized.startswith("postgresql+psycopg"):
            engine_kwargs.update(
                {
                    "pool_size": 2,
                    "max_overflow": 3,
                    "pool_timeout": 10,
                    "connect_args": {
                        "connect_timeout": 10,
                        # Required for Neon PgBouncer transaction-mode pooling.
                        "prepare_threshold": None,
                    },
                }
            )

        self._engine = create_async_engine(normalized, **engine_kwargs)
        self._sessionmaker = async_sessionmaker(self._engine, expire_on_commit=False)
        return self._sessionmaker

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield an AsyncSession with automatic rollback on failure."""
        factory = self._ensure_engine()
        async with factory() as db_session:
            try:
                yield db_session
            except Exception:
                await db_session.rollback()
                raise

    async def check_health(self) -> dict[str, Any]:
        """Check PostgreSQL connectivity and schema readiness without leaking credentials."""
        if not self.is_configured:
            return {
                "provider": "PostgreSQL",
                "ready": False,
                "migrations_ready": False,
                "server_version": None,
                "detail": "DATABASE_URL is not configured.",
            }

        try:
            async with self.session() as db:
                if db.bind.dialect.name == "postgresql":
                    ver_res = await db.execute(text("SHOW server_version"))
                    server_version = str(ver_res.scalar_one())
                    tbl_res = await db.execute(
                        text(
                            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
                        )
                    )
                    existing_tables = {str(r[0]) for r in tbl_res.fetchall()}
                else:
                    await db.execute(text("SELECT 1"))
                    server_version = db.bind.dialect.name
                    tbl_res = await db.execute(
                        text("SELECT name FROM sqlite_master WHERE type='table'")
                    )
                    existing_tables = {str(r[0]) for r in tbl_res.fetchall()}

            missing = [t for t in _REQUIRED_TABLES if t not in existing_tables]
            if missing:
                return {
                    "provider": "PostgreSQL",
                    "ready": True,
                    "migrations_ready": False,
                    "server_version": server_version,
                    "detail": "Migrations required: run 'uv run alembic upgrade head'.",
                }
            return {
                "provider": "PostgreSQL",
                "ready": True,
                "migrations_ready": True,
                "server_version": server_version,
                "detail": None,
            }
        except DatabaseError as exc:
            return {
                "provider": "PostgreSQL",
                "ready": False,
                "migrations_ready": False,
                "server_version": None,
                "detail": exc.message,
            }
        except Exception as exc:
            classified = classify_db_error(exc)
            # Log only exception type and safe classification code (never raw URL/credentials).
            logger.warning(
                "Database health check failed (%s: %s)",
                type(exc).__name__,
                classified.code,
            )
            return {
                "provider": "PostgreSQL",
                "ready": False,
                "migrations_ready": False,
                "server_version": None,
                "detail": classified.message,
            }

    async def close(self) -> None:
        """Dispose the underlying engine cleanly on shutdown."""
        if self._engine is not None and self._owns_engine:
            await self._engine.dispose()
        self._engine = None
        self._sessionmaker = None
