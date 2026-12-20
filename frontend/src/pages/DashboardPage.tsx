import { ArrowRight, CheckCircle2, RotateCcw, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { BrandIcon } from "../components/brand/BrandLogo";
import { BRAND_DESCRIPTION, BRAND_NAME, BRAND_TAGLINE } from "../config/brand";
import { WorkerStatusBadge } from "../components/workflow/WorkerStatusBadge";
import type { LocalRunRecord, WorkflowCatalogItem, WorkflowId } from "../types/api";

interface DashboardPageProps {
  workflows: WorkflowCatalogItem[];
  catalogError: string | null;
  completedWorkflows: WorkflowId[];
  recentRuns: LocalRunRecord[];
  onClearProgress: () => void;
}

export function DashboardPage({
  workflows,
  catalogError,
  completedWorkflows,
  recentRuns,
  onClearProgress,
}: DashboardPageProps) {
  const totalCount = workflows.length || 6;
  const doneCount = completedWorkflows.length;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
      {/* Welcome */}
      <section>
        <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 4 }}>
          <BrandIcon size={44} decorative />
          <div style={{ minWidth: 0 }}>
            <h1 className="hero-title">{BRAND_NAME}</h1>
            <p className="muted" style={{ margin: "2px 0 0", fontSize: 13, fontWeight: 500 }}>
              {BRAND_TAGLINE}
            </p>
          </div>
        </div>
        <p className="subtitle">
          {BRAND_DESCRIPTION} Six deterministic labs and a declarative sandbox policy simulator —
          runs free with no API keys or database.
        </p>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginTop: 18 }}>
          <Link to="/playground/sequential" className="btn btn-primary">
            Start with Sequential
            <ArrowRight size={15} />
          </Link>
          <Link to="/playground/combined" className="btn btn-secondary">
            Try Combined Workflow
          </Link>
          <Link to="/sandbox" className="btn btn-secondary">
            <ShieldCheck size={15} />
            Sandbox Simulator
          </Link>
        </div>
      </section>

      {catalogError && (
        <div className="banner banner-error" role="alert">
          <strong>Backend unavailable:</strong> {catalogError}
        </div>
      )}

      {/* Progress & Architecture Summary */}
      <section className="grid-2">
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h2 className="section-title" style={{ margin: 0 }}>
              Learning progress
            </h2>
            <span className="muted mono">
              {doneCount} / {totalCount} labs
            </span>
          </div>
          <div
            style={{
              height: 8,
              borderRadius: "var(--radius-pill)",
              background: "var(--surface-muted)",
              overflow: "hidden",
              marginTop: 12,
            }}
          >
            <div
              style={{
                width: `${Math.min(100, Math.round((doneCount / totalCount) * 100))}%`,
                height: "100%",
                background: "var(--accent)",
                transition: "width 0.25s ease",
              }}
            />
          </div>
          <p className="muted" style={{ margin: "10px 0 0" }}>
            Progress and recent runs are stored locally in this browser only — not on a server
            database.
          </p>
        </div>

        <div className="card">
          <h2 className="section-title" style={{ margin: "0 0 8px" }}>
            Architecture at a glance
          </h2>
          <p className="muted" style={{ margin: 0, lineHeight: 1.6 }}>
            <span className="mono">React + Vite (frontend/)</span> sends typed JSON requests to{" "}
            <span className="mono">FastAPI (backend/)</span> via{" "}
            <span className="mono">VITE_API_BASE_URL</span>. Workflows use short-lived, stateless,
            deterministic Python workers suited for independent Vercel deployments.
          </p>
        </div>
      </section>

      {/* Orchestration Patterns */}
      <section>
        <h2 className="section-title">Orchestration labs</h2>
        {workflows.length === 0 ? (
          <div className="card muted">
            {catalogError
              ? "Connect to the FastAPI backend to load the live workflow catalog."
              : "Loading orchestration catalog…"}
          </div>
        ) : (
          <div className="grid-3">
            {workflows.map((wf) => {
              const completed = completedWorkflows.includes(wf.workflow_id);
              return (
                <Link
                  key={wf.workflow_id}
                  to={`/playground/${wf.workflow_id}`}
                  className="card card-interactive"
                  style={{ display: "flex", flexDirection: "column", gap: 8 }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                    }}
                  >
                    <strong style={{ fontSize: 15 }}>{wf.name}</strong>
                    {completed && (
                      <CheckCircle2
                        size={16}
                        style={{ color: "var(--success)" }}
                        aria-label="Completed"
                      />
                    )}
                  </div>
                  <p className="muted" style={{ margin: 0, flex: 1 }}>
                    {wf.short_description}
                  </p>
                  <div className="mono muted" style={{ fontSize: 11, marginTop: 4 }}>
                    {wf.pattern_summary}
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </section>

      {/* Recent runs (browser-local) */}
      <section>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 12,
          }}
        >
          <h2 className="section-title" style={{ margin: 0 }}>
            Recent runs (browser-local)
          </h2>
          {recentRuns.length > 0 && (
            <button type="button" className="btn btn-secondary" onClick={onClearProgress}>
              <RotateCcw size={14} />
              Clear history
            </button>
          )}
        </div>

        <div className="card" style={{ padding: 0, overflow: "hidden" }}>
          {recentRuns.length === 0 ? (
            <p className="muted" style={{ margin: 0, padding: 20 }}>
              No demonstration runs recorded yet. Open any lab above and click Run workflow.
            </p>
          ) : (
            <div style={{ overflowX: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                <thead>
                  <tr
                    style={{
                      borderBottom: "1px solid var(--border)",
                      color: "var(--text-muted)",
                      textAlign: "left",
                    }}
                  >
                    <th style={{ padding: "10px 16px", fontWeight: 500 }}>Workflow</th>
                    <th style={{ padding: "10px 16px", fontWeight: 500 }}>Status</th>
                    <th style={{ padding: "10px 16px", fontWeight: 500 }}>Steps</th>
                    <th style={{ padding: "10px 16px", fontWeight: 500, textAlign: "right" }}>
                      Completed
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {recentRuns.map((run) => (
                    <tr key={run.run_id} style={{ borderBottom: "1px solid var(--border)" }}>
                      <td style={{ padding: "11px 16px", fontWeight: 500 }}>
                        <Link to={`/playground/${run.workflow_id}`}>{run.workflow_id}</Link>
                      </td>
                      <td style={{ padding: "11px 16px" }}>
                        <WorkerStatusBadge status={run.status} />
                      </td>
                      <td style={{ padding: "11px 16px" }} className="mono muted">
                        {run.step_count}
                      </td>
                      <td
                        style={{ padding: "11px 16px", textAlign: "right" }}
                        className="mono muted"
                      >
                        {new Date(run.completed_at).toLocaleTimeString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
