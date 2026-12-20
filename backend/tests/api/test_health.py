"""API tests for /health."""

from __future__ import annotations

from fastapi.testclient import TestClient

from greymatter.api.app import create_app
from greymatter.core.config import Settings
from greymatter.db import DatabaseManager
from greymatter.rag import RAGService


def test_health_ok(api_client: TestClient) -> None:
    resp = api_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["gemini_configured"] is True
    assert body["vector_db"]["provider"] == "Zilliz Cloud"
    assert body["vector_db"]["collection"] == "test_docs"
    assert body["vector_db"]["ready"] is True
    assert body["vector_db"]["vector_dim"] == 16
    assert body["vector_db"]["points_count"] == 0
    assert body["database"]["provider"] == "PostgreSQL"
    assert body["database"]["ready"] is True
    assert body["database"]["migrations_ready"] is True
    assert body["models"]["chat"] == "fake-gemini-model"
    assert "unit-test-token" not in resp.text
    assert "unit-test-google-key" not in resp.text


def test_health_degraded_when_database_unconfigured(rag_service: RAGService) -> None:
    no_db_settings = Settings(_env_file=None, database_url=None)
    app = create_app(
        settings=no_db_settings,
        rag_service=rag_service,
        db_manager=DatabaseManager(no_db_settings),
    )
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 503
        body = resp.json()
        assert body["status"] == "degraded"
        assert body["database"]["ready"] is False
        assert body["database"]["migrations_ready"] is False


def test_cors_wildcard_disables_credentials(
    rag_service: RAGService,
    test_db: DatabaseManager,
) -> None:
    wildcard_settings = Settings(_env_file=None, cors_origins=["*"])
    app = create_app(
        settings=wildcard_settings,
        rag_service=rag_service,
        db_manager=test_db,
    )
    with TestClient(app) as client:
        resp = client.options(
            "/health",
            headers={
                "Origin": "https://example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert resp.headers.get("access-control-allow-credentials") != "true"
