"""API tests for persistent conversations, query/SSE persistence, and safe delete failures."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from greymatter.rag import RAGService, VectorStoreError


def test_conversation_crud_and_query_persistence(api_client: TestClient) -> None:
    # Seed a document
    up = api_client.post(
        "/api/v1/documents",
        files={"file": ("doc.txt", b"Grey Matter persists history in PostgreSQL.", "text/plain")},
    )
    assert up.status_code == 201

    # Create conversation
    created = api_client.post("/api/v1/conversations", json={})
    assert created.status_code == 201
    conv_id = created.json()["id"]

    # Normal query linked to conversation
    q = api_client.post(
        "/api/v1/query",
        json={"question": "Where is history saved?", "conversation_id": conv_id},
    )
    assert q.status_code == 200
    assert q.json()["conversation_id"] == conv_id
    assert q.json()["citation_status"] == "cited"

    # Streaming query linked to same conversation
    with api_client.stream(
        "POST",
        "/api/v1/query/stream",
        json={"question": "Confirm again?", "conversation_id": conv_id},
    ) as stream_resp:
        assert stream_resp.status_code == 200
        raw = "".join(stream_resp.iter_text())
    assert "event: done" in raw
    assert f'"conversation_id": "{conv_id}"' in raw

    # Fetch persisted history (4 ordered messages: u1, a1, u2, a2)
    detail = api_client.get(f"/api/v1/conversations/{conv_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["title"] == "Where is history saved?"
    msgs = body["messages"]
    assert [m["sequence"] for m in msgs] == [1, 2, 3, 4]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
    assert msgs[1]["citations"][0]["cited"] is True
    assert msgs[3]["status"] == "complete"

    # Rename conversation
    renamed = api_client.patch(
        f"/api/v1/conversations/{conv_id}",
        json={"title": "  Renamed   history chat  "},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Renamed history chat"

    # List & delete
    listed = api_client.get("/api/v1/conversations")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["title"] == "Renamed history chat"

    deleted = api_client.delete(f"/api/v1/conversations/{conv_id}")
    assert deleted.status_code == 200
    assert api_client.get(f"/api/v1/conversations/{conv_id}").status_code == 404


def test_unknown_conversation_returns_404(api_client: TestClient) -> None:
    missing = str(uuid.uuid4())
    resp = api_client.post(
        "/api/v1/query",
        json={"question": "Hello?", "conversation_id": missing},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


def test_delete_preserves_deleting_state_when_vector_delete_fails(
    api_client: TestClient,
    rag_service: RAGService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    up = api_client.post(
        "/api/v1/documents",
        files={"file": ("keep.txt", b"Do not drop metadata on vector error.", "text/plain")},
    )
    assert up.status_code == 201
    doc_id = up.json()["doc_id"]

    def fail_delete(_doc_id: str, **_kwargs: object) -> int:
        raise VectorStoreError("Simulated Zilliz outage")

    monkeypatch.setattr(rag_service._store, "delete_document", fail_delete)

    resp = api_client.delete(f"/api/v1/documents/{doc_id}")
    assert resp.status_code == 503

    still_there = api_client.get(f"/api/v1/documents/{doc_id}")
    assert still_there.status_code == 200
    assert still_there.json()["status"] == "deleting"
