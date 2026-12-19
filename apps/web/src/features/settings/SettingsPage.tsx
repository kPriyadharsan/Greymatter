import { useCallback, useEffect, useState } from "react";
import { HardDrive, Moon, RefreshCw, ShieldCheck, Sun } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { useAuth } from "@/contexts/AuthContext";
import type { Theme } from "@/hooks/useTheme";
import { API_BASE_URL } from "@/lib/env";
import { formatBytes } from "@/lib/format";
import { ApiError, fetchStorageSummary } from "@/services/api";
import type { HealthResponse, StorageSummary } from "@/types/api";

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
  const { isAuthenticated, openSignInModal } = useAuth();
  const [storage, setStorage] = useState<StorageSummary | null>(null);
  const [storageLoading, setStorageLoading] = useState(false);
  const [storageError, setStorageError] = useState<string | null>(null);

  const loadStorage = useCallback(
    async (signal?: AbortSignal) => {
      if (!isAuthenticated) {
        setStorage(null);
        setStorageError(null);
        return;
      }
      setStorageLoading(true);
      setStorageError(null);
      try {
        const res = await fetchStorageSummary(signal);
        setStorage(res);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setStorageError(err instanceof ApiError ? err.message : "Failed to load storage estimates.");
      } finally {
        setStorageLoading(false);
      }
    },
    [isAuthenticated],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadStorage(controller.signal);
    return () => controller.abort();
  }, [loadStorage]);

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-4 lg:p-6">
      {/* My Storage (per-user estimates only) */}
      <Card className="p-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <HardDrive className="h-4 w-4 text-[var(--brand)]" />
              <h2 className="text-sm font-semibold text-[var(--text)]">My Storage</h2>
              <Badge variant="neutral">Estimates</Badge>
            </div>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Estimated indexed footprint for your private library only. Original PDFs are not
              archived in PostgreSQL or Zilliz Cloud.
            </p>
          </div>
          {isAuthenticated && (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void loadStorage()}
              disabled={storageLoading}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${storageLoading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
          )}
        </div>

        {!isAuthenticated ? (
          <div className="mt-4 flex flex-col items-start justify-between gap-3 rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-3.5 sm:flex-row sm:items-center">
            <p className="text-xs text-[var(--text-secondary)]">
              Sign in with Google to view your private library storage estimates.
            </p>
            <Button variant="primary" size="sm" onClick={openSignInModal}>
              Continue with Google
            </Button>
          </div>
        ) : storageError ? (
          <p className="mt-4 text-xs text-[var(--danger)]">{storageError}</p>
        ) : storage ? (
          <div className="mt-4">
            <Row
              label="Documents in My Library"
              value={String(storage.documents_count)}
              mono
            />
            <Row
              label="Active versions"
              value={String(storage.active_versions_count)}
              mono
            />
            <Row
              label="Active indexed chunks"
              value={String(storage.active_chunks_count)}
              mono
            />
            <Row
              label="Estimated indexed text size"
              value={formatBytes(storage.estimated_text_bytes)}
              mono
            />
            <Row
              label={`Estimated embedding payload (${storage.embedding_dim}-dim float32)`}
              value={formatBytes(storage.estimated_embedding_bytes)}
              mono
            />
            <Row
              label="Estimated combined indexed payload"
              value={formatBytes(storage.estimated_total_bytes)}
              mono
            />
            <Row
              label="Previous (superseded) version metadata records"
              value={String(storage.previous_versions_count)}
              mono
            />
            {storage.failed_versions_count > 0 && (
              <Row
                label="Failed version attempts"
                value={String(storage.failed_versions_count)}
                mono
              />
            )}
          </div>
        ) : (
          <p className="mt-4 text-xs text-[var(--text-muted)]">Loading storage estimates…</p>
        )}
      </Card>

      {/* Backend connection & health */}
      <Card className="p-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-[var(--text)]">Backend connection</h2>
              {health?.status === "ok" ? (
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
            label="Vector Database"
            value={health ? health.vector_db.provider : "Zilliz Cloud"}
          />
          <Row
            label="Active collection"
            value={health ? health.vector_db.collection : "—"}
            mono
          />
          <Row
            label="Collection vector dimension"
            value={health?.vector_db.vector_dim != null ? String(health.vector_db.vector_dim) : "—"}
            mono
          />
          <Row
            label="Indexed vectors"
            value={
              health?.vector_db.points_count != null ? String(health.vector_db.points_count) : "—"
            }
            mono
          />
          {health?.vector_db.detail && (
            <Row label="Health detail" value={health.vector_db.detail} />
          )}
          {healthError && <Row label="Connection error" value={healthError} />}
        </div>
      </Card>

      {/* Neon PostgreSQL */}
      <Card className="p-5">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-[var(--text)]">Neon PostgreSQL</h2>
          {health?.database.ready && health.database.migrations_ready ? (
            <Badge variant="success">Ready</Badge>
          ) : health?.database.ready ? (
            <Badge variant="warning">Migrations Needed</Badge>
          ) : (
            <Badge variant="danger">Unavailable</Badge>
          )}
        </div>
        <p className="mt-0.5 text-xs text-[var(--text-muted)]">
          Relational source of truth for document metadata, versions, quota budgets, and
          conversations.
        </p>
        <div className="mt-4">
          <Row label="Database type" value={health?.database.provider ?? "PostgreSQL"} />
          <Row
            label="Connection status"
            value={health?.database.ready ? "Connected" : "Disconnected"}
          />
          <Row
            label="Schema migrations"
            value={
              health ? (health.database.migrations_ready ? "Up to date" : "Pending") : "—"
            }
          />
          <Row
            label="Server version"
            value={health?.database.server_version ?? "—"}
            mono
          />
          {health?.database.detail && <Row label="Detail" value={health.database.detail} />}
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
            label="Gemini credentials"
            value={health ? (health.gemini_configured ? "Configured" : "Not configured") : "—"}
          />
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
            Gemini, Zilliz Cloud, and PostgreSQL credentials are never sent to the browser or
            bundled into frontend environment variables. Configure them exclusively in the backend
            environment.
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
          <Row
            label="Architecture"
            value="React + Vite → FastAPI → RAG Package → LangChain → Zilliz Cloud + Gemini + Neon PostgreSQL"
          />
          <Row
            label="Authentication"
            value="Google OAuth only (openid, email, profile) — opaque server sessions"
          />
        </div>
      </Card>
    </div>
  );
}
