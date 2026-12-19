import { useEffect, useState } from "react";
import { AlertCircle, BookOpen, MessageSquare, RefreshCw, Search, Upload } from "lucide-react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { BookCoverCard, BookCoverSkeleton } from "@/components/documents/BookCoverCard";
import { DocumentDetailDrawer } from "@/components/documents/DocumentDetailDrawer";
import { Button } from "@/components/ui/Button";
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
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { isAuthenticated, openSignInModal } = useAuth();
  const [searchQuery, setSearchQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState<string>("All");
  const [sortBy, setSortBy] = useState<LibrarySort>("recent_updated");
  const [selectedDoc, setSelectedDoc] = useState<DocumentSummary | null>(null);

  const requestedDocId = searchParams.get("doc") ?? "";

  // Filtered library view.
  const { documents, loading, error, refresh, remove } = useDocuments({
    limit: 100,
    search: searchQuery.trim() || undefined,
    category: categoryFilter,
    sort: sortBy,
    enabled: isAuthenticated,
  });

  // Unfiltered list to resolve deep links (?doc=...) and keep detail drawer synced.
  const allDocs = useDocuments({
    limit: 200,
    sort: "recent_updated",
    enabled: isAuthenticated,
  });

  const visibleDocs = documents.filter(
    (doc) => Boolean(doc.filename?.trim()) && doc.file_type.toLowerCase() !== "svg",
  );

  // Open drawer when navigated with ?doc=<docId>.
  useEffect(() => {
    if (!requestedDocId || allDocs.documents.length === 0) return;
    const match = allDocs.documents.find((d) => d.doc_id === requestedDocId);
    if (match) {
      setSelectedDoc(match);
    }
  }, [requestedDocId, allDocs.documents]);

  // Keep selected drawer synced after metadata edits or refreshes.
  useEffect(() => {
    if (!selectedDoc) return;
    const match = allDocs.documents.find((d) => d.doc_id === selectedDoc.doc_id);
    if (match && match !== selectedDoc) {
      setSelectedDoc(match);
    }
  }, [allDocs.documents, selectedDoc]);

  const refreshAll = () => {
    void refresh();
    void allDocs.refresh();
    onMutated();
  };

  const handleCloseDrawer = () => {
    setSelectedDoc(null);
    if (searchParams.has("doc")) {
      const next = new URLSearchParams(searchParams);
      next.delete("doc");
      setSearchParams(next, { replace: true });
    }
  };

  const handleDelete = async (docId: string) => {
    await remove(docId);
    void allDocs.refresh();
    handleCloseDrawer();
    onMutated();
  };

  const handleMetadataUpdated = (updated: DocumentSummary) => {
    setSelectedDoc(updated);
    refreshAll();
  };

  const handleAskAboutDoc = (doc: DocumentSummary) => {
    navigate(`/assistant?docId=${encodeURIComponent(doc.doc_id)}`);
  };

  const handleRequestVersionUpdate = (doc: DocumentSummary) => {
    navigate(`/upload?mode=update&docId=${encodeURIComponent(doc.doc_id)}`);
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6 lg:px-8 lg:py-10">
      {/* Page Header — zero embedded upload form */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-[30px] font-semibold tracking-tight text-[var(--text)] sm:text-[36px]">
            My Library{" "}
            {isAuthenticated && !loading && !error && (
              <span className="text-[20px] font-normal text-[var(--text-muted)] tabular-nums">
                ({visibleDocs.length})
              </span>
            )}
          </h1>
          <p className="mt-1.5 text-[15px] text-[var(--text-secondary)]">
            All your uploaded documents, organized in one place.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {isAuthenticated && visibleDocs.length > 0 && (
            <Button
              variant="secondary"
              size="sm"
              className="rounded-full border-[var(--ai-accent)]/30 bg-[var(--ai-soft)] px-4 text-[var(--ai-accent)] hover:border-[var(--ai-accent)]/60 hover:bg-[var(--ai-soft)]"
              onClick={() => navigate("/assistant")}
            >
              <MessageSquare className="h-3.5 w-3.5" />
              Ask anything about your documents
            </Button>
          )}
          <Link to="/upload?mode=new">
            <Button
              variant="primary"
              size="sm"
              className="rounded-full bg-[var(--brand)] px-4 text-white hover:bg-[var(--accent-hover)]"
            >
              <Upload className="h-3.5 w-3.5" />
              Upload new
            </Button>
          </Link>
        </div>
      </div>

      {/* Search, Sort & Category Filters */}
      {isAuthenticated && (
        <div className="space-y-3 border-b border-[var(--border)] pb-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1.5">
              {FILTER_CATEGORIES.map((cat) => {
                const active = categoryFilter === cat;
                return (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setCategoryFilter(cat)}
                    className={cn(
                      "rounded-full border px-3 py-1 text-[12px] font-medium transition-colors",
                      active
                        ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)]"
                        : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text)]",
                    )}
                  >
                    {cat}
                  </button>
                );
              })}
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
                  className="h-8 w-44 rounded-full border border-[var(--border)] bg-[var(--surface)] pl-8 pr-3 text-[13px] text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--brand)] focus:outline-none sm:w-52"
                />
              </div>

              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as LibrarySort)}
                aria-label="Sort library"
                className="h-8 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 text-[13px] text-[var(--text)] focus:border-[var(--brand)] focus:outline-none"
              >
                <option value="recent_updated">Recently updated</option>
                <option value="recent_added">Recently added</option>
                <option value="title">Title (A–Z)</option>
              </select>

              <Button
                variant="secondary"
                size="sm"
                className="h-8 rounded-full"
                onClick={refreshAll}
                disabled={loading}
                aria-label="Refresh library"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Library Grid */}
      {!isAuthenticated ? (
        <EmptyState
          icon={<BookOpen className="h-5 w-5" />}
          title="Sign in to access your private library"
          description="Continue with Google to view, organize, update, or remove your uploaded documents."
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
        <div className="grid grid-cols-2 gap-5 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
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
          icon={<BookOpen className="h-5 w-5 text-[var(--brand)]" />}
          title={
            searchQuery.trim() || categoryFilter !== "All"
              ? "No matching documents found"
              : "Your library is waiting for its first document."
          }
          description={
            searchQuery.trim() || categoryFilter !== "All"
              ? "Try clearing your search query or category filter."
              : "Upload a document to start building your personal knowledge library."
          }
          action={
            searchQuery.trim() || categoryFilter !== "All" ? (
              <Button
                variant="secondary"
                size="sm"
                className="rounded-full px-5"
                onClick={() => {
                  setSearchQuery("");
                  setCategoryFilter("All");
                }}
              >
                Clear filters
              </Button>
            ) : (
              <Button
                variant="primary"
                size="sm"
                className="rounded-full bg-[var(--brand)] px-5 text-white hover:bg-[var(--accent-hover)]"
                onClick={() => navigate("/upload?mode=new")}
              >
                <Upload className="h-3.5 w-3.5" />
                Upload document
              </Button>
            )
          }
        />
      ) : (
        <div className="grid grid-cols-2 gap-x-5 gap-y-7 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
          {visibleDocs.map((doc) => (
            <BookCoverCard
              key={doc.doc_id}
              document={doc}
              onSelect={setSelectedDoc}
              onAskAbout={handleAskAboutDoc}
            />
          ))}
        </div>
      )}

      {selectedDoc && (
        <DocumentDetailDrawer
          document={selectedDoc}
          onClose={handleCloseDrawer}
          onUpdated={handleMetadataUpdated}
          onDeleted={handleDelete}
          onRequestVersionUpdate={handleRequestVersionUpdate}
          onAskAbout={handleAskAboutDoc}
        />
      )}
    </div>
  );
}
