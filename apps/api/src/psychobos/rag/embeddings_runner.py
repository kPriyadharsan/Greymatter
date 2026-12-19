"""Batched, rate-limited, retry-aware runner for LangChain Gemini embeddings.

NOTE: The limiter is process-local. It protects a single running FastAPI worker
from bursts across concurrent uploads, but is NOT a distributed quota manager
across multiple serverless instances.
"""

from __future__ import annotations

import inspect
import logging
import math
import random
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from langchain_core.embeddings import Embeddings

from psychobos.core.config import Settings
from psychobos.rag.exceptions import EmbeddingError, EmbeddingRateLimitError

logger = logging.getLogger("psychobos.embeddings")

_RETRY_DELAY_JSON_RE = re.compile(r"['\"]retryDelay['\"]\s*:\s*['\"]([0-9]+(?:\.[0-9]+)?)s['\"]")
_RETRY_IN_TEXT_RE = re.compile(r"retry\s+(?:in|after)\s+([0-9]+(?:\.[0-9]+)?)\s*s", re.IGNORECASE)
_HEADER_RETRY_RE = re.compile(r"retry-after\s*[:=]\s*['\"]?([0-9]+(?:\.[0-9]+)?)", re.IGNORECASE)


@dataclass(slots=True)
class EmbeddingBatchStats:
    """Safe diagnostic counters (never includes document text or secrets)."""

    chunk_count: int
    batch_count: int
    total_attempts: int
    retries: int
    embedding_dim: int


class EmbeddingRateLimiter:
    """Thread-safe process-local concurrency limiter + minimum-interval pacer."""

    def __init__(self, *, max_concurrency: int = 1, requests_per_minute: int = 60) -> None:
        self._max_concurrency = max(1, max_concurrency)
        self._min_interval = 60.0 / max(1, requests_per_minute)
        self._semaphore = threading.BoundedSemaphore(self._max_concurrency)
        self._pace_lock = threading.Lock()
        self._last_request_ts = 0.0

    def configure(self, *, max_concurrency: int, requests_per_minute: int) -> None:
        with self._pace_lock:
            new_conc = max(1, max_concurrency)
            if new_conc != self._max_concurrency:
                self._max_concurrency = new_conc
                self._semaphore = threading.BoundedSemaphore(new_conc)
            self._min_interval = 60.0 / max(1, requests_per_minute)

    def acquire(self, sleep_fn: Callable[[float], None] = time.sleep) -> None:
        self._semaphore.acquire()
        with self._pace_lock:
            now = time.monotonic()
            wait = self._min_interval - (now - self._last_request_ts)
            if self._last_request_ts > 0 and wait > 0:
                sleep_fn(wait)
            self._last_request_ts = time.monotonic()

    def release(self) -> None:
        self._semaphore.release()


_SHARED_LIMITER = EmbeddingRateLimiter()


def get_shared_embedding_limiter(settings: Settings) -> EmbeddingRateLimiter:
    """Return the process-wide limiter configured from ``settings``."""
    _SHARED_LIMITER.configure(
        max_concurrency=settings.gemini_embedding_max_concurrency,
        requests_per_minute=settings.gemini_embedding_requests_per_minute,
    )
    return _SHARED_LIMITER


def _iter_exc_chain(exc: BaseException) -> list[BaseException]:
    chain: list[BaseException] = []
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(current)
        current = current.__cause__ or current.__context__
    return chain


def parse_retry_after_seconds(exc: BaseException) -> int | None:
    """Extract provider-supplied retry delay (seconds) from exception chain or headers."""
    for err in _iter_exc_chain(exc):
        response = getattr(err, "response", None)
        if response is not None:
            headers = getattr(response, "headers", None) or {}
            header_val = headers.get("retry-after") or headers.get("Retry-After")
            if header_val is not None:
                try:
                    return max(1, math.ceil(float(str(header_val).strip())))
                except ValueError:
                    pass

        text = str(err)
        for pattern in (_RETRY_DELAY_JSON_RE, _RETRY_IN_TEXT_RE, _HEADER_RETRY_RE):
            match = pattern.search(text)
            if match:
                try:
                    return max(1, math.ceil(float(match.group(1))))
                except ValueError:
                    pass
    return None


