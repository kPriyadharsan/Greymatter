"""API regression tests for the public root welcome endpoint (GET /)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from greymatter import __version__
from greymatter.api.app import create_app
from greymatter.core.config import Settings
from greymatter.db import DatabaseManager
from greymatter.rag import RAGService

EXPECTED_ROUTES: dict[str, list[str]] = {
    "/": ["GET"],
    "/health": ["GET"],
    "/api/v1/auth/google/callback": ["GET"],
    "/api/v1/auth/google/start": ["GET"],
    "/api/v1/auth/logout": ["POST"],
    "/api/v1/auth/me": ["GET"],
    "/api/v1/conversations": ["GET", "POST"],
    "/api/v1/conversations/{conversation_id}": ["DELETE", "GET", "PATCH"],
    "/api/v1/documents": ["GET", "POST"],
    "/api/v1/documents/{doc_id}": ["DELETE", "GET", "PATCH"],
    "/api/v1/documents/{doc_id}/versions": ["GET", "POST"],
    "/api/v1/query": ["POST"],
    "/api/v1/query/stream": ["POST"],
    "/api/v1/storage/summary": ["GET"],
}


def test_root_welcome_unauthenticated(anon_client: TestClient) -> None:
    resp = anon_client.get("/")
    assert resp.status_code == 200
    assert resp.json() == {
        "name": "Grey Matter API",
        "message": "Welcome to Grey Matter — Your knowledge, intelligently connected.",
        "description": "AI-powered document intelligence and retrieval-augmented generation.",
        "status": "operational",
        "version": __version__,
        "links": {
            "health": "/health",
            "api_base": "/api/v1",
            "documentation": "/docs",
        },
    }
    raw = resp.text
    for forbidden in (
        "unit-test-token",
        "unit-test-google-key",
        "test-client-secret",
        "fake-gemini-model",
        "fake-embedding",
        "test_docs",
        "zilliz",
        "neon",
        "postgres",
    ):
        assert forbidden not in raw.lower()


def test_root_welcome_skips_external_dependencies(
    rag_service: RAGService,
    monkeypatch,
) -> None:
    def fail_if_called():
        raise AssertionError("GET / must not invoke RAG/vector DB health checks")

    monkeypatch.setattr(rag_service, "health", fail_if_called)

    no_db_settings = Settings(_env_file=None, database_url=None)
    app = create_app(
        settings=no_db_settings,
        rag_service=rag_service,
        db_manager=DatabaseManager(no_db_settings),
    )
    with TestClient(app) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        assert resp.json()["status"] == "operational"


def test_root_omits_documentation_when_docs_disabled(
    test_settings: Settings,
    rag_service: RAGService,
    test_db: DatabaseManager,
) -> None:
    app = create_app(
        settings=test_settings,
        rag_service=rag_service,
        db_manager=test_db,
    )
    app.docs_url = None
    with TestClient(app) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        links = resp.json()["links"]
        assert links == {
            "health": "/health",
            "api_base": "/api/v1",
        }
        assert "documentation" not in links


def test_root_and_health_coexist(api_client: TestClient) -> None:
    root_resp = api_client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["name"] == "Grey Matter API"
    assert root_resp.json()["status"] == "operational"

    health_resp = api_client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"


def test_openapi_routes_remain_intact(anon_client: TestClient) -> None:
    schema = anon_client.get("/openapi.json")
    assert schema.status_code == 200
    paths = schema.json()["paths"]
    actual_routes = {
        path: sorted(method.upper() for method in ops)
        for path, ops in paths.items()
    }
    assert actual_routes == EXPECTED_ROUTES
