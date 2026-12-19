"""Shared pytest fixtures: FakeMilvusClient, fake embeddings/LLM, and async SQLite test DB."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import create_async_engine

from psychobos.api.app import create_app
from psychobos.core.config import Settings
from psychobos.db import Base, DatabaseManager
from psychobos.rag import RAGService
from tests_helpers import (
    TEST_EMBEDDING_DIM,
    DeterministicEmbeddings,
    FakeChatModel,
    FakeMilvusClient,
)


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
    )


@pytest.fixture
async def test_db(tmp_path: Path, test_settings: Settings) -> AsyncIterator[DatabaseManager]:
    db_file = tmp_path / "test_psychobos.sqlite3"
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


@pytest.fixture
def api_client(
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
