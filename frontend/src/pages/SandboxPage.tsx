import { useState } from "react";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import { api, ApiError } from "../services/api";
import type { SandboxCheckResponse, SandboxOperation } from "../types/api";

const PRESETS: { label: string; operation: SandboxOperation; target: string }[] = [
  { label: "Read permitted sample file", operation: "read_file", target: "/workspace/samples/guide.md" },
  { label: "Write to temp workspace", operation: "write_file", target: "/workspace/tmp/notes.txt" },
  { label: "Read .env secret file", operation: "read_file", target: "/workspace/samples/.env" },
  { label: "Path traversal escape", operation: "read_file", target: "/workspace/samples/../../etc/passwd" },
  { label: "Access protected system file", operation: "read_file", target: "/etc/passwd" },
  { label: "Approved egress host", operation: "network_request", target: "https://docs.example.edu/api" },
  { label: "Unapproved external host", operation: "network_request", target: "https://unapproved.example.com" },
  { label: "Run arbitrary shell command", operation: "run_command", target: "cat /etc/shadow" },
];

export function SandboxPage() {
  const [operation, setOperation] = useState<SandboxOperation>("read_file");
  const [target, setTarget] = useState("/workspace/samples/guide.md");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<SandboxCheckResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const runCheck = async (op: SandboxOperation = operation, tgt: string = target) => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.checkSandboxPolicy({ operation: op, target: tgt });
      setResult(res);
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiError ? err.message : "Unable to evaluate policy.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <div>
        <h1 className="page-title">Sandbox Policy Simulator</h1>
        <p className="subtitle">
          Learn how isolated code execution, permissions, resource limits, and security boundaries
          protect applications from untrusted AI-generated actions.
        </p>
      </div>

      <div className="banner banner-warning">
        <ShieldAlert size={18} style={{ flexShrink: 0, marginTop: 1 }} />
        <span>
          <strong>Policy simulator only — NOT a real security sandbox.</strong> No code is executed,
          no files are opened, and no network calls are performed. Arbitrary execution endpoints are
          intentionally absent from the backend.
        </span>
      </div>

      {/* Interactive Simulator */}
      <section className="card">
        <h2 className="section-title">Test an operation against policy rules</h2>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 16 }}>
          {PRESETS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              className="btn btn-secondary"
              style={{ height: 32, fontSize: 12, padding: "0 12px" }}
              onClick={() => {
                setOperation(preset.operation);
                setTarget(preset.target);
                void runCheck(preset.operation, preset.target);
              }}
            >
              {preset.label}
            </button>
          ))}
        </div>

        <div className="grid-2" style={{ marginBottom: 14 }}>
          <div className="field">
            <label htmlFor="sb-op">Operation type</label>
            <select
              id="sb-op"
              className="select"
              value={operation}
              onChange={(e) => setOperation(e.target.value as SandboxOperation)}
            >
              <option value="read_file">Read file</option>
              <option value="write_file">Write file</option>
              <option value="network_request">Network request</option>
              <option value="read_env">Read environment variable</option>
              <option value="run_command">Run shell command</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="sb-target">Target path, host, or command</label>
            <input
              id="sb-target"
              className="input mono"
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              maxLength={300}
            />
          </div>
        </div>

        <button
          type="button"
          className="btn btn-primary"
          disabled={busy || !target.trim()}
          onClick={() => void runCheck()}
        >
          <ShieldCheck size={16} />
          {busy ? "Checking…" : "Evaluate policy"}
        </button>

        {error && (
          <div className="banner banner-error" style={{ marginTop: 14 }} role="alert">
            {error}
          </div>
        )}

        {result && (
          <div
            style={{
              marginTop: 16,
              padding: 16,
              borderRadius: "var(--radius-md)",
              border: `1px solid ${result.allowed ? "var(--success)" : "var(--danger)"}`,
              background: result.allowed ? "var(--success-soft)" : "var(--danger-soft)",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
              <span className={`badge badge-${result.decision}`}>{result.decision}</span>
              <span className="mono" style={{ fontSize: 12, fontWeight: 600 }}>
                {result.policy_rule}
              </span>
              <span className="muted" style={{ fontSize: 12 }}>
                risk: {result.risk_category}
              </span>
            </div>
            <p style={{ margin: "0 0 8px", fontSize: 14 }}>{result.reason}</p>
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              <strong>Security lesson:</strong> {result.security_lesson}
            </p>
          </div>
        )}
      </section>

      {/* Educational Concepts */}
      <section className="grid-2">
        <div className="card">
          <h2 className="section-title">Why never run untrusted code in FastAPI?</h2>
          <p className="muted" style={{ margin: 0, lineHeight: 1.65 }}>
            Calling <span className="mono">eval()</span>, <span className="mono">exec()</span>, or
            shell subprocesses inside an API server lets malicious input read environment secrets,
            modify app memory, exhaust CPU/RAM, or pivot across the internal network.
          </p>
        </div>

        <div className="card">
          <h2 className="section-title">Core sandbox boundaries</h2>
          <ul className="muted" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7 }}>
            <li><strong>Filesystem:</strong> Read-only root, scoped writable tmp dir, block <span className="mono">..</span> traversal.</li>
            <li><strong>Network:</strong> Egress denied by default; allowlist domains; block metadata IPs.</li>
            <li><strong>Compute limits:</strong> Hard CPU quota, memory cap, and wall-clock timeout.</li>
            <li><strong>Secrets:</strong> Never pass host <span className="mono">.env</span> or long-lived tokens into the sandbox.</li>
          </ul>
        </div>
      </section>

      <section className="card">
        <h2 className="section-title">Isolation layers compared</h2>
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr style={{ borderBottom: "1px solid var(--border)", textAlign: "left", color: "var(--text-muted)" }}>
                <th style={{ padding: "8px 12px" }}>Approach</th>
                <th style={{ padding: "8px 12px" }}>Boundary</th>
                <th style={{ padding: "8px 12px" }}>Trade-offs</th>
              </tr>
            </thead>
            <tbody>
              <tr style={{ borderBottom: "1px solid var(--border)" }}>
                <td style={{ padding: "10px 12px", fontWeight: 500 }}>In-process eval/exec</td>
                <td style={{ padding: "10px 12px" }}>None (shared process &amp; memory)</td>
                <td style={{ padding: "10px 12px" }} className="muted">Unsafe for untrusted code — full RCE risk.</td>
              </tr>
              <tr style={{ borderBottom: "1px solid var(--border)" }}>
                <td style={{ padding: "10px 12px", fontWeight: 500 }}>Docker container</td>
                <td style={{ padding: "10px 12px" }}>Linux namespaces &amp; cgroups</td>
                <td style={{ padding: "10px 12px" }} className="muted">Shares host kernel; kernel exploits can escape if misconfigured.</td>
              </tr>
              <tr>
                <td style={{ padding: "10px 12px", fontWeight: 500 }}>VM / microVM (e.g., Firecracker)</td>
                <td style={{ padding: "10px 12px" }}>Hardware-virtualized dedicated kernel</td>
                <td style={{ padding: "10px 12px" }} className="muted">Strongest isolation for running untrusted model-generated code.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
