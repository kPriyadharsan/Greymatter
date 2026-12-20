"""Shared pytest fixtures: FakeMilvusClient, SQLite async DB, fake LLM, and auth clients."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import create_async_engine

from greymatter.api.app import create_app
from greymatter.auth import generate_csrf_token
from greymatter.core.config import Settings
from greymatter.db import Base, DatabaseManager
from greymatter.db.models import UserRecord
from greymatter.db.repositories import UserRepository
from greymatter.rag import RAGService
from tests_helpers import (
    TEST_EMBEDDING_DIM,
    DeterministicEmbeddings,
    FakeChatModel,
    FakeMilvusClient,
)

TEST_USER_SUB = "google-sub-primary-test"
TEST_USER_EMAIL = "primary@example.com"
TEST_CSRF_TOKEN = "test-csrf-token-value"


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        zilliz_cloud_uri="https://unit-test.serverless.zillizcloud.com",
        zilliz_cloud_token="unit-test-token",
        milvus_collection_name="test_docs",
        google_api_key="unit-test-google-key",
        gemini_chat_model="fake-gemini-model",
        gemini_embedding_model="fake-embedding",
        gemini_embedding_dim=TEST_EMBEDDING_DIM,
        chunk_size=120,
        chunk_overlap=20,
        max_upload_mb=1,
        google_oauth_client_id="test-client-id.apps.googleusercontent.com",
        google_oauth_client_secret="test-client-secret",
        google_oauth_redirect_uri="http://localhost:5173/api/v1/auth/google/callback",
        auth_frontend_url="http://localhost:5173",
        cors_origins=["http://localhost:5173"],
    )


@pytest.fixture
async def test_db(tmp_path: Path, test_settings: Settings) -> AsyncIterator[DatabaseManager]:
    db_file = tmp_path / "test_greymatter.sqlite3"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_fks(dbapi_conn: object, _record: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    manager = DatabaseManager(test_settings, engine=engine)
    try:
        yield manager
    finally:
        await manager.close()
        await engine.dispose()


@pytest.fixture
def rag_service(test_settings: Settings) -> Iterator[RAGService]:
    service = RAGService(
        test_settings,
        milvus_client=FakeMilvusClient(),
        embeddings=DeterministicEmbeddings(TEST_EMBEDDING_DIM),
        chat_model=FakeChatModel(),
    )
    try:
        yield service
    finally:
        service.close()


async def make_test_user_client(
    *,
    settings: Settings,
    db: DatabaseManager,
    app: object,
    google_sub: str,
    email: str,
    display_name: str,
) -> tuple[TestClient, UserRecord, str]:
    """Create a real DB user + opaque session + CSRF cookies for a TestClient."""
    async with db.session() as session:
        repo = UserRepository(session)
        user = await repo.find_or_create_google_user(
            google_sub=google_sub,
            email=email,
            email_verified=True,
            display_name=display_name,
        )
        raw_session, _ = await repo.create_session(user_id=user.id, ttl_days=7)

    csrf = generate_csrf_token()
    client = TestClient(app)  # type: ignore[arg-type]
    client.cookies.set(settings.session_cookie_name, raw_session)
    client.cookies.set(settings.csrf_cookie_name, csrf)
    client.headers.update(
        {
            "Origin": "http://localhost:5173",
            "X-CSRF-Token": csrf,
        }
    )
    return client, user, raw_session


@pytest.fixture
async def api_client(
    test_settings: Settings,
    rag_service: RAGService,
    test_db: DatabaseManager,
) -> AsyncIterator[TestClient]:
    app = create_app(
        settings=test_settings,
        rag_service=rag_service,
        db_manager=test_db,
    )
    client, _, _ = await make_test_user_client(
        settings=test_settings,
        db=test_db,
        app=app,
        google_sub=TEST_USER_SUB,
        email=TEST_USER_EMAIL,
        display_name="Primary Test User",
    )
    with client:
        yield client


@pytest.fixture
def anon_client(
    test_settings: Settings,
    rag_service: RAGService,
    test_db: DatabaseManager,
) -> Iterator[TestClient]:
    app = create_app(
        settings=test_settings,
        rag_service=rag_service,
        db_manager=test_db,
    )
    with TestClient(app) as client:
        yield client
