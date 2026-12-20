"""Combined workflow: route -> parallel workers -> aggregate -> validate with bounded retry."""

from __future__ import annotations

import asyncio

from app.orchestration.conditional import classify_route
from app.orchestration.state import RunRecorder, utcnow
from app.schemas.workflow import WorkflowRunRequest, WorkflowRunResponse


async def run_combined(
    req: WorkflowRunRequest,
    *,
    step_timeout: float,
    hard_max_attempts: int = 3,
) -> WorkflowRunResponse:
    rec = RunRecorder(step_timeout=step_timeout)
    prompt = (req.prompt or req.topic or "Design a safe multi-step AI workflow").strip()
    max_attempts = max(1, min(hard_max_attempts, req.max_attempts))
    route, route_reason = classify_route(prompt, req.category_hint)
    rec.state = {"prompt": prompt, "route": route, "max_attempts": max_attempts}

    # 1. Conditional routing
    async def route_fn() -> dict[str, object]:
        await asyncio.sleep(0.02)
        return {"route": route, "reason": route_reason}

    await rec.run_step(
        step_id="route",
        name="1. Conditional Router",
        description="Selects domain focus based on validated prompt input.",
        input_data={"prompt": prompt, "category_hint": req.category_hint},
        fn=route_fn,
    )

    # 2. Parallel worker fan-out
    async def run_research() -> dict[str, object]:
        await asyncio.sleep(0.04)
        return {"notes": f"Collected core facts for '{route}' topic: {prompt}."}

    async def run_risk_check() -> dict[str, object]:
        await asyncio.sleep(0.03)
        return {"risks": "Checked input bounds, timeout budget, and least-privilege constraints."}

    async def parallel_fanout() -> dict[str, object]:
        r_notes, r_risks = await asyncio.gather(run_research(), run_risk_check())
        return {"research": r_notes["notes"], "risk_review": r_risks["risks"]}

    p_step = await rec.run_step(
        step_id="parallel-workers",
        name="2. Parallel Workers",
        description="Runs research and risk-review workers concurrently with asyncio.gather().",
        input_data={"route": route, "workers": ["research", "risk_review"]},
        fn=parallel_fanout,
    )

    # 3. Aggregation
    async def aggregate_fn() -> dict[str, object]:
        await asyncio.sleep(0.02)
        combined_text = f"{p_step.output['research']} {p_step.output['risk_review']}"
        rec.state["aggregated_draft"] = combined_text
        return {"draft": combined_text}

    agg = await rec.run_step(
        step_id="aggregate",
        name="3. Aggregate Results",
        description="Combines parallel worker outputs into a single candidate report.",
        input_data=p_step.output,
        fn=aggregate_fn,
    )

    # 4. Bounded validation with retry
    validated = False
    for attempt in range(1, max_attempts + 1):
        should_fail = attempt <= req.fail_until_attempt

        async def validate_fn(att: int = attempt, fail: bool = should_fail) -> dict[str, object]:
            await asyncio.sleep(0.02)
            if fail:
                return {"attempt": att, "valid": False, "issue": "Demo validator requested retry."}
            return {"attempt": att, "valid": True, "checked_length": len(str(agg.output["draft"]))}

        v_step = await rec.run_step(
            step_id=f"validate-{attempt}",
            name=f"4. Validate Report (Attempt {attempt}/{max_attempts})",
            description="Validates the aggregated output with a hard retry limit.",
            input_data={"draft_length": len(str(agg.output["draft"])), "attempt": attempt},
            fn=validate_fn,
            status_on_success="retrying"
            if (should_fail and attempt < max_attempts)
            else ("failed" if should_fail else "completed"),
        )
        if v_step.output["valid"]:
            validated = True
            rec.state["validation_attempts"] = attempt
            break

    # 5. Final report
    async def report_fn() -> dict[str, object]:
        await asyncio.sleep(0.02)
        return {
            "title": f"Grey Matter Summary ({route.upper()})",
            "report": agg.output["draft"],
            "validated": validated,
            "route": route,
        }

    final_step = await rec.run_step(
        step_id="final-report",
        name="5. Final Report",
        description="Produces the structured educational report with full step trace.",
        input_data={"validated": validated},
        fn=report_fn,
    )

    return WorkflowRunResponse(
        run_id=rec.run_id,
        workflow_id="combined",
        status="completed" if validated else "failed",
        started_at=rec.started_at,
        completed_at=utcnow(),
        steps=rec.steps,
        execution_logs=rec.logs,
        workflow_state=rec.state,
        final_output=final_step.output,
        error_details=None if validated else "Validation exhausted bounded retry attempts.",
    )
