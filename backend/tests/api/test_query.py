"""API tests for /api/v1/query and /api/v1/query/stream endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_query_and_stream(api_client: TestClient) -> None:
    upload = api_client.post(
        "/api/v1/documents",
        files={"file": ("rag.txt", b"Zilliz Cloud stores vectors with metadata.", "text/plain")},
        data={"tags": '["vector-db"]'},
    )
    assert upload.status_code == 201

    resp = api_client.post(
        "/api/v1/query",
        json={
            "question": "What does Zilliz Cloud store?",
            "top_k": 3,
            "filters": {"tags": ["vector-db"]},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == "Grounded answer citing source [1]."
    assert body["citation_status"] == "cited"
    assert body["cited_indices"] == [1]
    assert body["invalid_citation_indices"] == []
    assert len(body["sources"]) == 1
    assert body["sources"][0]["filename"] == "rag.txt"
    assert body["sources"][0]["cited"] is True
    assert body["sources"][0]["source_id"]
    assert body["usage"]["input_tokens"] == 42

    with api_client.stream(
        "POST",
        "/api/v1/query/stream",
        json={"question": "What does Zilliz Cloud store?"},
    ) as stream_resp:
        assert stream_resp.status_code == 200
        assert stream_resp.headers["content-type"].startswith("text/event-stream")
        raw = "".join(stream_resp.iter_text())

    assert "event: sources" in raw
    assert "event: token" in raw
    assert "event: done" in raw
    assert '"citation_status": "cited"' in raw
    assert '"cited_indices": [1]' in raw
