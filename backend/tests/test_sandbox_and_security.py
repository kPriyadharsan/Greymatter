"""Tests for sandbox policy allow/deny rules, validation errors, and CORS boundaries."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings


def test_sandbox_policy_allow_and_block_rules(client: TestClient) -> None:
    allowed_read = client.post(
        "/api/v1/sandbox/check",
        json={"operation": "read_file", "target": "/workspace/samples/guide.md"},
    )
    assert allowed_read.status_code == 200
    assert allowed_read.json()["allowed"] is True

    allowed_write = client.post(
        "/api/v1/sandbox/check",
        json={"operation": "write_file", "target": "/workspace/tmp/notes.txt"},
    )
    assert allowed_write.status_code == 200
    assert allowed_write.json()["allowed"] is True

    blocked_env = client.post(
        "/api/v1/sandbox/check",
        json={"operation": "read_file", "target": "/workspace/samples/.env"},
    )
    assert blocked_env.status_code == 200
    assert blocked_env.json()["allowed"] is False
    assert blocked_env.json()["policy_rule"] == "DENY_SECRETS_ACCESS"

    blocked_traversal = client.post(
        "/api/v1/sandbox/check",
        json={"operation": "read_file", "target": "/workspace/samples/../../etc/passwd"},
    )
    assert blocked_traversal.status_code == 200
    assert blocked_traversal.json()["allowed"] is False
    assert blocked_traversal.json()["policy_rule"] == "DENY_PATH_TRAVERSAL"

    blocked_system = client.post(
        "/api/v1/sandbox/check",
        json={"operation": "read_file", "target": "/etc/passwd"},
    )
    assert blocked_system.status_code == 200
    assert blocked_system.json()["allowed"] is False

    blocked_network = client.post(
        "/api/v1/sandbox/check",
        json={"operation": "network_request", "target": "https://evil.example.com/steal"},
    )
    assert blocked_network.status_code == 200
    assert blocked_network.json()["allowed"] is False

    allowed_network = client.post(
        "/api/v1/sandbox/check",
        json={"operation": "network_request", "target": "https://docs.example.edu/api"},
    )
    assert allowed_network.status_code == 200
    assert allowed_network.json()["allowed"] is True

    blocked_cmd = client.post(
        "/api/v1/sandbox/check",
        json={"operation": "run_command", "target": "rm -rf /"},
    )
    assert blocked_cmd.status_code == 200
    assert blocked_cmd.json()["allowed"] is False
    assert blocked_cmd.json()["policy_rule"] == "DENY_ARBITRARY_EXECUTION"


def test_malformed_approval_state_and_unknown_workflow(client: TestClient) -> None:
    bad_resume = client.post(
        "/api/v1/workflows/human-approval/resume",
        json={"decision": "approve", "pending_state": {"incomplete": True}},
    )
    assert bad_resume.status_code == 422
    assert bad_resume.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_extra = client.post(
        "/api/v1/workflows/sequential/run",
        json={"unexpected_field": "nope"},
    )
    assert bad_extra.status_code == 422

    unknown = client.post("/api/v1/workflows/exec-shell/run", json={})
    assert unknown.status_code == 404


def test_production_cors_strips_wildcard() -> None:
    s = Settings(app_env="production", cors_origins="*, https://app.example.com/")
    assert s.parsed_cors_origins == ["https://app.example.com"]
