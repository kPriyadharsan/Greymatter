import { useState } from "react";
import { CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import type { PendingApprovalPayload } from "../../types/api";

interface ApprovalPanelProps {
  pending: PendingApprovalPayload;
  busy: boolean;
  onDecision: (decision: "approve" | "reject", note: string) => void;
}

export function ApprovalPanel({ pending, busy, onDecision }: ApprovalPanelProps) {
  const [note, setNote] = useState("");

  return (
    <div
      className="card"
      style={{
        borderColor: "color-mix(in srgb, var(--warning) 50%, transparent)",
        background: "var(--warning-soft)",
      }}
      role="region"
      aria-label="Human approval checkpoint"
    >
      <div style={{ display: "flex", alignItems: "flex-start", gap: 10, marginBottom: 12 }}>
        <ShieldAlert size={20} style={{ color: "var(--warning)", flexShrink: 0, marginTop: 2 }} />
        <div>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>Waiting for your approval</h3>
          <p className="muted" style={{ margin: "4px 0 0" }}>
            {pending.simulation_note}
          </p>
        </div>
      </div>

      <div
        style={{
          background: "var(--surface)",
          border: "1px solid var(--border)",
          borderRadius: "var(--radius-md)",
          padding: 14,
          marginBottom: 14,
          fontSize: 13,
        }}
      >
        <div>
          <strong>Action:</strong> {pending.action_summary}
        </div>
        <div style={{ marginTop: 4 }}>
          <strong>Recipient label:</strong> {pending.recipient_label}
        </div>
        <div style={{ marginTop: 4 }} className="muted">
          {pending.prepared_message}
        </div>
      </div>

      <div className="field" style={{ marginBottom: 14 }}>
        <label htmlFor="reviewer-note">Optional reviewer note</label>
        <input
          id="reviewer-note"
          className="input"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="e.g. Verified demo payload"
          maxLength={300}
        />
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
        <button
          type="button"
          className="btn btn-success"
          disabled={busy}
          onClick={() => onDecision("approve", note)}
        >
          <CheckCircle2 size={16} />
          Approve &amp; continue
        </button>
        <button
          type="button"
          className="btn btn-danger"
          disabled={busy}
          onClick={() => onDecision("reject", note)}
        >
          <XCircle size={16} />
          Reject action
        </button>
      </div>
    </div>
  );
}
