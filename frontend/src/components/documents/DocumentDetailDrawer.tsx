import { useEffect, useState, type FormEvent } from "react";
import {
  AlertCircle,
  Check,
  Clock,
  FileUp,
  Info,
  MessageSquare,
  Save,
  Trash2,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { formatBytes, formatDateTime } from "@/lib/format";
import {
  ApiError,
  listDocumentVersions,
  updateDocumentMetadata,
} from "@/services/api";
import {
  DOCUMENT_CATEGORIES,
  type DocumentCategory,
  type DocumentSummary,
  type DocumentVersionSummary,
} from "@/types/api";

interface DocumentDetailDrawerProps {
  document: DocumentSummary;
  onClose: () => void;
  onUpdated: (updated: DocumentSummary) => void;
  onDeleted: (docId: string) => Promise<void>;
  onRequestVersionUpdate: (doc: DocumentSummary) => void;
  onAskAbout?: (doc: DocumentSummary) => void;
}

export function DocumentDetailDrawer({
  document: doc,
  onClose,
  onUpdated,
  onDeleted,
  onRequestVersionUpdate,
  onAskAbout,
}: DocumentDetailDrawerProps) {
  const [title, setTitle] = useState(doc.title || doc.filename);
  const [author, setAuthor] = useState(doc.author ?? "");
  const [subtitle, setSubtitle] = useState(doc.subtitle ?? "");
  const [category, setCategory] = useState<DocumentCategory>(
    DOCUMENT_CATEGORIES.includes(doc.category as DocumentCategory)
      ? (doc.category as DocumentCategory)
      : "Other",
  );
  const [publicationYear, setPublicationYear] = useState(
    doc.publication_year != null ? String(doc.publication_year) : "",
  );
  const [description, setDescription] = useState(doc.description ?? "");
  const [tagsInput, setTagsInput] = useState((doc.tags ?? []).join(", "));

  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const [versions, setVersions] = useState<DocumentVersionSummary[]>([]);
  const [versionsLoading, setVersionsLoading] = useState(true);
  const [versionsError, setVersionsError] = useState<string | null>(null);

  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setVersionsLoading(true);
    setVersionsError(null);
    listDocumentVersions(doc.doc_id, controller.signal)
      .then((res) => setVersions(res.items))
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setVersionsError(err instanceof ApiError ? err.message : "Failed to load version history.");
      })
      .finally(() => setVersionsLoading(false));
    return () => controller.abort();
  }, [doc.doc_id, doc.active_version_id]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const handleSaveMetadata = async (e: FormEvent) => {
    e.preventDefault();
    setSaveError(null);
    setSaveMessage(null);
    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setSaveError("Title is required.");
      return;
    }

    let parsedYear: number | null = null;
    if (publicationYear.trim()) {
      const y = Number(publicationYear.trim());
      if (!Number.isInteger(y) || y < 1000 || y > 2200) {
        setSaveError("Publication year must be an integer between 1000 and 2200.");
        return;
      }
      parsedYear = y;
    }

    setSaving(true);
    try {
      const updated = await updateDocumentMetadata(doc.doc_id, {
        title: trimmedTitle,
        author: author.trim() || null,
        subtitle: subtitle.trim() || null,
        category,
        publication_year: parsedYear,
        description: description.trim() || null,
        tags: tagsInput
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      });
      setSaveMessage("Metadata saved (no re-embedding required).");
      onUpdated(updated);
    } catch (err) {
      setSaveError(err instanceof ApiError ? err.message : "Failed to save metadata.");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    setDeleting(true);
    setDeleteError(null);
    try {
      await onDeleted(doc.doc_id);
      onClose();
    } catch (err) {
      setDeleteError(err instanceof ApiError ? err.message : "Failed to delete document.");
      setDeleting(false);
    }
  };

  const inputClass =
    "h-8 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 text-xs text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--brand)] focus:outline-none";

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label={`Details for ${doc.title || doc.filename}`}
    >
      <div className="fixed inset-0 bg-black/40" onClick={onClose} aria-hidden="true" />
      <div className="relative z-10 flex h-full w-full max-w-lg flex-col border-l border-[var(--border)] bg-[var(--surface)] shadow-xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-[var(--border)] px-5 py-4">
          <div className="min-w-0">
            <h2 className="truncate text-sm font-semibold text-[var(--text)]">
              {doc.title || doc.filename}
            </h2>
            <p className="mt-0.5 truncate text-[12px] text-[var(--text-secondary)]">
              {doc.filename}
            </p>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close details">
            <X className="h-4 w-4" />
          </Button>
        </div>

        {/* Scrollable body */}
        <div className="flex-1 space-y-6 overflow-y-auto px-5 py-4">
          {/* Quick stats & non-archival note */}
          <div className="space-y-3">
            <div className="grid grid-cols-3 gap-2">
              <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-2.5">
                <p className="text-[10px] uppercase tracking-wide text-[var(--text-muted)]">Chunks</p>
                <p className="mt-0.5 text-sm font-semibold text-[var(--text)] tabular-nums">
                  {doc.chunk_count}
                </p>
              </div>
              <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-2.5">
                <p className="text-[10px] uppercase tracking-wide text-[var(--text-muted)]">Pages</p>
                <p className="mt-0.5 text-sm font-semibold text-[var(--text)] tabular-nums">
                  {doc.page_count ?? "—"}
                </p>
              </div>
              <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-2.5">
                <p className="text-[10px] uppercase tracking-wide text-[var(--text-muted)]">
                  Versions
                </p>
                <p className="mt-0.5 text-sm font-semibold text-[var(--text)] tabular-nums">
                  {versions.length || doc.version_count || 1}
                </p>
              </div>
            </div>

            <div className="flex items-start gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] px-3 py-2 text-[11px] text-[var(--text-secondary)]">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--brand)]" />
              <p>
                Original uploaded PDF/text files are not archived or downloadable. To revise or
                reprocess this document, upload a new file version.
              </p>
            </div>

            {doc.last_error && (
              <div className="flex items-start gap-2 rounded-lg border border-[var(--danger)]/30 bg-[var(--danger-soft)] px-3 py-2 text-[11px] text-[var(--danger)]">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <p>Last ingestion error: {doc.last_error}</p>
              </div>
            )}

            <div className="flex flex-col gap-2 sm:flex-row">
              {onAskAbout && (doc.status === "indexed" || !doc.status) && (
                <Button
                  variant="primary"
                  size="sm"
                  className="flex-1 rounded-full bg-[var(--ai-accent)] text-white hover:bg-[var(--ai-accent)]/90"
                  onClick={() => {
                    onClose();
                    onAskAbout(doc);
                  }}
                >
                  <MessageSquare className="h-3.5 w-3.5" />
                  Ask about this document
                </Button>
              )}
              <Button
                variant="secondary"
                size="sm"
                className="flex-1 rounded-full"
                onClick={() => {
                  onClose();
                  onRequestVersionUpdate(doc);
                }}
              >
                <FileUp className="h-3.5 w-3.5" />
                Update document
              </Button>
            </div>
          </div>

          {/* Metadata Edit Form (independent of reprocessing) */}
          <form onSubmit={handleSaveMetadata} className="space-y-3 border-t border-[var(--border)] pt-5">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
              Library metadata
            </h3>

            <div>
              <label htmlFor="edit-title" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
                Title *
              </label>
              <input
                id="edit-title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                className={inputClass}
              />
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="edit-author" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
                  Author
                </label>
                <input
                  id="edit-author"
                  type="text"
                  value={author}
                  onChange={(e) => setAuthor(e.target.value)}
                  placeholder="Optional"
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="edit-category" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
                  Category
                </label>
                <select
                  id="edit-category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value as DocumentCategory)}
                  className={inputClass}
                >
                  {DOCUMENT_CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="edit-subtitle" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
                  Subtitle
                </label>
                <input
                  id="edit-subtitle"
                  type="text"
                  value={subtitle}
                  onChange={(e) => setSubtitle(e.target.value)}
                  placeholder="Optional"
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="edit-year" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
                  Publication year
                </label>
                <input
                  id="edit-year"
                  type="number"
                  min={1000}
                  max={2200}
                  value={publicationYear}
                  onChange={(e) => setPublicationYear(e.target.value)}
                  placeholder="e.g. 2024"
                  className={inputClass}
                />
              </div>
            </div>

            <div>
              <label htmlFor="edit-tags" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
                Tags (comma-separated)
              </label>
              <input
                id="edit-tags"
                type="text"
                value={tagsInput}
                onChange={(e) => setTagsInput(e.target.value)}
                placeholder="finance, notes"
                className={inputClass}
              />
            </div>

            <div>
              <label htmlFor="edit-desc" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
                Description
              </label>
              <textarea
                id="edit-desc"
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Optional summary or notes…"
                className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-2 text-xs text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--brand)] focus:outline-none"
              />
            </div>

            {saveError && <p className="text-[11px] text-[var(--danger)]">{saveError}</p>}
            {saveMessage && (
              <p className="inline-flex items-center gap-1 text-[11px] text-[var(--brand)]">
                <Check className="h-3 w-3" />
                {saveMessage}
              </p>
            )}

            <Button type="submit" variant="primary" size="sm" disabled={saving}>
              {saving ? <Spinner /> : <Save className="h-3.5 w-3.5" />}
              Save metadata
            </Button>
          </form>

          {/* Version History */}
          <div className="space-y-2.5 border-t border-[var(--border)] pt-5">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
              Version history
            </h3>
            {versionsLoading ? (
              <div className="flex items-center gap-2 py-4 text-xs text-[var(--text-muted)]">
                <Spinner /> Loading versions…
              </div>
            ) : versionsError ? (
              <p className="text-xs text-[var(--danger)]">{versionsError}</p>
            ) : versions.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">No version records found.</p>
            ) : (
              <ul className="space-y-2">
                {versions.map((ver) => {
                  const statusLabel = ver.is_active
                    ? "Current"
                    : ver.status === "superseded"
                      ? "Previous"
                      : ver.status === "failed"
                        ? "Failed"
                        : ver.status;
                  const badgeVariant = ver.is_active
                    ? "success"
                    : ver.status === "failed"
                      ? "danger"
                      : "neutral";
                  return (
                    <li
                      key={ver.id}
                      className="rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-[var(--text)]">
                          Version {ver.version_number} — {statusLabel}
                        </span>
                        <Badge variant={badgeVariant}>{statusLabel}</Badge>
                      </div>
                      <p className="mt-1 truncate font-mono text-[11px] text-[var(--text-secondary)]">
                        {ver.filename || doc.filename}
                      </p>
                      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[var(--text-muted)] tabular-nums">
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3 w-3" />
                          {formatDateTime(ver.created_at)}
                        </span>
                        <span>{ver.chunk_count} chunks</span>
                        {ver.page_count != null && <span>{ver.page_count} pages</span>}
                        {(ver.text_bytes > 0 || ver.embedding_bytes > 0) && (
                          <span>est. {formatBytes(ver.text_bytes + ver.embedding_bytes)}</span>
                        )}
                      </div>
                      {ver.last_error && (
                        <p className="mt-1.5 text-[11px] text-[var(--danger)]">{ver.last_error}</p>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {/* Safe Delete */}
          <div className="space-y-2.5 border-t border-[var(--border)] pt-5">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--danger)]">
              Danger zone
            </h3>
            {!confirmDelete ? (
              <Button variant="danger" size="sm" onClick={() => setConfirmDelete(true)}>
                <Trash2 className="h-3.5 w-3.5" />
                Delete document
              </Button>
            ) : (
              <div className="space-y-2 rounded-lg border border-[var(--danger)]/40 bg-[var(--danger-soft)] p-3 text-xs">
                <p className="text-[var(--text)]">
                  Delete <strong>{doc.title || doc.filename}</strong> and all of its indexed vectors
                  and version records? Unrelated conversation history is preserved.
                </p>
                {deleteError && <p className="text-[var(--danger)]">{deleteError}</p>}
                <div className="flex items-center gap-2">
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={() => void handleDelete()}
                    disabled={deleting}
                  >
                    {deleting ? <Spinner /> : <Trash2 className="h-3.5 w-3.5" />}
                    Confirm delete
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => setConfirmDelete(false)}
                    disabled={deleting}
                  >
                    Cancel
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
