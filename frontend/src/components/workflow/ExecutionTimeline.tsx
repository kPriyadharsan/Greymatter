import { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import type { WorkflowStepResult } from "../../types/api";
import { WorkerStatusBadge } from "./WorkerStatusBadge";

function formatTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString(undefined, { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function ExecutionTimeline({ steps }: { steps: WorkflowStepResult[] }) {
  const [expandedId, setExpandedId] = useState<string | null>(steps[0]?.step_id ?? null);

  if (steps.length === 0) {
    return <p className="muted">Run this workflow to inspect each step's timeline, inputs, and outputs.</p>;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {steps.map((step) => {
        const isOpen = expandedId === step.step_id;
        return (
          <div
            key={step.step_id}
            style={{
              border: "1px solid var(--border)",
              borderRadius: "var(--radius-md)",
              background: "var(--surface)",
              overflow: "hidden",
            }}
          >
            <button
              type="button"
              onClick={() => setExpandedId(isOpen ? null : step.step_id)}
              aria-expanded={isOpen}
              style={{
                width: "100%",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 12,
                padding: "12px 14px",
                background: "transparent",
                border: "none",
                color: "var(--text)",
                textAlign: "left",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
                {isOpen ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 600, fontSize: 14 }}>{step.name}</div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    {step.description}
                  </div>
                </div>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 10, flexShrink: 0 }}>
                <span className="muted mono" style={{ fontSize: 11 }}>
                  {formatTime(step.started_at)} → {formatTime(step.completed_at)} ({step.duration_ms}ms)
                </span>
                <WorkerStatusBadge status={step.status} />
              </div>
            </button>

            {isOpen && (
              <div
                style={{
                  borderTop: "1px solid var(--border)",
                  padding: 14,
                  background: "var(--surface-muted)",
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                  gap: 12,
                }}
              >
                <div>
                  <div className="muted" style={{ fontSize: 11, fontWeight: 600, marginBottom: 6 }}>
                    INPUT
                  </div>
                  <pre className="code-block">{JSON.stringify(step.input, null, 2)}</pre>
                </div>
                <div>
                  <div className="muted" style={{ fontSize: 11, fontWeight: 600, marginBottom: 6 }}>
                    OUTPUT
                  </div>
                  <pre className="code-block">{JSON.stringify(step.output, null, 2)}</pre>
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
