"""Offline tests for token estimation, TPM/RPM/RPD budgeting, Neon locking, and chat SSE guards."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from greymatter.core.config import Settings
from greymatter.db import DatabaseManager
from greymatter.db.models.quota import QuotaUsageEventRecord
from greymatter.rag import EmbeddingError
from greymatter.rag.embeddings_runner import split_token_aware_batches
from greymatter.rag.quota import (
    InMemoryQuotaCoordinator,
    QuotaCoordinator,
    QuotaLimits,
    chat_quota_limits,
    embedding_quota_limits,
    estimate_tokens,
)


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "_env_file": None,
        "google_api_key": "test-key",
        "gemini_chat_model": "test-chat",
        "gemini_embedding_model": "gemini-embedding-001",
        "gemini_embedding_dim": 16,
        "gemini_embedding_batch_size": 100,
        "gemini_embedding_tokens_per_minute": 500,
        "gemini_embedding_requests_per_minute": 2,
        "gemini_embedding_requests_per_day": 3,
        "gemini_chat_requests_per_minute": 1,
        "gemini_chat_tokens_per_minute": 200000,
        "gemini_chat_requests_per_day": 2,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_estimate_tokens_safety_margin() -> None:
    sample = "word " * 100  # 500 chars (~100-125 real tokens)
    est = estimate_tokens(sample)
    assert est > 150
    assert estimate_tokens("") == 4


def test_dynamic_token_aware_batching_and_oversized_chunk() -> None:
    chunks = ["a" * 300] * 5  # ~129 tokens each -> max 3 fit under 500 TPM
    batches = split_token_aware_batches(
        chunks,
        max_batch_size=100,
        max_tokens_per_batch=500,
    )
    assert [len(b[0]) for b in batches] == [3, 2]
    assert all(b[1] <= 500 for b in batches)

    with pytest.raises(EmbeddingError) as exc_info:
        split_token_aware_batches(["x" * 3000], max_batch_size=100, max_tokens_per_batch=500)
    assert exc_info.value.code == "EMBEDDING_CHUNK_TOO_LARGE"


def test_in_memory_rpm_tpm_rpd_and_model_separation() -> None:
    coord = InMemoryQuotaCoordinator()
    limits = QuotaLimits(quota_key="k:embed", label="embedding", rpm=2, tpm=500, rpd=3)
    chat_limits = QuotaLimits(quota_key="k:chat", label="chat", rpm=2, tpm=500, rpd=3)

    t0 = 1_000_000.0
    assert coord.reserve(limits, requests=1, estimated_tokens=300, now_ts=t0).allowed is True
    # TPM denied (300 + 300 > 500)
    tpm_denied = coord.reserve(limits, requests=1, estimated_tokens=300, now_ts=t0 + 1)
    assert tpm_denied.allowed is False
    assert tpm_denied.denied_code == "GEMINI_RATE_LIMITED"
    assert tpm_denied.retry_after_seconds is not None

    # Smaller request fits TPM and hits RPM=2
    assert coord.reserve(limits, requests=1, estimated_tokens=100, now_ts=t0 + 2).allowed is True
    rpm_denied = coord.reserve(limits, requests=1, estimated_tokens=10, now_ts=t0 + 3)
    assert rpm_denied.allowed is False
    assert rpm_denied.denied_code == "GEMINI_RATE_LIMITED"

    # Chat bucket is completely separate
    assert coord.reserve(chat_limits, requests=1, estimated_tokens=200, now_ts=t0 + 3).allowed

    # After 1 minute, 3rd request fits RPD=3, then 4th hits GEMINI_DAILY_QUOTA_LIMITED
    assert coord.reserve(limits, requests=1, estimated_tokens=100, now_ts=t0 + 65).allowed is True
    rpd_denied = coord.reserve(limits, requests=1, estimated_tokens=10, now_ts=t0 + 130)
    assert rpd_denied.allowed is False
    assert rpd_denied.denied_code == "GEMINI_DAILY_QUOTA_LIMITED"


async def test_db_quota_coordinator_pruning_and_concurrency(test_db: DatabaseManager) -> None:
    s = _settings(gemini_embedding_requests_per_minute=2, gemini_embedding_requests_per_day=5)
    coord = QuotaCoordinator(s, db_manager=test_db)
    limits = embedding_quota_limits(s)

    # Seed an expired >24h event and ensure it gets pruned cleanly.
    async with test_db.session() as session:
        from greymatter.db.models.quota import QuotaBucketRecord

        session.add(QuotaBucketRecord(quota_key=limits.quota_key, updated_at=datetime.now(UTC)))
        await session.flush()
        session.add(
            QuotaUsageEventRecord(
                quota_key=limits.quota_key,
                requests=5,
                estimated_tokens=1000,
                created_at=datetime.now(UTC) - timedelta(hours=25),
            )
        )
        await session.commit()

    results = await asyncio.gather(
        coord.reserve_async(limits, requests=1, estimated_tokens=100),
        coord.reserve_async(limits, requests=1, estimated_tokens=100),
        coord.reserve_async(limits, requests=1, estimated_tokens=100),
    )
    allowed_count = sum(1 for r in results if r.allowed)
    assert allowed_count == 2  # RPM=2 strictly enforced even under concurrent reservations


async def test_chat_query_429_and_sse_prestream_quota_error(
    api_client: TestClient,
    test_db: DatabaseManager,
    test_settings: Settings,
) -> None:
    # Exhaust the chat RPM budget directly inside the app's shared coordinator.
    quota: QuotaCoordinator = api_client.app.state.quota_coordinator  # type: ignore[attr-defined]
    limits = chat_quota_limits(test_settings)
    for _ in range(limits.rpm):
        res = await quota.reserve_async(limits, requests=1, estimated_tokens=10)
        assert res.allowed is True

    q_resp = api_client.post("/api/v1/query", json={"question": "Blocked by quota?"})
    assert q_resp.status_code == 429
    assert q_resp.json()["error"]["code"] == "GEMINI_RATE_LIMITED"
    assert q_resp.json()["error"]["retryable"] is True

    with api_client.stream(
        "POST",
        "/api/v1/query/stream",
        json={"question": "Blocked stream?"},
    ) as stream_resp:
        assert stream_resp.status_code == 200
        raw = "".join(stream_resp.iter_text())
    assert "event: error" in raw
    assert "GEMINI_RATE_LIMITED" in raw
    assert "event: token" not in raw
