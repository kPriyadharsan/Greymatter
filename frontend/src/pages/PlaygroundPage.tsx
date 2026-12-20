import { useEffect, useMemo, useState } from "react";
import { Play, RotateCcw } from "lucide-react";
import { useParams } from "react-router-dom";
import { ApprovalPanel } from "../components/workflow/ApprovalPanel";
import { ExecutionTimeline } from "../components/workflow/ExecutionTimeline";
import { InspectorTabs } from "../components/workflow/Inspectors";
import { WorkerStatusBadge } from "../components/workflow/WorkerStatusBadge";
import { WorkflowGraph } from "../components/workflow/WorkflowGraph";
import { api, ApiError } from "../services/api";
import type {
  ExecutionStatus,
  WorkflowCatalogItem,
  WorkflowId,
  WorkflowRunRequest,
  WorkflowRunResponse,
} from "../types/api";

interface PlaygroundPageProps {
  workflows: WorkflowCatalogItem[];
  catalogError: string | null;
  onRunRecorded: (res: WorkflowRunResponse) => void;
}

const VALID_IDS: WorkflowId[] = [
  "sequential",
  "parallel",
  "conditional",
  "retry",
  "human-approval",
  "combined",
];

export function PlaygroundPage({ workflows, catalogError, onRunRecorded }: PlaygroundPageProps) {
  const { workflowId: rawId } = useParams<{ workflowId: string }>();
  const workflowId: WorkflowId = VALID_IDS.includes(rawId as WorkflowId)
    ? (rawId as WorkflowId)
    : "sequential";

  const meta = useMemo(
    () => workflows.find((w) => w.workflow_id === workflowId) ?? null,
    [workflows, workflowId],
  );

  // Input controls
  const [topic, setTopic] = useState("");
  const [prompt, setPrompt] = useState("");
  const [categoryHint, setCategoryHint] = useState<"auto" | "coding" | "ai" | "general">("auto");
  const [maxAttempts, setMaxAttempts] = useState(3);
  const [failUntilAttempt, setFailUntilAttempt] = useState(1);
  const [simulateWorkerFailure, setSimulateWorkerFailure] = useState(false);
  const [actionSummary, setActionSummary] = useState("");
  const [recipientLabel, setRecipientLabel] = useState("");

  // Execution state
  const [status, setStatus] = useState<ExecutionStatus>("idle");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<WorkflowRunResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Reset form defaults when switching labs.
  useEffect(() => {
    setResult(null);
    setErrorMsg(null);
    setStatus("idle");
    const defaults = meta?.default_inputs ?? {};
    setTopic(String(defaults.topic ?? ""));
    setPrompt(String(defaults.prompt ?? ""));
    setCategoryHint((defaults.category_hint as "auto" | "coding" | "ai" | "general") ?? "auto");
    setMaxAttempts(Number(defaults.max_attempts ?? 3));
    setFailUntilAttempt(Number(defaults.fail_until_attempt ?? 1));
    setSimulateWorkerFailure(Boolean(defaults.simulate_worker_failure ?? false));
    setActionSummary(String(defaults.action_summary ?? "Publish weekly project update (simulation)"));
    setRecipientLabel(String(defaults.recipient_label ?? "Engineering Team (demo)"));
  }, [workflowId, meta]);

  const handleRun = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatus("running");
    const payload: WorkflowRunRequest = {
      ...(workflowId === "sequential" || workflowId === "parallel" || workflowId === "retry"
        ? { topic: topic.trim() || undefined }
        : {}),
      ...(workflowId === "conditional" || workflowId === "combined"
        ? { prompt: prompt.trim() || undefined, category_hint: categoryHint }
        : {}),
      ...(workflowId === "parallel" ? { simulate_worker_failure: simulateWorkerFailure } : {}),
      ...(workflowId === "retry" || workflowId === "combined"
        ? { max_attempts: maxAttempts, fail_until_attempt: failUntilAttempt }
        : {}),
      ...(workflowId === "human-approval"
        ? {
            action_summary: actionSummary.trim() || undefined,
            recipient_label: recipientLabel.trim() || undefined,
          }
        : {}),
    };

    try {
      const res = await api.runWorkflow(workflowId, payload);
      setResult(res);
      setStatus(res.status);
      onRunRecorded(res);
    } catch (err) {
      setResult(null);
      setStatus("failed");
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to run workflow.");
    } finally {
      setBusy(false);
    }
  };

  const handleApprovalDecision = async (decision: "approve" | "reject", reviewerNote: string) => {
    if (!result?.pending_approval) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const resumed = await api.resumeHumanApproval({
        decision,
        reviewer_note: reviewerNote,
        pending_state: result.pending_approval,
      });
      setResult(resumed);
      setStatus(resumed.status);
      onRunRecorded(resumed);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to resume approval checkpoint.");
    } finally {
      setBusy(false);
    }
  };

  const handleReset = () => {
    setResult(null);
    setErrorMsg(null);
    setStatus("idle");
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
      {/* Header */}
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 12 }}>
        <div>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
            <h1 className="page-title">{meta?.name ?? workflowId} Lab</h1>
            <WorkerStatusBadge status={status} />
          </div>
          <p className="subtitle">
            {meta?.explanation ??
              "Explore this deterministic orchestration pattern using live backend requests."}
          </p>
          {meta && (
            <p className="muted" style={{ marginTop: 8 }}>
              <strong>Common use case:</strong> {meta.use_case}
            </p>
          )}
        </div>
      </div>

      {catalogError && (
        <div className="banner banner-error" role="alert">
          <strong>Backend unreachable:</strong> {catalogError}
        </div>
      )}

      {/* Disclaimer */}
      <div className="banner">
        <span>
          <strong>Educational simulation:</strong> Executes predefined deterministic demo workers on
          the FastAPI backend. No LLM account, API key, database, or external side effects are used.
        </span>
      </div>

      {/* Inputs + Run */}
      <section className="card">
        <h2 className="section-title">Configure inputs</h2>
        <div className="grid-2" style={{ marginBottom: 16 }}>
          {(workflowId === "sequential" || workflowId === "parallel" || workflowId === "retry") && (
            <div className="field">
              <label htmlFor="wf-topic">Topic</label>
              <input
                id="wf-topic"
                className="input"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="Enter a short topic"
                maxLength={200}
              />
            </div>
          )}

          {(workflowId === "conditional" || workflowId === "combined") && (
            <>
              <div className="field">
                <label htmlFor="wf-prompt">Prompt / question</label>
                <input
                  id="wf-prompt"
                  className="input"
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  placeholder="Try: 'Fix a Python API bug' or 'Explain RAG agents'"
                  maxLength={2000}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-hint">Route override</label>
                <select
                  id="wf-hint"
                  className="select"
                  value={categoryHint}
                  onChange={(e) =>
                    setCategoryHint(e.target.value as "auto" | "coding" | "ai" | "general")
                  }
                >
                  <option value="auto">Auto (keyword rules)</option>
                  <option value="coding">Force: Coding worker</option>
                  <option value="ai">Force: AI worker</option>
                  <option value="general">Force: General worker</option>
                </select>
              </div>
            </>
          )}

          {workflowId === "parallel" && (
            <div className="field" style={{ justifyContent: "center" }}>
              <label
                htmlFor="wf-sim-fail"
                style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer" }}
              >
                <input
                  id="wf-sim-fail"
                  type="checkbox"
                  checked={simulateWorkerFailure}
                  onChange={(e) => setSimulateWorkerFailure(e.target.checked)}
                />
                Simulate Cost Worker failure (test partial aggregation)
              </label>
            </div>
          )}

          {(workflowId === "retry" || workflowId === "combined") && (
            <>
              <div className="field">
                <label htmlFor="wf-max">Max attempts (hard cap: 3)</label>
                <select
                  id="wf-max"
                  className="select"
                  value={maxAttempts}
                  onChange={(e) => setMaxAttempts(Number(e.target.value))}
                >
                  <option value={1}>1 attempt</option>
                  <option value={2}>2 attempts</option>
                  <option value={3}>3 attempts</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="wf-fail-until">Fail until attempt #</label>
                <select
                  id="wf-fail-until"
                  className="select"
                  value={failUntilAttempt}
                  onChange={(e) => setFailUntilAttempt(Number(e.target.value))}
                >
                  <option value={0}>0 (succeed immediately)</option>
                  <option value={1}>1 (fail once, then succeed)</option>
                  <option value={2}>2 (fail twice, succeed on 3rd)</option>
                  <option value={3}>3 (exhaust all retries)</option>
                </select>
              </div>
            </>
          )}

          {workflowId === "human-approval" && (
            <>
              <div className="field">
                <label htmlFor="wf-action">Proposed action (simulated)</label>
                <input
                  id="wf-action"
                  className="input"
                  value={actionSummary}
                  onChange={(e) => setActionSummary(e.target.value)}
                  maxLength={400}
                />
              </div>
              <div className="field">
                <label htmlFor="wf-recipient">Recipient label</label>
                <input
                  id="wf-recipient"
                  className="input"
                  value={recipientLabel}
                  onChange={(e) => setRecipientLabel(e.target.value)}
                  maxLength={120}
                />
              </div>
            </>
          )}
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void handleRun()}
            disabled={busy}
          >
            <Play size={15} />
            {busy ? "Running…" : "Run workflow"}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleReset}
            disabled={busy || !result}
          >
            <RotateCcw size={15} />
            Reset
          </button>
        </div>
      </section>

      {errorMsg && (
        <div className="banner banner-error" role="alert">
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Pending Human Approval Checkpoint */}
      {result?.status === "waiting_for_approval" && result.pending_approval && (
        <ApprovalPanel
          pending={result.pending_approval}
          busy={busy}
          onDecision={(decision, note) => void handleApprovalDecision(decision, note)}
        />
      )}

      {/* Visual Execution Graph */}
      {result && (
        <section className="card">
          <h2 className="section-title">Execution graph</h2>
          <WorkflowGraph steps={result.steps} />
          {result.error_details && (
            <div className="banner banner-warning" style={{ marginTop: 14 }}>
              {result.error_details}
            </div>
          )}
        </section>
      )}

      {/* Step Timeline & Inspectors */}
      <section className="card">
        <h2 className="section-title">Step-by-step timeline</h2>
        <ExecutionTimeline steps={result?.steps ?? []} />
      </section>

      {result && (
        <section className="card">
          <h2 className="section-title">Result, state &amp; logs</h2>
          <InspectorTabs
            state={result.workflow_state}
            logs={result.execution_logs}
            finalOutput={result.final_output}
          />
        </section>
      )}
    </div>
  );
}
