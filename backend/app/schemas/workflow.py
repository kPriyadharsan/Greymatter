"""Stable Pydantic schemas for workflow discovery, execution, and stateless approval."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

WorkflowId = Literal[
    "sequential",
    "parallel",
    "conditional",
    "retry",
    "human-approval",
    "combined",
]

ExecutionStatus = Literal[
    "idle",
    "running",
    "completed",
    "failed",
    "waiting_for_approval",
    "retrying",
    "rejected",
]


class WorkflowCatalogItem(BaseModel):
    workflow_id: WorkflowId
    name: str
    short_description: str
    explanation: str
    use_case: str
    pattern_summary: str
    default_inputs: dict[str, Any]
    input_hints: dict[str, str]
    is_stateless_simulation: bool = True


class WorkflowStepResult(BaseModel):
    step_id: str
    name: str
    description: str
    status: ExecutionStatus
    input: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime
    completed_at: datetime
    duration_ms: int = Field(ge=0)


class ExecutionLogEntry(BaseModel):
    timestamp: datetime
    level: Literal["info", "warning", "error"]
    step_id: str | None = None
    message: str


class WorkflowRunRequest(BaseModel):
    """Strictly bounded inputs accepted by all deterministic demo workflows."""

    model_config = {"extra": "forbid"}

    prompt: str | None = Field(default=None, max_length=2000)
    topic: str | None = Field(default=None, max_length=200)
    category_hint: Literal["auto", "coding", "ai", "general"] = "auto"
    max_attempts: int = Field(default=3, ge=1, le=3)
    fail_until_attempt: int = Field(default=2, ge=0, le=5)
    action_summary: str | None = Field(default=None, max_length=400)
    recipient_label: str | None = Field(default=None, max_length=120)
    simulate_worker_failure: bool = False


class WorkflowRunResponse(BaseModel):
    run_id: str
    workflow_id: WorkflowId
    status: ExecutionStatus
    started_at: datetime
    completed_at: datetime
    steps: list[WorkflowStepResult] = Field(default_factory=list)
    execution_logs: list[ExecutionLogEntry] = Field(default_factory=list)
    workflow_state: dict[str, Any] = Field(default_factory=dict)
    final_output: dict[str, Any] | None = None
    error_details: str | None = None
    pending_approval: PendingApprovalPayload | None = None
    notice: str = (
        "Deterministic educational simulation — uses predefined demo workers "
        "and requires no LLM API keys or database."
    )


class PendingApprovalPayload(BaseModel):
    """Explicit, stateless approval checkpoint sent back to the frontend."""

    checkpoint_id: str
    run_id: str
    workflow_id: Literal["human-approval"] = "human-approval"
    action_type: Literal["simulated_notification"] = "simulated_notification"
    action_summary: str
    recipient_label: str
    prepared_message: str
    prepared_at: datetime
    prior_steps: list[WorkflowStepResult] = Field(default_factory=list)
    prior_logs: list[ExecutionLogEntry] = Field(default_factory=list)
    started_at: datetime
    simulation_note: str = (
        "Stateless educational checkpoint. No real emails, payments, deletions, "
        "or external side effects ever occur."
    )


class HumanApprovalResumeRequest(BaseModel):
    """Client sends back the pending checkpoint state and an explicit approve/reject decision."""

    model_config = {"extra": "forbid"}

    decision: Literal["approve", "reject"]
    reviewer_note: str = Field(default="", max_length=300)
    pending_state: PendingApprovalPayload
