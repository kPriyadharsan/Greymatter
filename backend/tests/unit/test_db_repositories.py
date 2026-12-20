"""Offline unit tests for SQLAlchemy models, constraints, repositories, and URL normalization."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from greymatter.core.config import normalize_postgres_url
from greymatter.db import DatabaseManager, classify_db_error
from greymatter.db.models import DocumentRecord
from greymatter.db.repositories import (
    ConversationRepository,
    DocumentRepository,
    MessageRepository,
    UserRepository,
    derive_title_from_question,
)
from greymatter.rag.models import DocumentSummary


def test_normalize_postgres_url() -> None:
    raw = "postgresql://user:pass@ep-cool-pooler.us-east-2.aws.neon.tech/neondb"
    normalized = normalize_postgres_url(raw)
    assert normalized.startswith("postgresql+psycopg://")
    assert "sslmode=require" in normalized

    legacy = "postgres://user:pass@ep-cool.neon.tech/neondb?sslmode=verify-full"
    norm2 = normalize_postgres_url(legacy)
    assert norm2.startswith("postgresql+psycopg://")
    assert "sslmode=verify-full" in norm2


def test_classify_db_error_redacts_secrets() -> None:
    err = classify_db_error(Exception("password authentication failed for secret_user@host"))
    assert err.code == "DATABASE_AUTH_FAILED"
    assert "secret_user" not in err.message


async def test_document_repository_lifecycle_and_backfill(test_db: DatabaseManager) -> None:
    async with test_db.session() as session:
        user = await UserRepository(session).find_or_create_google_user(
            google_sub="sub-repo-1",
            email="repo@example.com",
            email_verified=True,
            display_name="Repo User",
        )
        repo = DocumentRepository(session)
        doc, v1 = await repo.begin_ingestion(
            doc_id="doc-1",
            user_id=user.id,
            filename="report.pdf",
            file_type="pdf",
            content_hash="sha256:abc",
            file_size_bytes=1234,
            source="report.pdf",
            tags=["finance"],
            page_count=3,
        )
        assert doc.status == "processing"
        assert v1.version_number == 1

        indexed = await repo.mark_indexed(
            doc_id="doc-1",
            user_id=user.id,
            version_id=v1.id,
            filename="report.pdf",
            file_type="pdf",
            content_hash="sha256:abc",
            file_size_bytes=1234,
            source="report.pdf",
            tags=["finance", "q4"],
            page_count=3,
            chunk_count=6,
        )
        assert indexed.status == "indexed"
        assert indexed.active_version_id == v1.id

        _, v2 = await repo.begin_ingestion(
            doc_id="doc-1",
            user_id=user.id,
            filename="report.pdf",
            file_type="pdf",
            content_hash="sha256:abc",
            file_size_bytes=1234,
            source="report.pdf",
            tags=["finance"],
            page_count=3,
        )
        assert v2.version_number == 2
        await repo.mark_failed(
            doc_id="doc-1",
            user_id=user.id,
            version_id=v2.id,
            error_message="Simulated error",
        )

        after_fail = await repo.get("doc-1", user_id=user.id)
        assert after_fail is not None
        assert after_fail.status == "indexed"
        assert after_fail.active_version_id == v1.id
        assert after_fail.last_error == "Simulated error"

        listed = await repo.list_documents(user_id=user.id, tag="q4")
        assert listed.total == 1

        # Backfill creates unowned legacy rows that remain invisible to user queries.
        assert await repo.upsert_from_backfill(
            DocumentSummary(
                doc_id="doc-backfill",
                filename="old.txt",
                file_type="txt",
                content_hash="sha256:def",
                source="old.txt",
                chunk_count=2,
                tags=["legacy"],
                ingested_at=datetime.now(UTC),
            )
        ) is True
        assert (await repo.list_documents(user_id=user.id)).total == 1
        assert len(await repo.list_legacy_unowned()) == 1


async def test_document_status_check_constraint(test_db: DatabaseManager) -> None:
    now = datetime.now(UTC)
    async with test_db.session() as session:
        session.add(
            DocumentRecord(
                doc_id="bad-status",
                filename="x.txt",
                file_type="txt",
                content_hash="sha256:111",
                file_size_bytes=1,
                source="x.txt",
                tags=[],
                chunk_count=0,
                status="bogus_status",
                created_at=now,
                updated_at=now,
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_conversation_and_message_repositories(test_db: DatabaseManager) -> None:
    assert derive_title_from_question("  How does   Zilliz work?  ") == "How does Zilliz work?"

    async with test_db.session() as session:
        user = await UserRepository(session).find_or_create_google_user(
            google_sub="sub-conv-1",
            email="conv@example.com",
            email_verified=True,
            display_name="Conv User",
        )
        conv_repo = ConversationRepository(session)
        msg_repo = MessageRepository(session)

        conv = await conv_repo.create(user_id=user.id)
        assert conv.title == "New conversation"

        m1 = await msg_repo.add_message(
            conversation_id=conv.id,
            role="user",
            content="What is Grey Matter?",
        )
        await conv_repo.touch(conv.id, user_id=user.id, title_candidate="What is Grey Matter?")
        m2 = await msg_repo.add_message(
            conversation_id=conv.id,
            role="assistant",
            content="A RAG workspace [1].",
            citations=[
                {
                    "index": 1,
                    "source_id": "d1:0",
                    "doc_id": "d1",
                    "filename": "intro.md",
                    "page": None,
                    "chunk_index": 0,
                    "score": 0.9,
                    "snippet": "RAG workspace intro",
                    "cited": True,
                }
            ],
            model="fake-gemini",
            citation_status="cited",
            latency_ms=120,
        )
        assert (m1.sequence, m2.sequence) == (1, 2)

        updated_conv = await conv_repo.get(conv.id, user_id=user.id)
        assert updated_conv is not None
        assert updated_conv.title == "What is Grey Matter?"

        history = await msg_repo.list_by_conversation(conv.id)
        assert len(history) == 2
        assert history[1].citations[0]["cited"] is True

        assert await conv_repo.delete(conv.id, user_id=user.id) is True
        assert await msg_repo.list_by_conversation(conv.id) == []
