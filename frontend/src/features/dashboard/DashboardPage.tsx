import {
  AlertCircle,
  ArrowRight,
  FileCode2,
  FileText,
  FileType,
  MessageSquare,
  RefreshCw,
  Upload,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { useAuth } from "@/contexts/AuthContext";
import { useChat } from "@/contexts/ChatContext";
import { useDocuments } from "@/hooks/useDocuments";
import { formatRelativeDate } from "@/lib/format";

function FileTypeIcon({ fileType }: { fileType: string }) {
  const normalized = fileType.toLowerCase();
  if (normalized === "pdf") {
    return <FileText className="h-4 w-4 shrink-0 text-[var(--brand)]" strokeWidth={1.75} />;
  }
  if (normalized === "md" || normalized === "markdown") {
    return <FileCode2 className="h-4 w-4 shrink-0 text-[var(--ai-accent)]" strokeWidth={1.75} />;
  }
  return <FileType className="h-4 w-4 shrink-0 text-[var(--text-secondary)]" strokeWidth={1.75} />;
}

function formatFileTypeLabel(fileType: string): string {
  const lower = fileType.toLowerCase();
  if (lower === "md" || lower === "markdown") return "MD";
  return lower.toUpperCase();
}

export function DashboardPage() {
  const navigate = useNavigate();
  const { isAuthenticated, openSignInModal } = useAuth();
  const { startNewConversation, setSelectedDocIds, eligibleDocCount } = useChat();

  const { documents, loading, error, refresh } = useDocuments({
    limit: 6,
    sort: "recent_updated",
    enabled: isAuthenticated,
  });

  // Defensive filter: ignore accidental empty placeholder entries if any.
  const visibleDocs = documents.filter(
    (doc) => Boolean(doc.filename?.trim()) && doc.file_type.toLowerCase() !== "svg",
  );

  const navigateAuthenticated = (path: string) => {
    if (!isAuthenticated) {
      openSignInModal();
      return;
    }
    navigate(path);
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-14 sm:px-6 lg:px-8 lg:py-20">
      {/* Centered Welcome Hero */}
      <section className="mx-auto max-w-2xl text-center">
        <h1 className="text-[36px] font-semibold leading-[1.1] tracking-[-0.03em] text-[var(--text)] sm:text-[48px]">
          Welcome to Grey Matter
        </h1>
        <p className="mx-auto mt-4 max-w-xl text-[15px] leading-relaxed text-[var(--text-secondary)] sm:text-[16px]">
          Upload a PDF, TXT, or Markdown file, then ask questions and get clear answers based on
          your documents.
        </p>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Button
            variant="primary"
            size="md"
            className="h-11 rounded-full bg-[var(--brand)] px-6 text-[14px] font-medium text-white shadow-xs transition-colors hover:bg-[var(--accent-hover)]"
            onClick={() => navigateAuthenticated("/upload?mode=new")}
          >
            <Upload className="h-4 w-4" />
            Upload new
          </Button>
          <Button
            variant="secondary"
            size="md"
            className="h-11 rounded-full border-[var(--border)] bg-[var(--surface)] px-6 text-[14px] font-medium text-[var(--text)] transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--surface-hover)]"
            onClick={() => navigateAuthenticated("/upload?mode=update")}
          >
            <RefreshCw className="h-4 w-4" />
            Update existing
          </Button>
          <Button
            variant="secondary"
            size="md"
            className="h-11 rounded-full border-[var(--ai-accent)]/30 bg-[var(--ai-soft)] px-6 text-[14px] font-medium text-[var(--ai-accent)] transition-colors hover:border-[var(--ai-accent)]/60 hover:bg-[var(--ai-soft)]"
            onClick={() => {
              if (!isAuthenticated) {
                openSignInModal();
                return;
              }
              if (eligibleDocCount === 0) {
                navigate("/upload?mode=new");
                return;
              }
              setSelectedDocIds([]);
              startNewConversation();
              navigate("/assistant");
            }}
          >
            <MessageSquare className="h-4 w-4" />
            Ask anything
          </Button>
        </div>
      </section>

      {/* Recent Documents Section */}
      <section className="mt-16 lg:mt-20">
        <div className="mb-4 flex items-center justify-between gap-4">
          <h2 className="text-[20px] font-semibold tracking-tight text-[var(--text)] sm:text-[24px]">
            Recent documents
          </h2>
          <Link
            to="/knowledge-base"
            className="inline-flex items-center gap-1 text-[13px] font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text)]"
          >
            View all
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {!isAuthenticated ? (
          <EmptyState
            icon={<FileText className="h-5 w-5" />}
            title="Your library is waiting for its first document."
            description="Sign in with Google to upload a document and build your personal knowledge library."
            action={
              <Button
                variant="primary"
                size="sm"
                className="rounded-full bg-[var(--brand)] px-5 text-white hover:bg-[var(--accent-hover)]"
                onClick={openSignInModal}
              >
                Continue with Google
              </Button>
            }
          />
        ) : loading ? (
          <div className="overflow-hidden rounded-[16px] border border-[var(--border)] bg-[var(--surface)]">
            <div className="divide-y divide-[var(--row-divider)]">
              {Array.from({ length: 3 }).map((_, idx) => (
                <div key={idx} className="flex items-center justify-between px-5 py-4">
                  <div className="h-4 w-1/2 animate-pulse rounded bg-[var(--surface-hover)]" />
                  <div className="h-4 w-20 animate-pulse rounded bg-[var(--surface-hover)]" />
                </div>
              ))}
            </div>
          </div>
        ) : error ? (
          <EmptyState
            icon={<AlertCircle className="h-5 w-5 text-[var(--danger)]" />}
            title="Unable to load your documents"
            description={error}
            action={
              <Button
                variant="secondary"
                size="sm"
                className="rounded-full px-5"
                onClick={() => void refresh()}
              >
                Retry
              </Button>
            }
          />
        ) : visibleDocs.length === 0 ? (
          <EmptyState
            icon={<FileText className="h-5 w-5 text-[var(--brand)]" />}
            title="Your library is waiting for its first document."
            description="Upload a document to start building your personal knowledge library."
            action={
              <Button
                variant="primary"
                size="sm"
                className="rounded-full bg-[var(--brand)] px-5 text-white hover:bg-[var(--accent-hover)]"
                onClick={() => navigate("/upload?mode=new")}
              >
                <Upload className="h-3.5 w-3.5" />
                Upload document
              </Button>
            }
          />
        ) : (
          <div className="overflow-hidden rounded-[16px] border border-[var(--border)] bg-[var(--surface)]">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-[var(--border)] text-[12px] font-medium text-[var(--text-secondary)]">
                    <th className="px-5 py-3 font-medium">Document</th>
                    <th className="px-4 py-3 font-medium">Type</th>
                    <th className="px-4 py-3 text-right font-medium">Chunks</th>
                    <th className="px-5 py-3 text-right font-medium">Indexed</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--row-divider)] text-[14px]">
                  {visibleDocs.map((doc) => {
                    const displayName = doc.filename || doc.title;
                    return (
                      <tr
                        key={doc.doc_id}
                        onClick={() =>
                          navigate(`/knowledge-base?doc=${encodeURIComponent(doc.doc_id)}`)
                        }
                        className="cursor-pointer transition-colors duration-150 hover:bg-[var(--surface-hover)]/60"
                      >
                        <td className="max-w-[380px] px-5 py-3.5">
                          <div className="flex items-center gap-3">
                            <FileTypeIcon fileType={doc.file_type} />
                            <span
                              className="truncate font-medium text-[var(--text)]"
                              title={displayName}
                            >
                              {displayName}
                            </span>
                          </div>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-[13px] text-[var(--text-secondary)]">
                          {formatFileTypeLabel(doc.file_type)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-right text-[13px] text-[var(--text-secondary)] tabular-nums">
                          {doc.chunk_count}
                        </td>
                        <td className="whitespace-nowrap px-5 py-3.5 text-right text-[13px] text-[var(--text-secondary)] tabular-nums">
                          {formatRelativeDate(doc.ingested_at)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
