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
    assert "no-cache" in stream_resp.headers["cache-control"]
    assert "no-transform" in stream_resp.headers["cache-control"]
    assert stream_resp.headers.get("x-accel-buffering") == "no"


async def test_iterate_sync_stream_is_incremental_and_non_blocking() -> None:
    """Blocking sync generator work runs on a worker thread and yields incrementally."""
    import asyncio
    import time

    from greymatter.api.routes.query import _iterate_sync_stream

    def slow_gen():
        yield ("sources", [])
        time.sleep(0.12)
        yield ("token", {"text": "part-1"})
        time.sleep(0.12)
        yield ("token", {"text": "part-2"})
        yield ("done", {"citation_status": "no_sources"})

    async def fast_ticker() -> int:
        ticks = 0
        for _ in range(4):
            await asyncio.sleep(0.03)
            ticks += 1
        return ticks

    observed: list[str] = []

    async def consume() -> None:
        async for name, _data in _iterate_sync_stream(slow_gen):
            observed.append(name)

    _, ticks = await asyncio.gather(consume(), fast_ticker())
    assert observed == ["sources", "token", "token", "done"]
    assert ticks == 4


def test_stream_redacts_unexpected_exception_secrets(
    api_client: TestClient,
    rag_service,
    monkeypatch,
) -> None:
    """Unexpected exception raised from stream_query must not leak secrets in SSE."""
    sentinel = "SECRET_STREAM_KEY_555"

    def boom_stream(*_args: object, **_kwargs: object):
        yield ("sources", [])
        raise RuntimeError(f"boom with {sentinel}")

    monkeypatch.setattr(rag_service, "stream_query", boom_stream)

    with api_client.stream(
        "POST",
        "/api/v1/query/stream",
        json={"question": "test secret redaction"},
    ) as resp:
        assert resp.status_code == 200
        raw = "".join(resp.iter_text())

    assert "event: error" in raw
    assert "GENERATION_ERROR" in raw
    assert sentinel not in raw
