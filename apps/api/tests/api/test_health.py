"""API tests for /health."""

from __future__ import annotations

from fastapi.testclient import TestClient

from psychobos.api.app import create_app
from psychobos.core.config import Settings
from psychobos.rag import RAGService


def test_health_ok(api_client: TestClient) -> None:
    resp = api_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["qdrant"]["mode"] == "memory"
    assert body["qdrant"]["ready"] is True
    assert body["qdrant"]["points_count"] == 0
    assert body["models"]["chat"] == "fake-gemini-model"


def test_cors_wildcard_disables_credentials(rag_service: RAGService) -> None:
    wildcard_settings = Settings(qdrant_mode="memory", cors_origins=["*"])
    app = create_app(settings=wildcard_settings, rag_service=rag_service)
    with TestClient(app) as client:
        resp = client.options(
            "/health",
            headers={
                "Origin": "https://example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert resp.headers.get("access-control-allow-credentials") != "true"
