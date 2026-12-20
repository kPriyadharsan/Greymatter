# Orchestration Guide

All six labs live under `backend/app/orchestration/` and return the same `WorkflowRunResponse` schema.

## 1. Sequential (`sequential.py`)
Runs `Task 1 (Outline) -> Task 2 (Expand) -> Task 3 (Review)` one after another. Each step awaits and consumes the previous step's output. Use when ordering dependencies are strict.

## 2. Parallel (`parallel.py`)
Dispatches `Technical`, `Cost & Scale`, and `Security` workers concurrently via `asyncio.gather()`. Enabling `simulate_worker_failure` demonstrates how one failed worker is isolated while the `Aggregator` still produces a partial result.

## 3. Conditional (`conditional.py`)
Evaluates validated input keywords (or explicit `category_hint`) and routes to exactly one branch: `coding`, `ai`, or `general`. Unused branches are skipped.

## 4. Loop & Retry (`retry.py`)
Retries a flaky demo worker under a strict `max_attempts` ceiling (hard-capped at `3` server-side). Exits immediately when the worker succeeds, or stops cleanly with `status: "failed"` and `outcome: "exhausted"`.

## 5. Human-in-the-Loop (`human_approval.py`)
Splits execution into two stateless requests:
1. `POST /api/v1/workflows/human-approval/run` → prepares a simulated action and returns `status: "waiting_for_approval"` with `pending_approval`.
2. `POST /api/v1/workflows/human-approval/resume` → accepts `approve` or `reject` plus the checkpoint state and finishes safely with zero external side effects.

## 6. Combined Workflow (`combined.py`)
Chains conditional routing → concurrent parallel workers → result aggregation → bounded validation loop → final structured report.