def classify_embedding_error(exc: BaseException) -> EmbeddingRateLimitError | EmbeddingError:
    """Classify provider exceptions into redacted, retry-aware domain errors."""
    if isinstance(exc, (EmbeddingRateLimitError, EmbeddingError)):
        return exc

    chain = _iter_exc_chain(exc)
    combined = " ".join(str(err) for err in chain)
    lower = combined.lower()

    # Check structured status codes on chained SDK exceptions first (e.g., ClientError.code).
    status_codes = {
        getattr(err, "code", None)
        for err in chain
        if isinstance(getattr(err, "code", None), int)
    }
    status_codes.update(
        getattr(err, "status_code", None)
        for err in chain
        if isinstance(getattr(err, "status_code", None), int)
    )

    is_rate_limit = (
        429 in status_codes
        or "resource_exhausted" in lower
        or "429" in lower
        or "quota exceeded" in lower
        or "rate limit" in lower
    )
    if is_rate_limit:
        retry_after = parse_retry_after_seconds(exc)
        return EmbeddingRateLimitError(
            "The embedding service is temporarily rate-limited. "
            "Your document was not fully indexed. Please try again later.",
            retry_after_seconds=retry_after,
            details={"provider_status": 429},
        )

    is_auth_error = (
        401 in status_codes
        or 403 in status_codes
        or "api_key_invalid" in lower
        or "invalid api key" in lower
        or "permission_denied" in lower
        or "unauthenticated" in lower
    )
    if is_auth_error:
        return EmbeddingError(
            "Embedding provider authentication failed. Check GOOGLE_API_KEY configuration.",
            code="EMBEDDING_AUTH_ERROR",
            retryable=False,
            status_code=503,
        )

    is_not_found = (
        404 in status_codes
        or "not_found" in lower
        or ("model" in lower and "not found" in lower)
    )
    if is_not_found:
        return EmbeddingError(
            "Configured embedding model is unavailable or not found.",
            code="EMBEDDING_MODEL_ERROR",
            retryable=False,
            status_code=503,
        )

    is_validation = 400 in status_codes or "invalid_argument" in lower
    if is_validation:
        return EmbeddingError(
            "Embedding request was rejected by the provider.",
            code="EMBEDDING_REQUEST_INVALID",
            retryable=False,
            status_code=422,
        )

    is_transient = (
        any(code >= 500 for code in status_codes)
        or "timeout" in lower
        or "timed out" in lower
        or "temporarily unavailable" in lower
        or "unavailable" in lower
        or "connection" in lower
        or "503" in lower
        or "502" in lower
        or "504" in lower
    )
    if is_transient:
        return EmbeddingError(
            "The embedding service is temporarily unavailable. Please try again shortly.",
            code="EMBEDDING_TRANSIENT_ERROR",
            retryable=True,
            status_code=503,
        )

    return EmbeddingError(
        "Failed to generate document embeddings.",
        code="EMBEDDING_ERROR",
        retryable=False,
        status_code=502,
    )


def _supports_batch_size_kwarg(embeddings: Embeddings) -> bool:
    try:
        sig = inspect.signature(embeddings.embed_documents)
    except (TypeError, ValueError):
        return False
    return "batch_size" in sig.parameters or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )


def _call_embed_batch(
    embeddings: Embeddings,
    batch: list[str],
    *,
    use_batch_size: bool,
) -> list[list[float]]:
    if use_batch_size:
        return embeddings.embed_documents(batch, batch_size=len(batch))  # type: ignore[call-arg]
    return embeddings.embed_documents(batch)


