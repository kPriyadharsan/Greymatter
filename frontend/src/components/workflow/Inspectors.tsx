import { useState } from "react";
import type { ExecutionLogEntry } from "../../types/api";

export function StateInspector({ state }: { state: Record<string, unknown> }) {
  return (
    <pre className="code-block" aria-label="Workflow state JSON">
      {JSON.stringify(state, null, 2)}
    </pre>
  );
}

export function LogPanel({ logs }: { logs: ExecutionLogEntry[] }) {
  if (logs.length === 0) return <p className="muted">No logs recorded yet.</p>;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      {logs.map((entry, idx) => {
        const color =
          entry.level === "error"
            ? "var(--danger)"
            : entry.level === "warning"
              ? "var(--warning)"
              : "var(--text-secondary)";
        return (
          <div
            key={`${entry.timestamp}-${idx}`}
            style={{
              display: "flex",
              gap: 10,
              fontSize: 12,
              padding: "6px 10px",
              borderRadius: "var(--radius-sm)",
              background: "var(--surface-muted)",
              border: "1px solid var(--border)",
            }}
          >
            <span className="mono muted" style={{ flexShrink: 0 }}>
              {new Date(entry.timestamp).toLocaleTimeString(undefined, { hour12: false })}
            </span>
            <span
              className="mono"
              style={{ flexShrink: 0, fontWeight: 600, color, textTransform: "uppercase" }}
            >
              {entry.level}
            </span>
            <span style={{ color: "var(--text)" }}>{entry.message}</span>
          </div>
        );
      })}
    </div>
  );
}

export function InspectorTabs({
  state,
  logs,
  finalOutput,
}: {
  state: Record<string, unknown>;
  logs: ExecutionLogEntry[];
  finalOutput: Record<string, unknown> | null;
}) {
  const [tab, setTab] = useState<"result" | "state" | "logs">("result");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="tabs" role="tablist" aria-label="Execution details">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "result"}
          className={`tab-btn ${tab === "result" ? "active" : ""}`}
          onClick={() => setTab("result")}
        >
          Final Result
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "state"}
          className={`tab-btn ${tab === "state" ? "active" : ""}`}
          onClick={() => setTab("state")}
        >
          State Inspector
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "logs"}
          className={`tab-btn ${tab === "logs" ? "active" : ""}`}
          onClick={() => setTab("logs")}
        >
          Logs ({logs.length})
        </button>
      </div>

      {tab === "result" &&
        (finalOutput ? (
          <pre className="code-block">{JSON.stringify(finalOutput, null, 2)}</pre>
        ) : (
          <p className="muted">No final output yet. Complete or resume the workflow to view results.</p>
        ))}
      {tab === "state" && <StateInspector state={state} />}
      {tab === "logs" && <LogPanel logs={logs} />}
    </div>
  );
}
