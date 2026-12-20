"""Tests for health, docs-info, root, and workflow catalog endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_endpoint_no_secrets(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["requires_api_keys"] is False
    assert body["requires_database"] is False
    assert body["mode"] == "deterministic-simulation"


def test_docs_info_and_openapi(client: TestClient) -> None:
    info = client.get("/api/v1/docs-info")
    assert info.status_code == 200
    assert info.json()["arbitrary_code_execution"] is False
    assert info.json()["stateless_serverless"] is True

    spec = client.get("/openapi.json")
    assert spec.status_code == 200
    assert "/api/v1/workflows/{workflow_id}/run" in spec.json()["paths"]


def test_workflow_catalog_and_404(client: TestClient) -> None:
    resp = client.get("/api/v1/workflows")
    assert resp.status_code == 200
    ids = [item["workflow_id"] for item in resp.json()]
    assert ids == ["sequential", "parallel", "conditional", "retry", "human-approval", "combined"]

    single = client.get("/api/v1/workflows/sequential")
    assert single.status_code == 200
    assert single.json()["name"] == "Sequential"

    missing = client.get("/api/v1/workflows/does-not-exist")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "WORKFLOW_NOT_FOUND"