def _validate_vectors(
    vectors: list[list[float]],
    *,
    expected_count: int,
    expected_dim: int,
) -> None:
    if len(vectors) != expected_count:
        raise EmbeddingError(
            f"Embedding count mismatch: expected {expected_count}, received {len(vectors)}.",
            code="EMBEDDING_COUNT_MISMATCH",
            retryable=False,
            status_code=502,
        )
    for vec in vectors:
        if len(vec) != expected_dim:
            raise EmbeddingError(
                f"Embedding dimension mismatch: expected {expected_dim}, received {len(vec)}.",
                code="EMBEDDING_DIMENSION_MISMATCH",
                retryable=False,
                status_code=502,
            )


def embed_documents_batched(
    embeddings: Embeddings,
    texts: list[str],
    *,
    settings: Settings,
    limiter: EmbeddingRateLimiter | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[list[list[float]], EmbeddingBatchStats]:
    """Embed ``texts`` in bounded, paced batches with retry on transient 429/5xx errors."""
    if not texts:
        return [], EmbeddingBatchStats(
            chunk_count=0,
            batch_count=0,
            total_attempts=0,
            retries=0,
            embedding_dim=settings.gemini_embedding_dim,
        )

    batch_size = max(1, min(100, settings.gemini_embedding_batch_size))
    max_retries = settings.gemini_embedding_max_retries
    max_retry_seconds = float(settings.gemini_embedding_max_retry_seconds)
    active_limiter = limiter or get_shared_embedding_limiter(settings)
    use_batch_size = _supports_batch_size_kwarg(embeddings)

    batches = [texts[i : i + batch_size] for i in range(0, len(texts), batch_size)]
    all_vectors: list[list[float]] = []
    total_attempts = 0
    total_retries = 0

    for batch_idx, batch in enumerate(batches, start=1):
        attempt = 0
        batch_retry_started_at = time.monotonic()
        while True:
            attempt += 1
            total_attempts += 1
            active_limiter.acquire(sleep_fn=sleep_fn)
            try:
                batch_vectors = _call_embed_batch(
                    embeddings,
                    batch,
                    use_batch_size=use_batch_size,
                )
            except Exception as exc:
                classified = classify_embedding_error(exc)
                elapsed = time.monotonic() - batch_retry_started_at
                can_retry = (
                    classified.retryable
                    and attempt <= max_retries
                    and elapsed < max_retry_seconds
                )
                if not can_retry:
                    logger.warning(
                        "Embedding batch failed: batch=%d/%d batch_size=%d "
                        "attempt=%d code=%s retryable=%s",
                        batch_idx,
                        len(batches),
                        len(batch),
                        attempt,
                        classified.code,
                        classified.retryable,
                    )
                    raise classified from exc

                provider_delay = (
                    classified.retry_after_seconds
                    if isinstance(classified, EmbeddingRateLimitError)
                    else None
                )
                base_delay = float(provider_delay) if provider_delay else float(2 ** (attempt - 1))
                jitter = random.uniform(0.0, 0.5)
                delay = min(base_delay + jitter, max(0.5, max_retry_seconds - elapsed))

                # If provider insists we wait longer than our remaining budget, stop cleanly.
                if provider_delay and provider_delay > (max_retry_seconds - elapsed):
                    raise classified from exc

                total_retries += 1
                logger.info(
                    "Retrying embedding batch: batch=%d/%d attempt=%d/%d delay=%.1fs code=%s",
                    batch_idx,
                    len(batches),
                    attempt,
                    max_retries,
                    delay,
                    classified.code,
                )
                sleep_fn(delay)
                continue
            finally:
                active_limiter.release()

            _validate_vectors(
                batch_vectors,
                expected_count=len(batch),
                expected_dim=settings.gemini_embedding_dim,
            )
            all_vectors.extend(batch_vectors)
            break

    stats = EmbeddingBatchStats(
        chunk_count=len(texts),
        batch_count=len(batches),
        total_attempts=total_attempts,
        retries=total_retries,
        embedding_dim=settings.gemini_embedding_dim,
    )
    logger.info(
        "Embedding complete: chunks=%d batches=%d attempts=%d retries=%d dim=%d",
        stats.chunk_count,
        stats.batch_count,
        stats.total_attempts,
        stats.retries,
        stats.embedding_dim,
    )
    return all_vectors, stats
