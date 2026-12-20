import type { ExecutionStatus } from "../../types/api";

const LABELS: Record<ExecutionStatus, string> = {
  idle: "Idle",
  running: "Running",
  completed: "Completed",
  failed: "Failed",
  waiting_for_approval: "Waiting for approval",
  retrying: "Retrying",
  rejected: "Rejected",
};

export function WorkerStatusBadge({ status }: { status: ExecutionStatus }) {
  return <span className={`badge badge-${status}`}>{LABELS[status] ?? status}</span>;
}
