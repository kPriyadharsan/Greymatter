"""Loop and retry orchestration with strictly bounded attempts."""

from __future__ import annotations

import asyncio

from app.orchestration.state import RunRecorder, utcnow
from app.schemas.workflow import WorkflowRunRequest, WorkflowRunResponse


async def run_retry(
    req: WorkflowRunRequest,
    *,
    step_timeout: float,
    hard_max_attempts: int = 3,
) -> WorkflowRunResponse:
    rec = RunRecorder(step_timeout=step_timeout)
    max_attempts = max(1, min(hard_max_attempts, req.max_attempts))
    fail_until = req.fail_until_attempt
    topic = (req.topic or req.prompt or "Fetching structured demo report").strip()

    rec.state = {
        "topic": topic,
        "max_attempts": max_attempts,
        "fail_until_attempt": fail_until,
        "attempts_made": 0,
    }
    rec.log(f"Starting bounded retry loop (max_attempts={max_attempts}, fail_until={fail_until}).")

    succeeded = False
    for attempt in range(1, max_attempts + 1):
        rec.state["attempts_made"] = attempt
        will_fail = attempt <= fail_until

        async def do_attempt(att: int = attempt, fail: bool = will_fail) -> dict[str, object]:
            await asyncio.sleep(0.03)
            if fail:
                return {
                    "attempt": att,
                    "ok": False,
                    "reason": "Transient simulated timeout — retrying within budget.",
                }
            return {
                "attempt": att,
                "ok": True,
                "result": f"Demo task '{topic}' succeeded on attempt {att} of {max_attempts}.",
            }

        step_status = (
            "retrying"
            if (will_fail and attempt < max_attempts)
            else ("failed" if will_fail else "completed")
        )
        await rec.run_step(
            step_id=f"attempt-{attempt}",
            name=f"Attempt {attempt} of {max_attempts}",
            description="Simulates a flaky worker call under a hard maximum retry budget.",
            input_data={"attempt": attempt, "max_attempts": max_attempts, "topic": topic},
            fn=do_attempt,
            status_on_success=step_status,  # type: ignore[arg-type]
        )

        if not will_fail:
            succeeded = True
            rec.log(f"Succeeded on attempt {attempt}; stopping loop.")
            break
        if attempt < max_attempts:
            rec.log(
                f"Attempt {attempt} failed; scheduling bounded retry {attempt + 1}/{max_attempts}.",
                level="warning",
            )
        else:
            rec.log(
                f"All {max_attempts} attempts exhausted; stopping loop safely.",
                level="error",
            )

    rec.state["succeeded"] = succeeded
    if succeeded:
        return WorkflowRunResponse(
            run_id=rec.run_id,
            workflow_id="retry",
            status="completed",
            started_at=rec.started_at,
            completed_at=utcnow(),
            steps=rec.steps,
            execution_logs=rec.logs,
            workflow_state=rec.state,
            final_output={
                "outcome": "succeeded",
                "attempts_made": rec.state["attempts_made"],
                "max_attempts": max_attempts,
                "explanation": "Loop exited as soon as the worker returned a valid result.",
            },
        )

    return WorkflowRunResponse(
        run_id=rec.run_id,
        workflow_id="retry",
        status="failed",
        started_at=rec.started_at,
        completed_at=utcnow(),
        steps=rec.steps,
        execution_logs=rec.logs,
        workflow_state=rec.state,
        final_output={
            "outcome": "exhausted",
            "attempts_made": rec.state["attempts_made"],
            "max_attempts": max_attempts,
            "explanation": (
                "Stopped cleanly once max_attempts was reached to prevent an infinite loop."
            ),
        },
        error_details=f"Simulated worker failed on all {max_attempts} bounded attempts.",
    )
