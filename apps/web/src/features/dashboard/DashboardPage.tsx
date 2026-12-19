import {
  AlertCircle,
  ArrowRight,
  Database,
  FileText,
  Layers,
  MessageSquareText,
  Upload,
} from "lucide-react";
import { Link } from "react-router-dom";
import { DocumentTable } from "@/components/documents/DocumentTable";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Spinner } from "@/components/ui/Spinner";
import { useAuth } from "@/contexts/AuthContext";
import { useDocuments } from "@/hooks/useDocuments";
import type { HealthResponse } from "@/types/api";

interface DashboardPageProps {
  health: HealthResponse | null;
  healthLoading: boolean;
  healthError: string | null;
}

export function DashboardPage({ health, healthLoading, healthError }: DashboardPageProps) {
  const { isAuthenticated, openSignInModal } = useAuth();
  const { documents, total, loading, error, refresh } = useDocuments({
    limit: 5,
    enabled: isAuthenticated,
  });
  const pointsCount = isAuthenticated ? health?.vector_db.points_count : null;

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 lg:p-6">
      {/* Welcome / Quick action header */}
      <div className="flex flex-col gap-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold tracking-tight text-[var(--text)]">
              Welcome to PSYCHOBOS
            </h2>
            {health?.status === "ok" ? (
              <Badge variant="success">All Systems Ready</Badge>
            ) : healthError ? (
              <Badge variant="danger">API Offline</Badge>
            ) : health?.status === "degraded" ? (
              <Badge variant="warning">Degraded</Badge>
            ) : null}
          </div>
          <p className="max-w-xl text-xs leading-relaxed text-[var(--text-secondary)]">
            Index PDF, TXT, and Markdown documents into Zilliz Cloud and query them with grounded,
            cited Gemini responses.
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <Link to="/knowledge-base">
            <Button variant="primary" size="sm">
              <Upload className="h-3.5 w-3.5" />
              Upload documents
            </Button>
          </Link>
          <Link to="/assistant">
            <Button variant="secondary" size="sm">
              <MessageSquareText className="h-3.5 w-3.5" />
              Open assistant
            </Button>
          </Link>
        </div>
      </div>

      {/* Real backend metrics only */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card className="p-4">
          <div className="flex items-center justify-between text-[var(--text-muted)]">
            <span className="text-xs font-medium">Indexed documents</span>
            <FileText className="h-4 w-4" />
          </div>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-[var(--text)] tabular-nums">
            {!isAuthenticated ? "—" : loading ? "—" : error ? "—" : total}
          </p>
          <p className="mt-1 text-[11px] text-[var(--text-muted)]">
            {isAuthenticated ? "Source: PostgreSQL (My Library)" : "Sign in to view your library"}
          </p>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-[var(--text-muted)]">
            <span className="text-xs font-medium">Vector chunks</span>
            <Layers className="h-4 w-4" />
          </div>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-[var(--text)] tabular-nums">
            {healthLoading ? "—" : pointsCount != null ? pointsCount : "—"}
          </p>
          <p className="mt-1 text-[11px] text-[var(--text-muted)]">
            Source: GET /health (shared collection total)
          </p>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-[var(--text-muted)]">
            <span className="text-xs font-medium">Vector database</span>
            <Database className="h-4 w-4" />
          </div>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-[var(--text)]">
            {healthLoading ? "—" : health ? health.vector_db.provider : "Offline"}
          </p>
          <p className="mt-1 truncate text-[11px] text-[var(--text-muted)]">
            {health
              ? `Collection: ${health.vector_db.collection}`
              : healthError ?? "Awaiting backend response"}
          </p>
        </Card>
      </div>

      {/* Recent documents */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-[var(--text)]">Recent documents</h3>
          <Link
            to="/knowledge-base"
            className="inline-flex items-center gap-1 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text)]"
          >
            View all
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {!isAuthenticated ? (
          <EmptyState
            icon={<FileText className="h-5 w-5" />}
            title="Sign in to view your private workspace"
            description="Browse the interface freely. Continue with Google to upload documents and access your private knowledge base."
            action={
              <Button variant="primary" size="sm" onClick={openSignInModal}>
                Continue with Google
              </Button>
            }
          />
        ) : loading ? (
          <Card className="flex items-center justify-center gap-2 py-12 text-xs text-[var(--text-muted)]">
            <Spinner />
            Loading documents…
          </Card>
        ) : error ? (
          <EmptyState
            icon={<AlertCircle className="h-5 w-5 text-[var(--danger)]" />}
            title="Unable to load documents"
            description={error}
            action={
              <Button variant="secondary" size="sm" onClick={() => void refresh()}>
                Retry
              </Button>
            }
          />
        ) : documents.length === 0 ? (
          <EmptyState
            icon={<FileText className="h-5 w-5" />}
            title="No documents in My Library yet"
            description="Upload a PDF, TXT, or Markdown file to start building your private library."
            action={
              <Link to="/knowledge-base">
                <Button variant="primary" size="sm">
                  <Upload className="h-3.5 w-3.5" />
                  Go to My Library
                </Button>
              </Link>
            }
          />
        ) : (
          <DocumentTable documents={documents} compact />
        )}
      </section>
    </div>
  );
}
