import { Moon, RefreshCw, ShieldCheck, Sun } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import type { Theme } from "@/hooks/useTheme";
import { API_BASE_URL } from "@/lib/env";
import type { HealthResponse } from "@/types/api";

interface SettingsPageProps {
  theme: Theme;
  onSetTheme: (theme: Theme) => void;
  health: HealthResponse | null;
  healthLoading: boolean;
  healthError: string | null;
  onRefreshHealth: () => void;
}

function Row({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex flex-col gap-1 border-b border-[var(--border)] py-3 last:border-b-0 sm:flex-row sm:items-center sm:justify-between">
      <span className="text-xs text-[var(--text-muted)]">{label}</span>
      <span
        className={`text-xs font-medium text-[var(--text)] ${mono ? "font-mono tabular-nums" : ""}`}
      >
        {value}
      </span>
    </div>
  );
}

export function SettingsPage({
  theme,
  onSetTheme,
  health,
  healthLoading,
  healthError,
  onRefreshHealth,
}: SettingsPageProps) {
  return (
    <div className="mx-auto max-w-3xl space-y-6 p-4 lg:p-6">
      {/* Backend connection & health */}
      <Card className="p-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-[var(--text)]">Backend connection</h2>
              {health?.qdrant.ready ? (
                <Badge variant="success">Healthy</Badge>
              ) : health?.status === "degraded" ? (
                <Badge variant="warning">Degraded</Badge>
              ) : healthError ? (
                <Badge variant="danger">Unreachable</Badge>
              ) : null}
            </div>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Live status fetched from <span className="font-mono">GET /health</span>.
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={onRefreshHealth}
            disabled={healthLoading}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${healthLoading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>

        <div className="mt-4">
          <Row
            label="Configured API base URL"
            value={API_BASE_URL || "Relative (Vite dev proxy)"}
            mono
          />
          <Row
            label="Qdrant mode"
            value={health ? health.qdrant.mode : "—"}
            mono
          />
          <Row
            label="Qdrant collection"
            value={health ? health.qdrant.collection : "—"}
            mono
          />
          <Row
            label="Indexed vector points"
            value={health?.qdrant.points_count != null ? String(health.qdrant.points_count) : "—"}
            mono
          />
          {health?.qdrant.detail && (
            <Row label="Health detail" value={health.qdrant.detail} />
          )}
          {healthError && <Row label="Connection error" value={healthError} />}
        </div>
      </Card>

      {/* Safe model configuration */}
      <Card className="p-5">
        <h2 className="text-sm font-semibold text-[var(--text)]">Model configuration</h2>
        <p className="mt-0.5 text-xs text-[var(--text-muted)]">
          Read-only identifiers safely exposed by the backend. Secrets remain server-side only.
        </p>

        <div className="mt-4">
          <Row
            label="Chat model"
            value={health ? health.models.chat : "—"}
            mono
          />
          <Row
            label="Embedding model"
            value={health ? health.models.embedding : "—"}
            mono
          />
          <Row
            label="Embedding dimension"
            value={health ? String(health.models.embedding_dim) : "—"}
            mono
          />
        </div>

        <div className="mt-4 flex items-start gap-2.5 rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] px-3.5 py-2.5 text-xs text-[var(--text-secondary)]">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[var(--brand)]" />
          <p>
            Gemini and Qdrant API keys are never sent to the browser or bundled into frontend
            environment variables. Configure them exclusively in the backend environment.
          </p>
        </div>
      </Card>

      {/* Appearance */}
      <Card className="p-5">
        <h2 className="text-sm font-semibold text-[var(--text)]">Appearance</h2>
        <p className="mt-0.5 text-xs text-[var(--text-muted)]">
          Choose your workspace color theme (stored locally in this browser).
        </p>
        <div className="mt-4 flex items-center gap-2">
          <Button
            variant={theme === "light" ? "primary" : "secondary"}
            size="sm"
            onClick={() => onSetTheme("light")}
          >
            <Sun className="h-3.5 w-3.5" />
            Light
          </Button>
          <Button
            variant={theme === "dark" ? "primary" : "secondary"}
            size="sm"
            onClick={() => onSetTheme("dark")}
          >
            <Moon className="h-3.5 w-3.5" />
            Dark
          </Button>
        </div>
      </Card>

      {/* App info */}
      <Card className="p-5">
        <h2 className="text-sm font-semibold text-[var(--text)]">About PSYCHOBOS</h2>
        <div className="mt-3">
          <Row label="Application" value="PSYCHOBOS Document Intelligence Workspace" />
          <Row label="Frontend version" value="0.1.0" mono />
          <Row label="Architecture" value="React + Vite → FastAPI → RAG Package → LangChain → Qdrant + Gemini" />
          <Row label="Authentication" value="Not yet implemented (planned milestone)" />
        </div>
      </Card>
    </div>
  );
}
