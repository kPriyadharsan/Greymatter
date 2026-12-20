import { ArrowRight } from "lucide-react";
import type { WorkflowStepResult } from "../../types/api";
import { WorkerStatusBadge } from "./WorkerStatusBadge";

export function WorkflowGraph({ steps }: { steps: WorkflowStepResult[] }) {
  if (steps.length === 0) return null;

  return (
    <div className="graph-strip" aria-label="Workflow execution graph">
      {steps.map((step, index) => (
        <div key={step.step_id} style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div className={`graph-node graph-node-${step.status}`}>
            <strong style={{ fontSize: 13 }}>{step.name}</strong>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
              <WorkerStatusBadge status={step.status} />
              <span className="muted mono" style={{ fontSize: 11 }}>
                {step.duration_ms}ms
              </span>
            </div>
          </div>
          {index < steps.length - 1 && (
            <ArrowRight size={15} style={{ color: "var(--text-muted)", flexShrink: 0 }} aria-hidden="true" />
          )}
        </div>
      ))}
    </div>
  );
}
