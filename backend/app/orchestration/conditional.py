"""Conditional orchestration: inspects validated input and routes to one branch."""

from __future__ import annotations

import asyncio

from app.core.errors import InvalidWorkflowInputError
from app.orchestration.state import RunRecorder, utcnow
from app.schemas.workflow import WorkflowRunRequest, WorkflowRunResponse

_CODING_KEYWORDS = ("python", "typescript", "react", "code", "bug", "api", "function", "sql")
_AI_KEYWORDS = ("agent", "llm", "rag", "prompt", "embedding", "vector", "model", "ai")


def classify_route(text: str, hint: str = "auto") -> tuple[str, str]:
    if hint in ("coding", "ai", "general"):
        return hint, f"Explicitly selected via category_hint='{hint}'."
    lower = text.lower()
    if any(k in lower for k in _CODING_KEYWORDS):
        return "coding", "Matched coding keyword rule."
    if any(k in lower for k in _AI_KEYWORDS):
        return "ai", "Matched AI concept keyword rule."
    return "general", "No specialized keywords matched; routed to general branch."


async def run_conditional(req: WorkflowRunRequest, *, step_timeout: float) -> WorkflowRunResponse:
    prompt = (req.prompt or req.topic or "").strip()
    if not prompt:
        raise InvalidWorkflowInputError("Provide a question or prompt for conditional routing.")

    rec = RunRecorder(step_timeout=step_timeout)
    route, reason = classify_route(prompt, req.category_hint)
    rec.state = {"prompt": prompt, "selected_route": route, "reason": reason}

    async def route_step() -> dict[str, object]:
        await asyncio.sleep(0.02)
        return {"route": route, "reason": reason}

    await rec.run_step(
        step_id="router",
        name="Router",
        description="Evaluates input keywords/hints to pick exactly one downstream worker.",
        input_data={"prompt": prompt, "category_hint": req.category_hint},
        fn=route_step,
    )

    branch_map = {
        "coding": (
            "worker-coding",
            "Coding Worker",
            "Break the problem into small typed functions, add unit tests, and handle edge cases.",
        ),
        "ai": (
            "worker-ai",
            "AI Worker",
            "Ground responses in verified sources, keep workflows bounded, and validate outputs.",
        ),
        "general": (
            "worker-general",
            "General Worker",
            "Start with a plain-English answer, add one clear example, and summarize the takeaway.",
        ),
    }
    branch_id, branch_name, branch_advice = branch_map[route]

    async def execute_branch() -> dict[str, object]:
        await asyncio.sleep(0.03)
        return {
            "branch": route,
            "response": f"[{branch_name}] For '{prompt}': {branch_advice}",
            "skipped_branches": [k for k in branch_map if k != route],
        }

    b_step = await rec.run_step(
        step_id=branch_id,
        name=branch_name,
        description=f"Specialized handler invoked for the '{route}' route.",
        input_data={"prompt": prompt, "route": route},
        fn=execute_branch,
    )
    rec.state["response"] = b_step.output["response"]

    return WorkflowRunResponse(
        run_id=rec.run_id,
        workflow_id="conditional",
        status="completed",
        started_at=rec.started_at,
        completed_at=utcnow(),
        steps=rec.steps,
        execution_logs=rec.logs,
        workflow_state=rec.state,
        final_output={
            "selected_route": route,
            "reason": reason,
            "response": b_step.output["response"],
        },
    )
