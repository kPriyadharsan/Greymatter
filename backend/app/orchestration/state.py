"""Shared state, step timing, logging, and timeout helpers for demo workflows."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from app.core.errors import StepTimeoutError
from app.schemas.workflow import ExecutionLogEntry, ExecutionStatus, WorkflowStepResult


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_run_id() -> str:
    return f"run_{uuid.uuid4().hex[:12]}"


class RunRecorder:
    """Collects structured steps, logs, and mutable workflow state for a single request."""

    def __init__(self, *, run_id: str | None = None, step_timeout: float = 5.0) -> None:
        self.run_id = run_id or new_run_id()
        self.started_at = utcnow()
        self.step_timeout = step_timeout
        self.steps: list[WorkflowStepResult] = []
        self.logs: list[ExecutionLogEntry] = []
        self.state: dict[str, Any] = {}

    def log(
        self,
        message: str,
        *,
        level: str = "info",
        step_id: str | None = None,
    ) -> None:
        safe_level = level if level in ("info", "warning", "error") else "info"
        self.logs.append(
            ExecutionLogEntry(
                timestamp=utcnow(),
                level=safe_level,  # type: ignore[arg-type]
                step_id=step_id,
                message=message,
            )
        )

    async def run_step(
        self,
        *,
        step_id: str,
        name: str,
        description: str,
        input_data: dict[str, Any],
        fn: Callable[[], Awaitable[dict[str, Any]]],
        status_on_success: ExecutionStatus = "completed",
    ) -> WorkflowStepResult:
        started = utcnow()
        t0 = time.perf_counter()
        self.log(f"Started step '{name}'.", step_id=step_id)
        try:
            output = await asyncio.wait_for(fn(), timeout=self.step_timeout)
        except TimeoutError as exc:
            completed = utcnow()
            duration_ms = max(0, int((time.perf_counter() - t0) * 1000))
            self.steps.append(
                WorkflowStepResult(
                    step_id=step_id,
                    name=name,
                    description=description,
                    status="failed",
                    input=input_data,
                    output={"error": "timeout"},
                    started_at=started,
                    completed_at=completed,
                    duration_ms=duration_ms,
                )
            )
            self.log(f"Step '{name}' timed out.", level="error", step_id=step_id)
            raise StepTimeoutError(name, self.step_timeout) from exc

        completed = utcnow()
        duration_ms = max(0, int((time.perf_counter() - t0) * 1000))
        step = WorkflowStepResult(
            step_id=step_id,
            name=name,
            description=description,
            status=status_on_success,
            input=input_data,
            output=output,
            started_at=started,
            completed_at=completed,
            duration_ms=duration_ms,
        )
        self.steps.append(step)
        self.log(f"Completed step '{name}' in {duration_ms}ms.", step_id=step_id)
        return step
