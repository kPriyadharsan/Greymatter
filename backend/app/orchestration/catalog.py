"""Static educational catalog describing the six orchestration workflows."""

from __future__ import annotations

from app.schemas.workflow import WorkflowCatalogItem, WorkflowId

WORKFLOW_CATALOG: dict[WorkflowId, WorkflowCatalogItem] = {
    "sequential": WorkflowCatalogItem(
        workflow_id="sequential",
        name="Sequential",
        short_description="Run dependent tasks strictly one after another.",
        explanation=(
            "Each step waits for the previous step to finish and consumes its output. "
            "Use this when step ordering matters, such as Outline -> Draft -> Review."
        ),
        use_case="Document pipelines, structured writing, multi-stage data transformations.",
        pattern_summary="Task 1 -> Task 2 -> Task 3 -> Final result",
        default_inputs={"topic": "How AI agent orchestration works"},
        input_hints={"topic": "Short topic passed from Task 1 through Task 3."},
    ),
    "parallel": WorkflowCatalogItem(
        workflow_id="parallel",
        name="Parallel",
        short_description="Run independent workers concurrently and aggregate results.",
        explanation=(
            "Independent tasks start at the same time using asyncio.gather(). "
            "Total latency follows the slowest worker instead of the sum of all workers, "
            "and individual failures can be isolated."
        ),
        use_case="Multi-perspective reviews, independent API checks, fan-out research.",
        pattern_summary="[Worker A, Worker B, Worker C] -> Aggregator",
        default_inputs={
            "topic": "Evaluating serverless Python APIs",
            "simulate_worker_failure": False,
        },
        input_hints={
            "topic": "Topic analyzed by all three workers in parallel.",
            "simulate_worker_failure": "Fail one worker to see graceful partial aggregation.",
        },
    ),
    "conditional": WorkflowCatalogItem(
        workflow_id="conditional",
        name="Conditional",
        short_description="Inspect input and route to exactly one specialized branch.",
        explanation=(
            "A router evaluates validated input and chooses one branch (Coding, AI, or General). "
            "Unselected branches are skipped, keeping execution focused and predictable."
        ),
        use_case="Support ticket triage, tool routing, intent classification.",
        pattern_summary="Router -> (Coding | AI | General) Worker",
        default_inputs={
            "prompt": "How do I structure a Python API endpoint?",
            "category_hint": "auto",
        },
        input_hints={
            "prompt": "Try coding, AI, or general topics to watch the route change.",
            "category_hint": "Leave on 'auto' for keyword routing or override explicitly.",
        },
    ),
    "retry": WorkflowCatalogItem(
        workflow_id="retry",
        name="Loop & Retry",
        short_description="Retry flaky steps safely under a hard attempt limit.",
        explanation=(
            "Temporary errors can recover on retry, but unbounded loops hang serverless "
            "functions and waste money. Always enforce max_attempts and exit immediately on "
            "success or exhaustion."
        ),
        use_case="Transient network timeouts, flaky tool calls, schema validation repair.",
        pattern_summary="Attempt N -> Success? Exit : Retry (up to max_attempts)",
        default_inputs={
            "topic": "Generate validated summary",
            "max_attempts": 3,
            "fail_until_attempt": 1,
        },
        input_hints={
            "max_attempts": "Hard ceiling (1 to 3).",
            "fail_until_attempt": "Set to 3 or higher to observe clean retry exhaustion.",
        },
    ),
    "human-approval": WorkflowCatalogItem(
        workflow_id="human-approval",
        name="Human-in-the-Loop",
        short_description="Pause at a checkpoint until a human approves or rejects.",
        explanation=(
            "High-impact actions must never execute automatically without oversight. "
            "This serverless-safe demo returns pending state to the client instead of relying "
            "on backend process memory."
        ),
        use_case="Sending emails, issuing refunds, deleting records, deploying changes.",
        pattern_summary="Prepare action -> Await approval -> Approve or Reject -> Continue",
        default_inputs={
            "action_summary": "Publish weekly project update (simulation)",
            "recipient_label": "Engineering Team (demo)",
        },
        input_hints={
            "action_summary": "Description of the simulated proposed action.",
            "recipient_label": "Label shown on the approval card (no real delivery).",
        },
    ),
    "combined": WorkflowCatalogItem(
        workflow_id="combined",
        name="Combined Workflow",
        short_description="Chain routing, parallel workers, aggregation, and bounded validation.",
        explanation=(
            "Real workflows compose multiple simple patterns together: route the request, "
            "fan out to parallel workers, aggregate their notes, validate with bounded retries, "
            "and return a structured report."
        ),
        use_case="Research briefs, automated code review assistants, policy-checked pipelines.",
        pattern_summary="Route -> Parallel Fan-Out -> Aggregate -> Validate (Retry) -> Report",
        default_inputs={
            "prompt": "Design a safe multi-step AI workflow",
            "category_hint": "auto",
            "max_attempts": 3,
            "fail_until_attempt": 1,
        },
        input_hints={
            "prompt": "Input routed through all orchestration stages.",
            "max_attempts": "Validation retry cap (1 to 3).",
        },
    ),
}
