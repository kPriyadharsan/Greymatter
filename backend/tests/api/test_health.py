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


async def test_health_runs_rag_health_off_event_loop(
    rag_service: RAGService,
    test_db: DatabaseManager,
    monkeypatch,
) -> None:
    """Slow synchronous rag.health() must not stall unrelated asyncio tasks."""
    import asyncio
    import time

    from greymatter.api.routes.health import health_check

    real_health = rag_service.health
    started = asyncio.Event()
    loop = asyncio.get_running_loop()

    def slow_health():
        loop.call_soon_threadsafe(started.set)
        time.sleep(0.15)
        return real_health()

    monkeypatch.setattr(rag_service, "health", slow_health)

    from fastapi import Response

    async def fast_task() -> bool:
        await started.wait()
        await asyncio.sleep(0.02)
        return True

    t0 = time.perf_counter()
    health_task = asyncio.create_task(
        health_check(Response(), rag=rag_service, db=test_db, user=None)
    )
    fast_done = await fast_task()
    elapsed_fast = time.perf_counter() - t0
    assert fast_done is True
    assert elapsed_fast < 0.14  # finished while slow_health was still sleeping
    result = await health_task
    assert result.status == "ok"
