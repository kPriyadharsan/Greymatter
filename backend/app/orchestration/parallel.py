"""Parallel orchestration: independent demo workers run concurrently via asyncio.gather."""

from __future__ import annotations

import asyncio
import time

from app.orchestration.state import RunRecorder, utcnow
from app.schemas.workflow import WorkflowRunRequest, WorkflowRunResponse, WorkflowStepResult


async def _run_worker(
    *,
    step_id: str,
    name: str,
    description: str,
    delay: float,
    payload: dict[str, object],
    should_fail: bool = False,
) -> WorkflowStepResult:
    started = utcnow()
    t0 = time.perf_counter()
    await asyncio.sleep(delay)
    completed = utcnow()
    duration_ms = max(0, int((time.perf_counter() - t0) * 1000))
    if should_fail:
        return WorkflowStepResult(
            step_id=step_id,
            name=name,
            description=description,
            status="failed",
            input=payload,
            output={"error": "Simulated worker outage (isolated from sibling workers)."},
            started_at=started,
            completed_at=completed,
            duration_ms=duration_ms,
        )
    return WorkflowStepResult(
        step_id=step_id,
        name=name,
        description=description,
        status="completed",
        input=payload,
        output={
            "finding": f"{name} analyzed '{payload['topic']}' independently.",
            "confidence": "demo-high",
        },
        started_at=started,
        completed_at=completed,
        duration_ms=duration_ms,
    )


async def run_parallel(req: WorkflowRunRequest, *, step_timeout: float) -> WorkflowRunResponse:
    rec = RunRecorder(step_timeout=step_timeout)
    topic = (req.topic or req.prompt or "Evaluating serverless Python APIs").strip()
    rec.state = {
        "topic": topic,
        "mode": "parallel",
        "simulate_worker_failure": req.simulate_worker_failure,
    }
    rec.log(f"Dispatching 3 independent demo workers concurrently for '{topic}'.")

    worker_results = await asyncio.wait_for(
        asyncio.gather(
            _run_worker(
                step_id="worker-technical",
                name="Technical Worker",
                description="Reviews architecture and runtime trade-offs.",
                delay=0.06,
                payload={"topic": topic, "angle": "architecture"},
            ),
            _run_worker(
                step_id="worker-cost",
                name="Cost & Scale Worker",
                description="Checks serverless scaling and operational cost notes.",
                delay=0.05,
                payload={"topic": topic, "angle": "cost"},
                should_fail=req.simulate_worker_failure,
            ),
            _run_worker(
                step_id="worker-security",
                name="Security Worker",
                description="Evaluates permissions, CORS, and input boundaries.",
                delay=0.07,
                payload={"topic": topic, "angle": "security"},
            ),
        ),
        timeout=step_timeout,
    )

    for step in worker_results:
        rec.steps.append(step)
        rec.log(
            f"{step.name} finished with status '{step.status}' in {step.duration_ms}ms.",
            level="warning" if step.status == "failed" else "info",
            step_id=step.step_id,
        )

    async def aggregate() -> dict[str, object]:
        succeeded = [s for s in worker_results if s.status == "completed"]
        failed = [s for s in worker_results if s.status == "failed"]
        combined_notes = [str(s.output["finding"]) for s in succeeded]
        rec.state["succeeded_workers"] = [s.step_id for s in succeeded]
        rec.state["failed_workers"] = [s.step_id for s in failed]
        return {
            "aggregated_notes": combined_notes,
            "completed_count": len(succeeded),
            "failed_count": len(failed),
            "partial_result": bool(failed),
        }

    agg_step = await rec.run_step(
        step_id="aggregator",
        name="Aggregator",
        description="Merges outputs from all independent workers (tolerating partial failure).",
        input_data={"worker_ids": [s.step_id for s in worker_results]},
        fn=aggregate,
    )

    overall_status = "completed"
    return WorkflowRunResponse(
        run_id=rec.run_id,
        workflow_id="parallel",
        status=overall_status,
        started_at=rec.started_at,
        completed_at=utcnow(),
        steps=rec.steps,
        execution_logs=rec.logs,
        workflow_state=rec.state,
        final_output=agg_step.output,
    )
