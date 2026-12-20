"""Add private library metadata columns to documents and versioning metrics to document_versions.

Revision ID: 0004_library_versioning
Revises: 0003_quota_coordination
Create Date: 2026-12-19
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_library_versioning"
down_revision: str | None = "0003_quota_coordination"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

    # 1. Extend documents with private library metadata.
    op.add_column(
        "documents",
        sa.Column("title", sa.String(length=512), nullable=False, server_default=""),
    )
    op.add_column(
        "documents",
        sa.Column("author", sa.String(length=256), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("subtitle", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("category", sa.String(length=32), nullable=False, server_default="Other"),
    )
    op.add_column(
        "documents",
        sa.Column("publication_year", sa.Integer(), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("description", sa.Text(), nullable=True),
    )

    # Backfill title from existing filename for any pre-existing records.
    op.execute(sa.text("UPDATE documents SET title = filename WHERE title = '' OR title IS NULL"))

    op.create_check_constraint(
        "ck_documents_category",
        "documents",
        "category IN ('Book', 'Research Paper', 'Notes', 'Documentation', 'Other')",
    )
    op.create_index("ix_documents_category", "documents", ["category"])

    # 2. Extend document_versions with snapshot metadata & storage byte estimates.
    op.add_column(
        "document_versions",
        sa.Column("filename", sa.String(length=512), nullable=False, server_default=""),
    )
    op.add_column(
        "document_versions",
        sa.Column("page_count", sa.Integer(), nullable=True),
    )
    op.add_column(
        "document_versions",
        sa.Column("embedding_model", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "document_versions",
        sa.Column("chunking_config", json_type, nullable=False, server_default="{}"),
    )
    op.add_column(
        "document_versions",
        sa.Column("text_bytes", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "document_versions",
        sa.Column("embedding_bytes", sa.BigInteger(), nullable=False, server_default="0"),
    )

    # Backfill version filenames & page counts from parent documents.
    op.execute(
        sa.text(
            "UPDATE document_versions dv "
            "SET filename = d.filename "
            "FROM documents d "
            "WHERE dv.doc_id = d.doc_id AND (dv.filename = '' OR dv.filename IS NULL)"
        )
    )
    op.execute(
        sa.text(
            "UPDATE document_versions dv "
            "SET page_count = d.page_count "
            "FROM documents d "
            "WHERE dv.doc_id = d.doc_id AND dv.page_count IS NULL AND d.page_count IS NOT NULL"
        )
    )

    # Allow 'superseded' status for replaced active versions.
    op.drop_constraint("ck_document_versions_status", "document_versions", type_="check")
    op.create_check_constraint(
        "ck_document_versions_status",
        "document_versions",
        "status IN ('pending', 'processing', 'indexed', 'superseded', 'failed')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_document_versions_status", "document_versions", type_="check")
    op.execute(
        sa.text("UPDATE document_versions SET status = 'indexed' WHERE status = 'superseded'")
    )
    op.create_check_constraint(
        "ck_document_versions_status",
        "document_versions",
        "status IN ('pending', 'processing', 'indexed', 'failed')",
    )

    op.drop_column("document_versions", "embedding_bytes")
    op.drop_column("document_versions", "text_bytes")
    op.drop_column("document_versions", "chunking_config")
    op.drop_column("document_versions", "embedding_model")
    op.drop_column("document_versions", "page_count")
    op.drop_column("document_versions", "filename")

    op.drop_index("ix_documents_category", table_name="documents")
    op.drop_constraint("ck_documents_category", "documents", type_="check")
    op.drop_column("documents", "description")
    op.drop_column("documents", "publication_year")
    op.drop_column("documents", "category")
    op.drop_column("documents", "subtitle")
    op.drop_column("documents", "author")
    op.drop_column("documents", "title")
