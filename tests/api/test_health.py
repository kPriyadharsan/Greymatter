"""API tests for /health."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_ok(api_client: TestClient) -> None:
    resp = api_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["qdrant"]["mode"] == "memory"
    assert body["qdrant"]["ready"] is True
    assert body["qdrant"]["points_count"] == 0
    assert body["models"]["chat"] == "fake-gemini-model"
