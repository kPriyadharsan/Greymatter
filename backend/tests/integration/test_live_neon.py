"""Live integration test for Neon PostgreSQL (pooled runtime + direct migration checks).

Skips cleanly when DATABASE_URL is missing or still set to a placeholder.
Never truncates tables or deletes unrelated user rows.
"""

from __future__ import annotations

import uuid

import pytest

from greymatter.core.config import Settings, is_configured_value
from greymatter.db import DatabaseManager
from greymatter.db.repositories import (
    ConversationRepository,
    DocumentRepository,
    MessageRepository,
    UserRepository,
)


def _live_settings() -> Settings:
    return Settings()


@pytest.mark.skipif(
    not is_configured_value(_live_settings().database_url),
    reason="Live Neon test skipped: replace DATABASE_URL placeholder in root .env.",
)
async def test_live_neon_postgres_crud_lifecycle() -> None:
    settings = _live_settings()
    db = DatabaseManager(settings)
    doc_id = f"live-neon-doc-{uuid.uuid4().hex[:8]}"
    conv_id = None
    try:
        health = await db.check_health()
        assert health["ready"] is True
        assert health["migrations_ready"] is True

        async with db.session() as session:
            user = await UserRepository(session).find_or_create_google_user(
                google_sub=f"live-test-sub-{uuid.uuid4().hex[:8]}",
                email="live-test@example.com",
                email_verified=True,
                display_name="Live Test User",
            )
            doc_repo = DocumentRepository(session)
            _, ver = await doc_repo.begin_ingestion(
                doc_id=doc_id,
                user_id=user.id,
                filename="neon_live.txt",
                file_type="txt",
                content_hash=f"sha256:{uuid.uuid4().hex}",
                file_size_bytes=42,
                source="neon_live.txt",
                tags=["live-test"],
                page_count=None,
            )
            await doc_repo.mark_indexed(
                doc_id=doc_id,
                user_id=user.id,
                version_id=ver.id,
                filename="neon_live.txt",
                file_type="txt",
                content_hash=ver.content_hash,
                file_size_bytes=42,
                source="neon_live.txt",
                tags=["live-test"],
                page_count=None,
                chunk_count=1,
            )
            fetched = await doc_repo.get_summary(doc_id, user_id=user.id)
            assert fetched is not None and fetched.status == "indexed"

            conv_repo = ConversationRepository(session)
            conv = await conv_repo.create(user_id=user.id, title="Live Neon Smoke Test")
            conv_id = conv.id
            msg_repo = MessageRepository(session)
            await msg_repo.add_message(conversation_id=conv_id, role="user", content="Ping")
            await msg_repo.add_message(
                conversation_id=conv_id, role="assistant", content="Pong", status="complete"
            )
            history = await msg_repo.list_by_conversation(conv_id)
            assert len(history) == 2

            assert await conv_repo.delete(conv_id, user_id=user.id) is True
            conv_id = None
            assert await doc_repo.delete_record(doc_id, user_id=user.id) is True
    finally:
        await db.close()
