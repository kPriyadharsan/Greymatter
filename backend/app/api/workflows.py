"""Workflow catalog, execution, stateless human approval, and sandbox policy routes."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.core.errors import InvalidWorkflowInputError, WorkflowNotFoundError
from app.orchestration.catalog import WORKFLOW_CATALOG
from app.orchestration.combined import run_combined
from app.orchestration.conditional import run_conditional
from app.orchestration.human_approval import resume_human_approval, start_human_approval
from app.orchestration.parallel import run_parallel
from app.orchestration.retry import run_retry
from app.orchestration.sequential import run_sequential
from app.sandbox.policy_simulator import evaluate_sandbox_policy
from app.schemas.sandbox import SandboxCheckRequest, SandboxCheckResponse
from app.schemas.workflow import (
    HumanApprovalResumeRequest,
    WorkflowCatalogItem,
    WorkflowRunRequest,
    WorkflowRunResponse,
)

router = APIRouter(prefix="/api/v1", tags=["workflows"])


@router.get("/workflows", response_model=list[WorkflowCatalogItem])
async def list_workflows() -> list[WorkflowCatalogItem]:
    """Return the complete catalog of educational orchestration patterns."""
    return list(WORKFLOW_CATALOG.values())


@router.get("/workflows/{workflow_id}", response_model=WorkflowCatalogItem)
async def get_workflow(workflow_id: str) -> WorkflowCatalogItem:
    """Return metadata and educational details for a single workflow pattern."""
    item = WORKFLOW_CATALOG.get(workflow_id)  # type: ignore[arg-type]
    if item is None:
        raise WorkflowNotFoundError(workflow_id)
    return item


@router.post("/workflows/human-approval/resume", response_model=WorkflowRunResponse)
async def resume_approval_route(payload: HumanApprovalResumeRequest) -> WorkflowRunResponse:
    """Statelessly resume a paused human-in-the-loop checkpoint."""
    settings = get_settings()
    return await resume_human_approval(payload, step_timeout=settings.step_timeout_seconds)


@router.post("/workflows/{workflow_id}/run", response_model=WorkflowRunResponse)
async def run_workflow(
    workflow_id: str,
    payload: WorkflowRunRequest | None = None,
) -> WorkflowRunResponse:
    """Execute one deterministic educational workflow pattern."""
    settings = get_settings()
    req = payload or WorkflowRunRequest()

    # Enforce configured global input length bound safely.
    for field_val in (req.prompt, req.topic, req.action_summary):
        if field_val and len(field_val) > settings.max_input_length:
            raise InvalidWorkflowInputError(
                f"Input exceeds configured max length of {settings.max_input_length} characters."
            )

    if workflow_id == "sequential":
        return await run_sequential(req, step_timeout=settings.step_timeout_seconds)
    if workflow_id == "parallel":
        return await run_parallel(req, step_timeout=settings.step_timeout_seconds)
    if workflow_id == "conditional":
        return await run_conditional(req, step_timeout=settings.step_timeout_seconds)
    if workflow_id == "retry":
        return await run_retry(
            req,
            step_timeout=settings.step_timeout_seconds,
            hard_max_attempts=settings.max_retry_attempts,
        )
    if workflow_id == "human-approval":
        return await start_human_approval(req, step_timeout=settings.step_timeout_seconds)
    if workflow_id == "combined":
        return await run_combined(
            req,
            step_timeout=settings.step_timeout_seconds,
            hard_max_attempts=settings.max_retry_attempts,
        )
    raise WorkflowNotFoundError(workflow_id)


@router.post("/sandbox/check", response_model=SandboxCheckResponse)
async def check_sandbox_policy(payload: SandboxCheckRequest) -> SandboxCheckResponse:
    """Evaluate a simulated agent action against declarative sandbox policy rules."""
    return evaluate_sandbox_policy(payload)
