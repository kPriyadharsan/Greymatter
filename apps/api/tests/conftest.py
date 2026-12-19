"""Shared pytest fixtures: in-memory Qdrant, deterministic embeddings, and fake chat model."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from psychobos.api.app import create_app
from psychobos.core.config import Settings
from psychobos.rag import RAGService
from tests_helpers import TEST_EMBEDDING_DIM, DeterministicEmbeddings, FakeChatModel


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        vector_store_provider="qdrant",
        qdrant_mode="memory",
        qdrant_collection="test_docs",
        gemini_chat_model="fake-gemini-model",
        gemini_embedding_model="fake-embedding",
        gemini_embedding_dim=TEST_EMBEDDING_DIM,
        chunk_size=120,
        chunk_overlap=20,
        max_upload_mb=1,
    )


@pytest.fixture
def rag_service(test_settings: Settings) -> Iterator[RAGService]:
    service = RAGService(
        test_settings,
        embeddings=DeterministicEmbeddings(TEST_EMBEDDING_DIM),
        chat_model=FakeChatModel(),
    )
    try:
        yield service
    finally:
        service.close()


@pytest.fixture
def api_client(test_settings: Settings, rag_service: RAGService) -> Iterator[TestClient]:
    app = create_app(settings=test_settings, rag_service=rag_service)
    with TestClient(app) as client:
        yield client
