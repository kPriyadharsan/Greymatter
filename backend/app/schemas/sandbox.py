"""Schemas for the educational Sandbox Policy Simulator (never executes code)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SandboxOperation = Literal[
    "read_file",
    "write_file",
    "network_request",
    "run_command",
    "read_env",
]


class SandboxCheckRequest(BaseModel):
    model_config = {"extra": "forbid"}

    operation: SandboxOperation
    target: str = Field(min_length=1, max_length=300)


class SandboxCheckResponse(BaseModel):
    operation: SandboxOperation
    target: str
    allowed: bool
    decision: Literal["allowed", "blocked"]
    policy_rule: str
    reason: str
    risk_category: Literal["low", "medium", "high", "critical"]
    security_lesson: str
    disclaimer: str = (
        "Sandbox Policy Simulator only — evaluates declarative rules without "
        "executing code, accessing files, or making network calls."
    )
