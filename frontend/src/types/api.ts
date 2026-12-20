export type WorkflowId =
  | "sequential"
  | "parallel"
  | "conditional"
  | "retry"
  | "human-approval"
  | "combined";

export type ExecutionStatus =
  | "idle"
  | "running"
  | "completed"
  | "failed"
  | "waiting_for_approval"
  | "retrying"
  | "rejected";

export type SandboxOperation =
  | "read_file"
  | "write_file"
  | "network_request"
  | "run_command"
  | "read_env";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  mode: string;
  requires_api_keys: boolean;
  requires_database: boolean;
}

export interface WorkflowCatalogItem {
  workflow_id: WorkflowId;
  name: string;
  short_description: string;
  explanation: string;
  use_case: string;
  pattern_summary: string;
  default_inputs: Record<string, unknown>;
  input_hints: Record<string, string>;
  is_stateless_simulation: boolean;
}

export interface WorkflowStepResult {
  step_id: string;
  name: string;
  description: string;
  status: ExecutionStatus;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  started_at: string;
  completed_at: string;
  duration_ms: number;
}

export interface ExecutionLogEntry {
  timestamp: string;
  level: "info" | "warning" | "error";
  step_id: string | null;
  message: string;
}

export interface PendingApprovalPayload {
  checkpoint_id: string;
  run_id: string;
  workflow_id: "human-approval";
  action_type: "simulated_notification";
  action_summary: string;
  recipient_label: string;
  prepared_message: string;
  prepared_at: string;
  prior_steps: WorkflowStepResult[];
  prior_logs: ExecutionLogEntry[];
  started_at: string;
  simulation_note: string;
}

export interface WorkflowRunRequest {
  prompt?: string;
  topic?: string;
  category_hint?: "auto" | "coding" | "ai" | "general";
  max_attempts?: number;
  fail_until_attempt?: number;
  action_summary?: string;
  recipient_label?: string;
  simulate_worker_failure?: boolean;
}

export interface WorkflowRunResponse {
  run_id: string;
  workflow_id: WorkflowId;
  status: ExecutionStatus;
  started_at: string;
  completed_at: string;
  steps: WorkflowStepResult[];
  execution_logs: ExecutionLogEntry[];
  workflow_state: Record<string, unknown>;
  final_output: Record<string, unknown> | null;
  error_details: string | null;
  pending_approval: PendingApprovalPayload | null;
  notice: string;
}

export interface HumanApprovalResumeRequest {
  decision: "approve" | "reject";
  reviewer_note: string;
  pending_state: PendingApprovalPayload;
}

export interface SandboxCheckRequest {
  operation: SandboxOperation;
  target: string;
}

export interface SandboxCheckResponse {
  operation: SandboxOperation;
  target: string;
  allowed: boolean;
  decision: "allowed" | "blocked";
  policy_rule: string;
  reason: string;
  risk_category: "low" | "medium" | "high" | "critical";
  security_lesson: string;
  disclaimer: string;
}

export interface LocalRunRecord {
  run_id: string;
  workflow_id: WorkflowId;
  status: ExecutionStatus;
  completed_at: string;
  step_count: number;
}
