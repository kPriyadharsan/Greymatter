"""Sequential orchestration: Task 1 -> Task 2 -> Task 3 -> Final result."""

from __future__ import annotations

import asyncio

from app.orchestration.state import RunRecorder, utcnow
from app.schemas.workflow import WorkflowRunRequest, WorkflowRunResponse


async def run_sequential(req: WorkflowRunRequest, *, step_timeout: float) -> WorkflowRunResponse:
    rec = RunRecorder(step_timeout=step_timeout)
    topic = (req.topic or req.prompt or "AI agent orchestration basics").strip()
    rec.state = {"topic": topic, "mode": "sequential"}
    rec.log(f"Sequential workflow initialized for topic: '{topic}'.")

    async def task_1() -> dict[str, object]:
        await asyncio.sleep(0.03)
        outline = [
            f"Define {topic} in simple terms",
            "Break down how tasks hand off state",
            "Highlight when sequential ordering is required",
        ]
        rec.state["outline"] = outline
        return {"outline": outline, "section_count": len(outline)}

    s1 = await rec.run_step(
        step_id="task-1-outline",
        name="Task 1 — Draft Outline",
        description="Creates an ordered outline from the input topic.",
        input_data={"topic": topic},
        fn=task_1,
    )

    async def task_2() -> dict[str, object]:
        await asyncio.sleep(0.03)
        sections = [f"{idx + 1}. {item}." for idx, item in enumerate(s1.output["outline"])]
        draft = " ".join(sections)
        rec.state["draft"] = draft
        return {"draft": draft, "word_count": len(draft.split()), "depends_on": s1.step_id}

    s2 = await rec.run_step(
        step_id="task-2-expand",
        name="Task 2 — Expand Draft",
        description="Consumes Task 1's outline to build a structured draft.",
        input_data={"outline": s1.output["outline"]},
        fn=task_2,
    )

    async def task_3() -> dict[str, object]:
        await asyncio.sleep(0.02)
        summary = f"Final brief on '{topic}': {s2.output['draft']}"
        rec.state["final_summary"] = summary
        return {
            "summary": summary,
            "quality_check": "passed",
            "depends_on": s2.step_id,
        }

    s3 = await rec.run_step(
        step_id="task-3-review",
        name="Task 3 — Polish & Verify",
        description="Refines Task 2's draft into the final deliverable.",
        input_data={"draft": s2.output["draft"]},
        fn=task_3,
    )

    return WorkflowRunResponse(
        run_id=rec.run_id,
        workflow_id="sequential",
        status="completed",
        started_at=rec.started_at,
        completed_at=utcnow(),
        steps=rec.steps,
        execution_logs=rec.logs,
        workflow_state=rec.state,
        final_output={"summary": s3.output["summary"], "stages_completed": 3},
    )
