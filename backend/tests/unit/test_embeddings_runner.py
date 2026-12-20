"""Unit & API tests for embedding batching, 429 retry, recovery, and OAuth log redaction."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings

from greymatter.api.logging_utils import (
    SensitiveQueryRedactionFilter,
    redact_sensitive_query_string,
)
from greymatter.core.config import Settings
from greymatter.rag import EmbeddingError, EmbeddingRateLimitError, RAGService
from greymatter.rag.embeddings_runner import (
    EmbeddingRateLimiter,
    classify_embedding_error,
    embed_documents_batched,
    parse_retry_after_seconds,
)


class _RecordingBatchEmbeddings(Embeddings):
    """Records exact batch sizes, enforces optional concurrency check, and simulates errors."""

    def __init__(
        self,
        *,
        dim: int = 16,
        fail_times: int = 0,
        exc_factory: Any = None,
        delay_seconds: float = 0.0,
    ) -> None:
        self.dim = dim
        self.fail_times = fail_times
        self.exc_factory = exc_factory
        self.delay_seconds = delay_seconds
        self.batch_sizes: list[int] = []
        self.calls = 0
        self.in_flight = 0
        self.max_in_flight = 0
        self._lock = threading.Lock()

    def embed_documents(self, texts: list[str], *, batch_size: int = 100) -> list[list[float]]:
        with self._lock:
            self.calls += 1
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
            attempt = self.calls
            self.batch_sizes.append(len(texts))
            assert len(texts) <= batch_size
        try:
            if self.delay_seconds > 0:
                time.sleep(self.delay_seconds)
            if attempt <= self.fail_times and self.exc_factory is not None:
                raise self.exc_factory()
            # Deterministic vector encoding original index so order is verified.
            return [[float(len(t))] + [0.0] * (self.dim - 1) for t in texts]
        finally:
            with self._lock:
                self.in_flight -= 1

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text))] + [0.0] * (self.dim - 1)


def _settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "_env_file": None,
        "gemini_embedding_dim": 16,
        "gemini_embedding_batch_size": 100,
        "gemini_embedding_max_concurrency": 1,
        "gemini_embedding_max_retries": 3,
        "gemini_embedding_requests_per_minute": 6000,
        "gemini_embedding_max_retry_seconds": 60,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_250_chunks_split_into_expected_batches_and_preserve_order() -> None:
    emb = _RecordingBatchEmbeddings(dim=16)
    texts = ["x" * (i + 1) for i in range(250)]
    sleeps: list[float] = []

    vectors, stats = embed_documents_batched(
        emb,
        texts,
        settings=_settings(gemini_embedding_batch_size=100),
        limiter=EmbeddingRateLimiter(max_concurrency=1, requests_per_minute=6000),
        sleep_fn=sleeps.append,
    )

    assert emb.batch_sizes == [100, 100, 50]
    assert stats.chunk_count == 250
    assert stats.batch_count == 3
    assert stats.retries == 0
    assert len(vectors) == 250
    assert [int(v[0]) for v in vectors] == list(range(1, 251))


def test_parse_retry_after_and_error_classification() -> None:
    err_429 = Exception("429 RESOURCE_EXHAUSTED {'retryDelay': '7.2s'} quota exceeded")
    assert parse_retry_after_seconds(err_429) == 8
    classified = classify_embedding_error(err_429)
    assert isinstance(classified, EmbeddingRateLimitError)
    assert classified.code == "GEMINI_RATE_LIMITED"
    assert classified.retryable is True
    assert classified.retry_after_seconds == 8

    err_auth = Exception("403 PERMISSION_DENIED API_KEY_INVALID secret_key_here")
    auth_cls = classify_embedding_error(err_auth)
    assert isinstance(auth_cls, EmbeddingError)
    assert auth_cls.retryable is False
    assert "secret_key_here" not in auth_cls.message


def test_retry_succeeds_after_transient_429() -> None:
    emb = _RecordingBatchEmbeddings(
        dim=16,
        fail_times=2,
        exc_factory=lambda: Exception("429 RESOURCE_EXHAUSTED 'retryDelay': '2s'"),
    )
    sleeps: list[float] = []
    vectors, stats = embed_documents_batched(
        emb,
        ["hello", "world"],
        settings=_settings(gemini_embedding_max_retries=3),
        limiter=EmbeddingRateLimiter(max_concurrency=1, requests_per_minute=6000),
        sleep_fn=sleeps.append,
    )
    assert len(vectors) == 2
    assert stats.total_attempts == 3
    assert stats.retries == 2
    backoff_sleeps = [s for s in sleeps if s >= 2.0]
    assert len(backoff_sleeps) == 2


def test_permanent_error_is_not_retried() -> None:
    emb = _RecordingBatchEmbeddings(
        dim=16,
        fail_times=5,
        exc_factory=lambda: Exception("401 API_KEY_INVALID"),
    )
    with pytest.raises(EmbeddingError) as exc_info:
        embed_documents_batched(
            emb,
            ["hello"],
            settings=_settings(gemini_embedding_max_retries=3),
            limiter=EmbeddingRateLimiter(max_concurrency=1, requests_per_minute=6000),
            sleep_fn=lambda _: None,
        )
    assert exc_info.value.code == "EMBEDDING_AUTH_ERROR"
    assert emb.calls == 1


def test_dimension_mismatch_rejected_before_upsert() -> None:
    class _WrongDimEmbeddings(Embeddings):
        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return [[0.1, 0.2] for _ in texts]

        def embed_query(self, text: str) -> list[float]:
            return [0.1, 0.2]

    with pytest.raises(EmbeddingError, match="dimension mismatch"):
        embed_documents_batched(
            _WrongDimEmbeddings(),
            ["a"],
            settings=_settings(gemini_embedding_dim=16),
            limiter=EmbeddingRateLimiter(max_concurrency=1, requests_per_minute=6000),
            sleep_fn=lambda _: None,
        )


def test_api_upload_returns_429_and_allows_idempotent_retry(
    api_client: TestClient,
    rag_service: RAGService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = b"Document that initially hits Gemini 429 quota exhaustion."
    original_add = rag_service._store.aadd_documents

    async def fail_429(*_args: object, **_kwargs: object) -> list[str]:
        raise EmbeddingRateLimitError(retry_after_seconds=5)

    monkeypatch.setattr(rag_service._store, "aadd_documents", fail_429)

    r1 = api_client.post(
        "/api/v1/documents",
        files={"file": ("quota.txt", payload, "text/plain")},
    )
    assert r1.status_code == 429
    assert r1.headers.get("retry-after") == "5"
    err = r1.json()["error"]
    assert err["code"] == "GEMINI_RATE_LIMITED"
    assert err["retryable"] is True
    assert err["retry_after_seconds"] == 5

    # Verify DB recorded `failed` (never stuck in `processing`)
    listed = api_client.get("/api/v1/documents").json()
    assert listed["total"] == 1
    assert listed["items"][0]["status"] == "failed"

    # Retry succeeds and reuses same doc_id (no duplicate document rows)
    monkeypatch.setattr(rag_service._store, "aadd_documents", original_add)
    r2 = api_client.post(
        "/api/v1/documents",
        files={"file": ("quota.txt", payload, "text/plain")},
    )
    assert r2.status_code == 201
    assert r2.json()["status"] == "indexed"

    listed_after = api_client.get("/api/v1/documents").json()
    assert listed_after["total"] == 1
    assert listed_after["items"][0]["status"] == "indexed"


def test_oauth_callback_access_log_redaction() -> None:
    sample = (
        '127.0.0.1:5000 - "GET /api/v1/auth/google/callback'
        '?state=SECRET_STATE&code=SECRET_CODE HTTP/1.1" 302'
    )
    redacted = redact_sensitive_query_string(sample)
    assert "SECRET_STATE" not in redacted
    assert "SECRET_CODE" not in redacted
    assert "/api/v1/auth/google/callback?<redacted>" in redacted

    filt = SensitiveQueryRedactionFilter()
    rec = logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg='%s - "%s %s HTTP/%s" %d',
        args=(
            "127.0.0.1:5000",
            "GET",
            "/api/v1/auth/google/callback?state=abc&code=xyz",
            "1.1",
            302,
        ),
        exc_info=None,
    )
    assert filt.filter(rec) is True
    formatted = rec.getMessage()
    assert "abc" not in formatted
    assert "xyz" not in formatted
    assert "/api/v1/auth/google/callback?<redacted>" in formatted
