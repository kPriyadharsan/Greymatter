import { useEffect, useState } from "react";
import { AlertCircle, BookOpen, RefreshCw, Search } from "lucide-react";
import { BookCoverCard, BookCoverSkeleton } from "@/components/documents/BookCoverCard";
import { DocumentDetailDrawer } from "@/components/documents/DocumentDetailDrawer";
import {
  UploadDocumentPanel,
  type UploadMode,
} from "@/components/documents/UploadDocumentPanel";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { useAuth } from "@/contexts/AuthContext";
import { useDocuments } from "@/hooks/useDocuments";
import { cn } from "@/lib/format";
import {
  DOCUMENT_CATEGORIES,
  type DocumentSummary,
  type LibrarySort,
} from "@/types/api";

interface KnowledgeBasePageProps {
  onMutated: () => void;
}

const FILTER_CATEGORIES = ["All", ...DOCUMENT_CATEGORIES] as const;

export function KnowledgeBasePage({ onMutated }: KnowledgeBasePageProps) {
  const { isAuthenticated, openSignInModal } = useAuth();
  const [searchQuery, setSearchQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState<string>("All");
  const [sortBy, setSortBy] = useState<LibrarySort>("recent_updated");

  const [selectedDoc, setSelectedDoc] = useState<DocumentSummary | null>(null);
  const [uploadMode, setUploadMode] = useState<UploadMode>("new");
  const [updateTargetDoc, setUpdateTargetDoc] = useState<DocumentSummary | null>(null);

  // Filtered bookshelf view.
  const { documents, total, loading, error, refresh, remove } = useDocuments({
    limit: 100,
    search: searchQuery.trim() || undefined,
    category: categoryFilter,
    sort: sortBy,
    enabled: isAuthenticated,
  });

  // Unfiltered list for the "Update Existing Document" picker so docs are always selectable.
  const allDocs = useDocuments({
    limit: 200,
    sort: "recent_updated",
    enabled: isAuthenticated,
  });

  // Keep selected drawer synced if documents refresh.
  useEffect(() => {
    if (!selectedDoc) return;
    const match = allDocs.documents.find((d) => d.doc_id === selectedDoc.doc_id);
    if (match) setSelectedDoc(match);
  }, [allDocs.documents, selectedDoc]);

  const requireAuth = () => {
    if (!isAuthenticated) {
      openSignInModal();
      return false;
    }
    return true;
  };

  const refreshAll = () => {
    void refresh();
    void allDocs.refresh();
    onMutated();
  };

  const handleUploaded = () => {
    setUpdateTargetDoc(null);
    refreshAll();
  };

  const handleDelete = async (docId: string) => {
    await remove(docId);
    void allDocs.refresh();
    setSelectedDoc((prev) => (prev?.doc_id === docId ? null : prev));
    onMutated();
  };

  const handleMetadataUpdated = (updated: DocumentSummary) => {
    setSelectedDoc(updated);
    refreshAll();
  };

  const handleRequestVersionUpdate = (doc: DocumentSummary) => {
    setUploadMode("update");
    setUpdateTargetDoc(doc);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 lg:p-6">
      {/* Upload / Update panel */}
      <Card className="p-5">
        <div className="mb-4">
          <h2 className="text-sm font-semibold text-[var(--text)]">Add or update a document</h2>
          <p className="mt-0.5 text-xs text-[var(--text-muted)]">
            Create a new library entry or upload a revised file version for an existing document
            without losing its ID or history.
          </p>
        </div>
        <UploadDocumentPanel
          documents={allDocs.documents}
          initialMode={uploadMode}
          initialTargetDoc={updateTargetDoc}
          onUploaded={handleUploaded}
          requireAuth={requireAuth}
        />
      </Card>

      {/* My Library Bookshelf */}
      <section className="space-y-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-[28px] font-semibold tracking-tight text-[var(--text)] sm:text-[32px]">
              My Library{" "}
              {!loading && !error && (
                <span className="text-[20px] font-normal text-[var(--text-muted)] tabular-nums">
                  ({total})
                </span>
              )}
            </h2>
            <p className="mt-1 text-[14px] text-[var(--text-secondary)]">
              All your uploaded documents, organized in one place.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search title or author…"
                aria-label="Search library"
                className="h-8 w-44 rounded-lg border border-[var(--border)] bg-[var(--surface)] pl-8 pr-2.5 text-xs text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--brand)] focus:outline-none sm:w-52"
              />
            </div>

            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as LibrarySort)}
              aria-label="Sort library"
              className="h-8 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 text-xs text-[var(--text)] focus:border-[var(--brand)] focus:outline-none"
            >
              <option value="recent_updated">Recently updated</option>
              <option value="recent_added">Recently added</option>
              <option value="title">Title (A–Z)</option>
            </select>

            <Button
              variant="secondary"
              size="sm"
              onClick={refreshAll}
              disabled={loading}
              aria-label="Refresh library"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
          </div>
        </div>

        {/* Category filter chips */}
        {isAuthenticated && (
          <div className="flex flex-wrap items-center gap-1.5">
            {FILTER_CATEGORIES.map((cat) => {
              const active = categoryFilter === cat;
              return (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setCategoryFilter(cat)}
                  className={cn(
                    "rounded-md border px-2.5 py-1 text-xs font-medium transition-colors",
                    active
                      ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)]"
                      : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]",
                  )}
                >
                  {cat}
                </button>
              );
            })}
          </div>
        )}

        {!isAuthenticated ? (
          <EmptyState
            icon={<BookOpen className="h-5 w-5" />}
            title="Sign in to access your private library"
            description="Every Google account has an isolated bookshelf and vector store scope. Continue with Google to view, upload, update, or delete documents."
            action={
              <Button variant="primary" size="sm" onClick={openSignInModal}>
                Continue with Google
              </Button>
            }
          />
        ) : loading ? (
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
            {Array.from({ length: 5 }).map((_, idx) => (
              <BookCoverSkeleton key={idx} />
            ))}
          </div>
        ) : error ? (
          <EmptyState
            icon={<AlertCircle className="h-5 w-5 text-[var(--danger)]" />}
            title="Failed to load My Library"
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
            title={
              searchQuery.trim() || categoryFilter !== "All"
                ? "No matching documents found"
                : "Your bookshelf is empty"
            }
            description={
              searchQuery.trim() || categoryFilter !== "All"
                ? "Try clearing your search query or category filter."
                : "Upload a PDF, TXT, or Markdown file above to add your first document."
            }
            action={
              searchQuery.trim() || categoryFilter !== "All" ? (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setSearchQuery("");
                    setCategoryFilter("All");
                  }}
                >
                  Clear filters
                </Button>
              ) : undefined
            }
          />
        ) : (
          <div className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
            {documents.map((doc) => (
              <BookCoverCard key={doc.doc_id} document={doc} onSelect={setSelectedDoc} />
            ))}
          </div>
        )}
      </section>

      {selectedDoc && (
        <DocumentDetailDrawer
          document={selectedDoc}
          onClose={() => setSelectedDoc(null)}
          onUpdated={handleMetadataUpdated}
          onDeleted={handleDelete}
          onRequestVersionUpdate={handleRequestVersionUpdate}
        />
      )}
    </div>
  );
}
