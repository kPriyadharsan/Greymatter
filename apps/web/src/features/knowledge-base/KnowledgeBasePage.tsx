import { useState } from "react";
import { AlertCircle, BookOpen, RefreshCw, Search } from "lucide-react";
import { DocumentTable } from "@/components/documents/DocumentTable";
import { FileDropzone } from "@/components/documents/FileDropzone";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Spinner } from "@/components/ui/Spinner";
import { useAuth } from "@/contexts/AuthContext";
import { useDocuments } from "@/hooks/useDocuments";

interface KnowledgeBasePageProps {
  onMutated: () => void;
}

export function KnowledgeBasePage({ onMutated }: KnowledgeBasePageProps) {
  const { isAuthenticated, openSignInModal } = useAuth();
  const [tagFilter, setTagFilter] = useState("");
  const { documents, total, loading, error, refresh, remove } = useDocuments({
    limit: 100,
    tag: tagFilter.trim() || undefined,
    enabled: isAuthenticated,
  });

  const requireAuth = () => {
    if (!isAuthenticated) {
      openSignInModal();
      return false;
    }
    return true;
  };

  const handleUploaded = () => {
    void refresh();
    onMutated();
  };

  const handleDelete = async (docId: string) => {
    await remove(docId);
    onMutated();
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 lg:p-6">
      {/* Upload card */}
      <Card className="p-5">
        <div className="mb-4">
          <h2 className="text-sm font-semibold text-[var(--text)]">Upload &amp; index</h2>
          <p className="mt-0.5 text-xs text-[var(--text-muted)]">
            Files are validated, chunked, embedded with Gemini, and upserted synchronously into
            Zilliz Cloud.
          </p>
        </div>
        <FileDropzone onUploaded={handleUploaded} requireAuth={requireAuth} />
      </Card>

      {/* Indexed documents section */}
      <section className="space-y-3">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-[var(--text)]">
              Indexed documents{" "}
              {!loading && !error && (
                <span className="font-normal text-[var(--text-muted)] tabular-nums">({total})</span>
              )}
            </h2>
            <p className="text-xs text-[var(--text-muted)]">
              Document metadata is stored in PostgreSQL; vectors are indexed in Zilliz Cloud.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                type="text"
                value={tagFilter}
                onChange={(e) => setTagFilter(e.target.value)}
                placeholder="Filter by exact tag…"
                aria-label="Filter documents by tag"
                className="h-8 w-44 rounded-lg border border-[var(--border)] bg-[var(--surface)] pl-8 pr-2.5 text-xs text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--brand)] focus:outline-none sm:w-52"
              />
            </div>

            <Button
              variant="secondary"
              size="sm"
              onClick={() => void refresh()}
              disabled={loading}
              aria-label="Refresh document list"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
          </div>
        </div>

        {!isAuthenticated ? (
          <EmptyState
            icon={<BookOpen className="h-5 w-5" />}
            title="Sign in to access your documents"
            description="Your knowledge base is private to your Google account. Continue with Google to view, upload, or delete documents."
            action={
              <Button variant="primary" size="sm" onClick={openSignInModal}>
                Continue with Google
              </Button>
            }
          />
        ) : loading ? (
          <Card className="flex items-center justify-center gap-2 py-12 text-xs text-[var(--text-muted)]">
            <Spinner />
            Loading indexed documents…
          </Card>
        ) : error ? (
          <EmptyState
            icon={<AlertCircle className="h-5 w-5 text-[var(--danger)]" />}
            title="Failed to load knowledge base"
            description={error}
            action={
              <Button variant="secondary" size="sm" onClick={() => void refresh()}>
                Retry
              </Button>
            }
          />
        ) : documents.length === 0 ? (
          <EmptyState
            icon={<BookOpen className="h-5 w-5" />}
            title={tagFilter.trim() ? `No documents tagged "${tagFilter.trim()}"` : "Knowledge base is empty"}
            description={
              tagFilter.trim()
                ? "Clear the tag filter or upload a document with this tag."
                : "Drop a PDF, TXT, or Markdown file above to index your first document."
            }
            action={
              tagFilter.trim() ? (
                <Button variant="secondary" size="sm" onClick={() => setTagFilter("")}>
                  Clear filter
                </Button>
              ) : undefined
            }
          />
        ) : (
          <DocumentTable documents={documents} onDelete={handleDelete} />
        )}
      </section>
    </div>
  );
}
