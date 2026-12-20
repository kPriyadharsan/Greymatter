"""Stateless Human-in-the-Loop orchestration (safe for multi-instance Vercel Functions)."""

from __future__ import annotations

import asyncio
import uuid

from app.orchestration.state import RunRecorder, utcnow
from app.schemas.workflow import (
    HumanApprovalResumeRequest,
    PendingApprovalPayload,
    WorkflowRunRequest,
    WorkflowRunResponse,
)


async def start_human_approval(
    req: WorkflowRunRequest,
    *,
    step_timeout: float,
) -> WorkflowRunResponse:
    """Prepare a simulated action and pause at a stateless approval checkpoint."""
    rec = RunRecorder(step_timeout=step_timeout)
    action_summary = (req.action_summary or "Send project status summary (simulation only)").strip()
    recipient_label = (req.recipient_label or "Team Channel (demo)").strip()
    prepared_message = (
        f"Draft notification for {recipient_label}: '{action_summary}'. "
        "No real email, payment, or deletion will occur."
    )

    async def prepare_action() -> dict[str, object]:
        await asyncio.sleep(0.03)
        return {
            "action_summary": action_summary,
            "recipient_label": recipient_label,
            "prepared_message": prepared_message,
            "side_effects": "none (simulation)",
        }

    await rec.run_step(
        step_id="prepare-action",
        name="Prepare Action",
        description="Drafts a proposed action and pauses before any simulated execution.",
        input_data={"action_summary": action_summary, "recipient_label": recipient_label},
        fn=prepare_action,
    )

    rec.log(
        "Paused at human approval checkpoint. State returned to client (stateless).",
        level="warning",
        step_id="await-approval",
    )

    checkpoint = PendingApprovalPayload(
        checkpoint_id=f"chk_{uuid.uuid4().hex[:10]}",
        run_id=rec.run_id,
        action_summary=action_summary,
        recipient_label=recipient_label,
        prepared_message=prepared_message,
        prepared_at=utcnow(),
        prior_steps=rec.steps,
        prior_logs=rec.logs,
        started_at=rec.started_at,
    )

    rec.state = {
        "checkpoint_id": checkpoint.checkpoint_id,
        "awaiting_decision": True,
        "action_summary": action_summary,
        "recipient_label": recipient_label,
    }

    return WorkflowRunResponse(
        run_id=rec.run_id,
        workflow_id="human-approval",
        status="waiting_for_approval",
        started_at=rec.started_at,
        completed_at=utcnow(),
        steps=rec.steps,
        execution_logs=rec.logs,
        workflow_state=rec.state,
        pending_approval=checkpoint,
    )


async def resume_human_approval(
    req: HumanApprovalResumeRequest,
    *,
    step_timeout: float,
) -> WorkflowRunResponse:
    """Resume a stateless approval checkpoint with an explicit approve/reject decision."""
    pending = req.pending_state
    rec = RunRecorder(run_id=pending.run_id, step_timeout=step_timeout)
    rec.started_at = pending.started_at
    rec.steps = list(pending.prior_steps)
    rec.logs = list(pending.prior_logs)
    rec.state = {
        "checkpoint_id": pending.checkpoint_id,
        "action_summary": pending.action_summary,
        "recipient_label": pending.recipient_label,
        "decision": req.decision,
        "reviewer_note": req.reviewer_note,
    }

    approved = req.decision == "approve"
    rec.log(
        f"Received explicit decision '{req.decision}' for checkpoint {pending.checkpoint_id}.",
        step_id="human-decision",
    )

    async def record_decision() -> dict[str, object]:
        await asyncio.sleep(0.02)
        return {
            "decision": req.decision,
            "reviewer_note": req.reviewer_note or "(no note)",
            "checkpoint_id": pending.checkpoint_id,
        }

    await rec.run_step(
        step_id="human-decision",
        name="Human Decision",
        description="Validates the reviewer's explicit approve or reject decision.",
        input_data={"checkpoint_id": pending.checkpoint_id, "decision": req.decision},
        fn=record_decision,
        status_on_success="completed" if approved else "rejected",
    )

    if not approved:
        rec.log("Action cancelled after reviewer rejection. Zero side effects executed.")
        return WorkflowRunResponse(
            run_id=rec.run_id,
            workflow_id="human-approval",
            status="rejected",
            started_at=rec.started_at,
            completed_at=utcnow(),
            steps=rec.steps,
            execution_logs=rec.logs,
            workflow_state=rec.state,
            final_output={
                "outcome": "rejected",
                "message": "Action was rejected by the reviewer and NOT executed.",
                "side_effects": "none",
            },
        )

    async def simulate_execution() -> dict[str, object]:
        await asyncio.sleep(0.02)
        return {
            "simulated_delivery": True,
            "recipient_label": pending.recipient_label,
            "summary": pending.action_summary,
            "side_effects": "none (educational simulation only)",
        }

    await rec.run_step(
        step_id="execute-simulated",
        name="Execute Approved Action (Simulated)",
        description="Completes the simulated action now that approval was received.",
        input_data={"prepared_message": pending.prepared_message},
        fn=simulate_execution,
    )

    return WorkflowRunResponse(
        run_id=rec.run_id,
        workflow_id="human-approval",
        status="completed",
        started_at=rec.started_at,
        completed_at=utcnow(),
        steps=rec.steps,
        execution_logs=rec.logs,
        workflow_state=rec.state,
        final_output={
            "outcome": "approved_and_simulated",
            "message": f"Simulated action approved and completed for {pending.recipient_label}.",
            "side_effects": "none",
        },
    )
