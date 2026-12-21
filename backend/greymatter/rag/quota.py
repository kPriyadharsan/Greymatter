"""Conservative token estimation and shared Gemini quota coordination (RPM / TPM / RPD)."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from greymatter.core.config import Settings
from greymatter.rag.exceptions import EmbeddingRateLimitError

logger = logging.getLogger("greymatter.quota")

_ONE_MINUTE = 60.0
_ONE_DAY = 86_400.0


def estimate_tokens(text: str) -> int:
    """Conservatively estimate token count for Gemini inputs without an extra API call.

    Uses ``ceil((len(text) / 3.0) * 1.25) + 4`` so typical English/code text (3.5-4.5 chars/token)
    has a ~35-50% safety margin above actual tokenizer output.
    """
    if not text:
        return 4
    return math.ceil((len(text) / 3.0) * 1.25) + 4


def estimate_batch_tokens(texts: list[str]) -> int:
    return sum(estimate_tokens(t) for t in texts)


def make_project_quota_key(settings: Settings, *, kind: str, model: str) -> str:
    """Derive a non-secret global quota key scoped to Google API key fingerprint + model."""
    raw_key = settings.google_api_key or "unconfigured"
    fingerprint = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:12]
    return f"gemini:{fingerprint}:{kind}:{model.strip().lower()}"


@dataclass(frozen=True, slots=True)
class QuotaLimits:
    quota_key: str
    label: str
    rpm: int
    tpm: int
    rpd: int


@dataclass(frozen=True, slots=True)
class QuotaReservation:
    allowed: bool
    denied_code: str | None = None
    retry_after_seconds: int | None = None
    used_rpm: int = 0
    used_tpm: int = 0
    used_rpd: int = 0


def embedding_quota_limits(settings: Settings) -> QuotaLimits:
    return QuotaLimits(
        quota_key=make_project_quota_key(
            settings,
            kind="embedding",
            model=settings.gemini_embedding_model,
        ),
        label="embedding",
        rpm=settings.gemini_embedding_requests_per_minute,
        tpm=settings.gemini_embedding_tokens_per_minute,
        rpd=settings.gemini_embedding_requests_per_day,
    )


def chat_quota_limits(settings: Settings) -> QuotaLimits:
    return QuotaLimits(
        quota_key=make_project_quota_key(
            settings,
            kind="chat",
            model=settings.gemini_chat_model or "unset",
        ),
        label="chat",
        rpm=settings.gemini_chat_requests_per_minute,
        tpm=settings.gemini_chat_tokens_per_minute,
        rpd=settings.gemini_chat_requests_per_day,
    )


def quota_error_from_reservation(
    res: QuotaReservation,
    limits: QuotaLimits,
) -> EmbeddingRateLimitError:
    if res.denied_code == "GEMINI_DAILY_QUOTA_LIMITED":
        return EmbeddingRateLimitError(
            f"The daily {limits.label} request budget ({limits.rpd}/day) has been reached. "
            "Please wait until quota capacity resets before retrying.",
            code="GEMINI_DAILY_QUOTA_LIMITED",
            retry_after_seconds=res.retry_after_seconds,
            details={
                "kind": limits.label,
                "window": "24h",
                "used_rpd": res.used_rpd,
                "limit_rpd": limits.rpd,
            },
        )
    return EmbeddingRateLimitError(
        f"The {limits.label} service is temporarily paced within its quota budget. "
        "Please retry after the indicated delay.",
        code="GEMINI_RATE_LIMITED",
        retry_after_seconds=res.retry_after_seconds,
        details={
            "kind": limits.label,
            "window": "1m",
            "used_rpm": res.used_rpm,
            "used_tpm": res.used_tpm,
        },
    )


class InMemoryQuotaCoordinator:
    """Thread-safe rolling 1m/24h quota coordinator (process-local fallback & tests)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, deque[tuple[float, int, int]]] = {}

    def reserve(
        self,
        limits: QuotaLimits,
        *,
        requests: int = 1,
        estimated_tokens: int = 0,
        now_ts: float | None = None,
    ) -> QuotaReservation:
        now = now_ts if now_ts is not None else time.time()
        day_cutoff = now - _ONE_DAY
        min_cutoff = now - _ONE_MINUTE

        with self._lock:
            bucket = self._events.setdefault(limits.quota_key, deque())
            while bucket and bucket[0][0] <= day_cutoff:
                bucket.popleft()

            used_rpd = sum(r for _, r, _ in bucket)
            used_rpm = sum(r for ts, r, _ in bucket if ts > min_cutoff)
            used_tpm = sum(t for ts, _, t in bucket if ts > min_cutoff)

            if used_rpd + requests > limits.rpd:
                oldest_day_ts = bucket[0][0] if bucket else now
                retry_after = max(1, math.ceil((oldest_day_ts + _ONE_DAY) - now))
                return QuotaReservation(
                    allowed=False,
                    denied_code="GEMINI_DAILY_QUOTA_LIMITED",
                    retry_after_seconds=retry_after,
                    used_rpm=used_rpm,
                    used_tpm=used_tpm,
                    used_rpd=used_rpd,
                )

            minute_entries = [(ts, r, t) for ts, r, t in bucket if ts > min_cutoff]
            if used_rpm + requests > limits.rpm or used_tpm + estimated_tokens > limits.tpm:
                oldest_min_ts = minute_entries[0][0] if minute_entries else now
                retry_after = max(1, math.ceil((oldest_min_ts + _ONE_MINUTE) - now))
                return QuotaReservation(
                    allowed=False,
                    denied_code="GEMINI_RATE_LIMITED",
                    retry_after_seconds=retry_after,
                    used_rpm=used_rpm,
                    used_tpm=used_tpm,
                    used_rpd=used_rpd,
                )

            bucket.append((now, requests, estimated_tokens))
            return QuotaReservation(
                allowed=True,
                used_rpm=used_rpm + requests,
                used_tpm=used_tpm + estimated_tokens,
                used_rpd=used_rpd + requests,
            )


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class QuotaCoordinator:
    """Shared Neon PostgreSQL quota coordinator with optional local dev fallback.

    Uses ``SELECT ... FOR UPDATE`` on ``quota_buckets`` to serialize concurrent
    reservations across FastAPI workers and serverless instances.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        db_manager: object | None = None,
        fallback: InMemoryQuotaCoordinator | None = None,
    ) -> None:
        self._settings = settings
        self._db_manager = db_manager
        self._fallback = fallback or InMemoryQuotaCoordinator()

    async def reserve_async(
        self,
        limits: QuotaLimits,
        *,
        requests: int = 1,
        estimated_tokens: int = 0,
        allow_local_fallback: bool | None = None,
    ) -> QuotaReservation:
        use_fallback = (
            self._settings.gemini_quota_local_fallback
            if allow_local_fallback is None
            else allow_local_fallback
        )
        if self._db_manager is not None and getattr(self._db_manager, "is_configured", False):
            try:
                return await self._reserve_in_db(
                    limits,
                    requests=requests,
                    estimated_tokens=estimated_tokens,
                )
            except Exception as exc:
                if not use_fallback:
                    logger.warning(
                        "Shared Neon quota coordinator unavailable (%s); failing closed.",
                        type(exc).__name__,
                    )
                    return QuotaReservation(
                        allowed=False,
                        denied_code="GEMINI_RATE_LIMITED",
                        retry_after_seconds=5,
                    )
                logger.warning(
                    "Shared Neon quota coordinator unavailable (%s); using PROCESS-LOCAL fallback.",
                    type(exc).__name__,
                )

        if not use_fallback and self._db_manager is not None:
            logger.warning(
                "Shared Neon quota coordinator not configured; failing closed for HTTP upload."
            )
            return QuotaReservation(
                allowed=False,
                denied_code="GEMINI_RATE_LIMITED",
                retry_after_seconds=5,
            )

        return self._fallback.reserve(
            limits,
            requests=requests,
            estimated_tokens=estimated_tokens,
        )

    def reserve_sync(
        self,
        limits: QuotaLimits,
        *,
        requests: int = 1,
        estimated_tokens: int = 0,
    ) -> QuotaReservation:
        """Synchronous reservation helper for sync RAGService / CLI execution."""
        if self._db_manager is not None and getattr(self._db_manager, "is_configured", False):
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                return asyncio.run(
                    self.reserve_async(
                        limits,
                        requests=requests,
                        estimated_tokens=estimated_tokens,
                    )
                )
            # If already inside an event loop, use the thread-safe fallback to avoid nesting.
            if loop.is_running() and self._settings.gemini_quota_local_fallback:
                return self._fallback.reserve(
                    limits,
                    requests=requests,
                    estimated_tokens=estimated_tokens,
                )
        return self._fallback.reserve(
            limits,
            requests=requests,
            estimated_tokens=estimated_tokens,
        )

    async def _reserve_in_db(
        self,
        limits: QuotaLimits,
        *,
        requests: int,
        estimated_tokens: int,
    ) -> QuotaReservation:
        from sqlalchemy import delete, select
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        from greymatter.db.models.quota import QuotaBucketRecord, QuotaUsageEventRecord

        now = _utcnow()
        day_cutoff = now - timedelta(seconds=_ONE_DAY)
        min_cutoff = now - timedelta(seconds=_ONE_MINUTE)

        async with self._db_manager.session() as session:  # type: ignore[attr-defined]
            dialect = session.bind.dialect.name
            if dialect == "postgresql":
                stmt = (
                    pg_insert(QuotaBucketRecord)
                    .values(quota_key=limits.quota_key, updated_at=now)
                    .on_conflict_do_nothing(index_elements=["quota_key"])
                )
                await session.execute(stmt)
                await session.execute(
                    select(QuotaBucketRecord)
                    .where(QuotaBucketRecord.quota_key == limits.quota_key)
                    .with_for_update()
                )
            else:
                bucket = await session.get(QuotaBucketRecord, limits.quota_key)
                if bucket is None:
                    session.add(QuotaBucketRecord(quota_key=limits.quota_key, updated_at=now))
                    await session.flush()

            # Prune expired rolling entries (>24h old).
            await session.execute(
                delete(QuotaUsageEventRecord).where(
                    QuotaUsageEventRecord.quota_key == limits.quota_key,
                    QuotaUsageEventRecord.created_at <= day_cutoff,
                )
            )

            events = (
                await session.execute(
                    select(QuotaUsageEventRecord)
                    .where(QuotaUsageEventRecord.quota_key == limits.quota_key)
                    .order_by(QuotaUsageEventRecord.created_at.asc())
                )
            ).scalars().all()

            used_rpd = sum(e.requests for e in events)
            minute_events = [e for e in events if _as_utc(e.created_at) > min_cutoff]
            used_rpm = sum(e.requests for e in minute_events)
            used_tpm = sum(e.estimated_tokens for e in minute_events)

            if used_rpd + requests > limits.rpd:
                oldest = _as_utc(events[0].created_at) if events else now
                retry_after = max(1, math.ceil((oldest + timedelta(days=1) - now).total_seconds()))
                await session.commit()
                return QuotaReservation(
                    allowed=False,
                    denied_code="GEMINI_DAILY_QUOTA_LIMITED",
                    retry_after_seconds=retry_after,
                    used_rpm=used_rpm,
                    used_tpm=used_tpm,
                    used_rpd=used_rpd,
                )

            if used_rpm + requests > limits.rpm or used_tpm + estimated_tokens > limits.tpm:
                oldest = _as_utc(minute_events[0].created_at) if minute_events else now
                retry_after = max(
                    1,
                    math.ceil((oldest + timedelta(minutes=1) - now).total_seconds()),
                )
                await session.commit()
                return QuotaReservation(
                    allowed=False,
                    denied_code="GEMINI_RATE_LIMITED",
                    retry_after_seconds=retry_after,
                    used_rpm=used_rpm,
                    used_tpm=used_tpm,
                    used_rpd=used_rpd,
                )

            session.add(
                QuotaUsageEventRecord(
                    quota_key=limits.quota_key,
                    requests=requests,
                    estimated_tokens=estimated_tokens,
                    created_at=now,
                )
            )
            await session.commit()
            return QuotaReservation(
                allowed=True,
                used_rpm=used_rpm + requests,
                used_tpm=used_tpm + estimated_tokens,
                used_rpd=used_rpd + requests,
            )


_SHARED_LOCAL_QUOTA = InMemoryQuotaCoordinator()


def get_shared_local_quota() -> InMemoryQuotaCoordinator:
    return _SHARED_LOCAL_QUOTA
