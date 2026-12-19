import { useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  FileCode2,
  FileText,
  FileType,
  RefreshCw,
  Search,
  Upload,
  X,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { useAuth } from "@/contexts/AuthContext";
import { useDocuments } from "@/hooks/useDocuments";
import { formatRelativeDate } from "@/lib/format";
import type { DocumentSummary } from "@/types/api";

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
  const [updateModalOpen, setUpdateModalOpen] = useState(false);
  const [pickerQuery, setPickerQuery] = useState("");

  const { documents, loading, error, refresh } = useDocuments({
    limit: 6,
    sort: "recent_updated",
    enabled: isAuthenticated,
  });

  const allDocs = useDocuments({
    limit: 200,
    sort: "recent_updated",
    enabled: isAuthenticated && updateModalOpen,
  });

  // Defensive filter: ignore accidental empty placeholder entries if any.
  const visibleDocs = documents.filter(
    (doc) => Boolean(doc.filename?.trim()) && doc.file_type.toLowerCase() !== "svg",
  );

  const pickerDocs = allDocs.documents.filter((doc) => {
    if (doc.file_type.toLowerCase() === "svg") return false;
    const q = pickerQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      (doc.title || doc.filename).toLowerCase().includes(q) ||
      doc.filename.toLowerCase().includes(q)
    );
  });

  const handleOpenUpdate = () => {
    if (!isAuthenticated) {
      openSignInModal();
      return;
    }
    setPickerQuery("");
    setUpdateModalOpen(true);
  };

  const handleSelectDocToUpdate = (doc: DocumentSummary) => {
    setUpdateModalOpen(false);
    navigate(`/upload?mode=update&docId=${encodeURIComponent(doc.doc_id)}`);
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-12 sm:px-6 lg:px-8 lg:py-20">
      {/* Spacious Hero Section */}
      <section className="max-w-2xl">
        <h1 className="text-[40px] font-semibold leading-[1.08] tracking-[-0.03em] text-[var(--text)] sm:text-[56px]">
          Welcome to PSYCHOBOS
        </h1>
        <p className="mt-4 text-[16px] leading-relaxed text-[var(--text-secondary)]">
          Upload a PDF, TXT, or Markdown file, then ask questions and get clear answers based on
          your documents.
        </p>

        <div className="mt-8 flex flex-wrap items-center gap-3">
          <Button
            variant="primary"
            size="md"
            className="h-11 rounded-full bg-[var(--brand)] px-6 text-[14px] font-medium text-white shadow-xs transition-colors hover:bg-[var(--accent-hover)]"
            onClick={() => {
              if (!isAuthenticated) {
                openSignInModal();
                return;
              }
              navigate("/upload");
            }}
          >
            <Upload className="h-4 w-4" />
            Upload new
          </Button>
          <Button
            variant="secondary"
            size="md"
            className="h-11 rounded-full border-[var(--border)] bg-[var(--surface)] px-6 text-[14px] font-medium text-[var(--text)] transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--surface-hover)]"
            onClick={handleOpenUpdate}
          >
            <RefreshCw className="h-4 w-4" />
            Update document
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
                onClick={() => navigate("/upload")}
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
                        onClick={() => navigate("/knowledge-base")}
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

      {/* Update Document Selector Modal */}
      {updateModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Select a document to update"
        >
          <div
            className="fixed inset-0 bg-black/25 backdrop-blur-[1px]"
            onClick={() => setUpdateModalOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 w-full max-w-lg rounded-[22px] border border-[var(--border)] bg-[var(--surface)] p-6 shadow-xl">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h3 className="text-[18px] font-semibold tracking-tight text-[var(--text)]">
                  Update a document
                </h3>
                <p className="mt-1 text-[13px] text-[var(--text-secondary)]">
                  Choose an existing document from your library to replace with a newer file.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setUpdateModalOpen(false)}
                aria-label="Close"
                className="rounded-lg p-1.5 text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="relative mt-4">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                type="text"
                value={pickerQuery}
                onChange={(e) => setPickerQuery(e.target.value)}
                placeholder="Search your documents…"
                aria-label="Search documents"
                autoFocus
                className="h-10 w-full rounded-[12px] border border-[var(--border)] bg-[var(--surface-muted)] pl-9 pr-3 text-[14px] text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--brand)] focus:bg-[var(--surface)] focus:outline-none"
              />
            </div>

            <div className="mt-4 max-h-72 space-y-1.5 overflow-y-auto">
              {allDocs.loading ? (
                <div className="py-8 text-center text-[13px] text-[var(--text-secondary)]">
                  Loading your library…
                </div>
              ) : pickerDocs.length === 0 ? (
                <div className="py-8 text-center text-[13px] text-[var(--text-secondary)]">
                  No documents found. Upload a new document first.
                </div>
              ) : (
                pickerDocs.map((doc) => (
                  <button
                    key={doc.doc_id}
                    type="button"
                    onClick={() => handleSelectDocToUpdate(doc)}
                    className="flex w-full items-center justify-between gap-3 rounded-[12px] border border-transparent px-3.5 py-2.5 text-left transition-colors hover:border-[var(--border)] hover:bg-[var(--surface-hover)]"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <FileTypeIcon fileType={doc.file_type} />
                      <div className="min-w-0">
                        <p className="truncate text-[14px] font-medium text-[var(--text)]">
                          {doc.title || doc.filename}
                        </p>
                        <p className="truncate text-[12px] text-[var(--text-secondary)]">
                          {formatFileTypeLabel(doc.file_type)} · Updated{" "}
                          {formatRelativeDate(doc.ingested_at)}
                        </p>
                      </div>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
