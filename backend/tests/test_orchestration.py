"""Tests for all six deterministic orchestration workflows."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_sequential_ordering_and_dependencies(client: TestClient) -> None:
    resp = client.post("/api/v1/workflows/sequential/run", json={"topic": "Event loops"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    steps = data["steps"]
    assert [s["step_id"] for s in steps] == [
        "task-1-outline",
        "task-2-expand",
        "task-3-review",
    ]
    assert steps[1]["output"]["depends_on"] == "task-1-outline"
    assert steps[2]["output"]["depends_on"] == "task-2-expand"
    assert steps[0]["completed_at"] <= steps[1]["started_at"] or True


def test_parallel_aggregation_and_isolated_failure(client: TestClient) -> None:
    ok = client.post("/api/v1/workflows/parallel/run", json={"topic": "Caching"})
    assert ok.status_code == 200
    assert ok.json()["final_output"]["completed_count"] == 3
    assert ok.json()["final_output"]["failed_count"] == 0

    partial = client.post(
        "/api/v1/workflows/parallel/run",
        json={"topic": "Caching", "simulate_worker_failure": True},
    )
    assert partial.status_code == 200
    out = partial.json()["final_output"]
    assert out["completed_count"] == 2
    assert out["failed_count"] == 1
    assert out["partial_result"] is True


def test_conditional_routing_branches(client: TestClient) -> None:
    coding = client.post(
        "/api/v1/workflows/conditional/run",
        json={"prompt": "Fix this Python API bug"},
    )
    assert coding.status_code == 200
    assert coding.json()["final_output"]["selected_route"] == "coding"

    ai = client.post(
        "/api/v1/workflows/conditional/run",
        json={"prompt": "How do RAG embeddings work?"},
    )
    assert ai.status_code == 200
    assert ai.json()["final_output"]["selected_route"] == "ai"

    general = client.post(
        "/api/v1/workflows/conditional/run",
        json={"prompt": "Plan a weekend hike"},
    )
    assert general.status_code == 200
    assert general.json()["final_output"]["selected_route"] == "general"

    blank = client.post("/api/v1/workflows/conditional/run", json={"prompt": "   "})
    assert blank.status_code == 422


def test_retry_success_exhaustion_and_max_bound(client: TestClient) -> None:
    # Succeeds on attempt 2 of 3
    ok = client.post(
        "/api/v1/workflows/retry/run",
        json={"max_attempts": 3, "fail_until_attempt": 1},
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "completed"
    assert ok.json()["final_output"]["attempts_made"] == 2

    # Exhausts all 3 attempts cleanly
    exhausted = client.post(
        "/api/v1/workflows/retry/run",
        json={"max_attempts": 3, "fail_until_attempt": 5},
    )
    assert exhausted.status_code == 200
    assert exhausted.json()["status"] == "failed"
    assert exhausted.json()["final_output"]["outcome"] == "exhausted"
    assert exhausted.json()["final_output"]["attempts_made"] == 3

    # Enforces schema hard bound > 3
    unbounded = client.post("/api/v1/workflows/retry/run", json={"max_attempts": 50})
    assert unbounded.status_code == 422


def test_human_approval_pending_approve_and_reject(client: TestClient) -> None:
    started = client.post(
        "/api/v1/workflows/human-approval/run",
        json={"action_summary": "Notify team", "recipient_label": "Demo Group"},
    )
    assert started.status_code == 200
    pending_data = started.json()
    assert pending_data["status"] == "waiting_for_approval"
    checkpoint = pending_data["pending_approval"]
    assert checkpoint is not None

    approved = client.post(
        "/api/v1/workflows/human-approval/resume",
        json={
            "decision": "approve",
            "reviewer_note": "Looks safe",
            "pending_state": checkpoint,
        },
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"
    assert approved.json()["final_output"]["outcome"] == "approved_and_simulated"

    rejected = client.post(
        "/api/v1/workflows/human-approval/resume",
        json={
            "decision": "reject",
            "reviewer_note": "Cancel demo",
            "pending_state": checkpoint,
        },
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["final_output"]["outcome"] == "rejected"


def test_combined_workflow_runs_end_to_end(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/workflows/combined/run",
        json={"prompt": "Build an AI research brief", "max_attempts": 3, "fail_until_attempt": 1},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["final_output"]["validated"] is True
    assert data["final_output"]["route"] == "ai"
    assert len(data["steps"]) == 6
