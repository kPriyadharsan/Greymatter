"""Alembic migration environment reading DATABASE_URL_DIRECT (never DATABASE_URL)."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from greymatter.core.config import get_settings, is_configured_value, normalize_postgres_url
from greymatter.db.base import Base
from greymatter.db.models import (  # noqa: F401
    ConversationRecord,
    DocumentRecord,
    DocumentVersionRecord,
    MessageRecord,
)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_direct_url() -> str:
    # Allow explicit override via `-x db_url=...` for isolated test runs.
    x_args = context.get_x_argument(as_dictionary=True)
    if x_args.get("db_url"):
        return normalize_postgres_url(str(x_args["db_url"]))

    settings = get_settings()
    if not is_configured_value(settings.database_url_direct):
        raise RuntimeError(
            "DATABASE_URL_DIRECT is missing or still set to a placeholder. "
            "Configure your Neon direct connection string in .env before running migrations."
        )
    assert settings.database_url_direct is not None
    return normalize_postgres_url(settings.database_url_direct)


def run_migrations_offline() -> None:
    """Run migrations in offline mode without connecting to the database."""
    url = _resolve_direct_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations online using a NullPool engine against DATABASE_URL_DIRECT."""
    url = _resolve_direct_url()
    connect_args = {"connect_timeout": 15} if url.startswith("postgresql+psycopg") else {}
    connectable = create_engine(url, poolclass=pool.NullPool, connect_args=connect_args)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
