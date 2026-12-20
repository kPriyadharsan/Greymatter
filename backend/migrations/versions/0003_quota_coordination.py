"""Add shared Gemini quota coordination tables (quota_buckets, quota_usage_events).

Revision ID: 0003_quota_coordination
Revises: 0002_auth_and_ownership
Create Date: 2026-12-19
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_quota_coordination"
down_revision: str | None = "0002_auth_and_ownership"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "quota_buckets",
        sa.Column("quota_key", sa.String(length=255), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("quota_key"),
    )
    op.create_table(
        "quota_usage_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quota_key", sa.String(length=255), nullable=False),
        sa.Column("requests", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("estimated_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["quota_key"],
            ["quota_buckets.quota_key"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_quota_usage_key_created",
        "quota_usage_events",
        ["quota_key", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_quota_usage_key_created", table_name="quota_usage_events")
    op.drop_table("quota_usage_events")
    op.drop_table("quota_buckets")
