import { useState } from "react";
import { FileText, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { formatRelativeDate, truncateId } from "@/lib/format";
import type { DocumentSummary } from "@/types/api";

interface DocumentTableProps {
  documents: DocumentSummary[];
  onDelete?: (docId: string) => Promise<void>;
  compact?: boolean;
}

export function DocumentTable({ documents, onDelete, compact = false }: DocumentTableProps) {
  const [target, setTarget] = useState<DocumentSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const confirmDelete = async () => {
    if (!target || !onDelete) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await onDelete(target.doc_id);
      setTarget(null);
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : "Failed to delete document.");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <>
      <div className="overflow-x-auto rounded-xl border border-[var(--border)] bg-[var(--surface)]">
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              <th className="px-4 py-2.5">Document</th>
              <th className="px-4 py-2.5">Type</th>
              <th className="px-4 py-2.5">Chunks</th>
              {!compact && <th className="hidden px-4 py-2.5 md:table-cell">Pages</th>}
              {!compact && <th className="hidden px-4 py-2.5 lg:table-cell">Tags</th>}
              <th className="px-4 py-2.5">Indexed</th>
              {onDelete && <th className="w-12 px-4 py-2.5 text-right">Action</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {documents.map((doc) => (
              <tr
                key={doc.doc_id}
                className="transition-colors duration-100 hover:bg-[var(--surface-hover)]"
              >
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2.5">
                    <FileText className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                    <div className="min-w-0">
                      <p className="truncate font-medium text-[var(--text)]" title={doc.filename}>
                        {doc.filename}
                      </p>
                      <div className="flex items-center gap-1.5">
                        <p
                          className="font-mono text-[11px] text-[var(--text-muted)]"
                          title={doc.doc_id}
                        >
                          {truncateId(doc.doc_id, 10)}
                        </p>
                        {doc.status && doc.status !== "indexed" && (
                          <Badge
                            variant={
                              doc.status === "failed"
                                ? "danger"
                                : doc.status === "deleting"
                                  ? "warning"
                                  : "neutral"
                            }
                          >
                            {doc.status}
                          </Badge>
                        )}
                      </div>
                    </div>
                  </div>
                </td>

                <td className="px-4 py-3">
                  <Badge className="uppercase">{doc.file_type}</Badge>
                </td>

                <td className="px-4 py-3 text-xs text-[var(--text-secondary)] tabular-nums">
                  {doc.chunk_count}
                </td>

                {!compact && (
                  <td className="hidden px-4 py-3 text-xs text-[var(--text-secondary)] tabular-nums md:table-cell">
                    {doc.page_count ?? "—"}
                  </td>
                )}

                {!compact && (
                  <td className="hidden px-4 py-3 lg:table-cell">
                    {doc.tags.length > 0 ? (
                      <div className="flex flex-wrap gap-1">
                        {doc.tags.slice(0, 3).map((tag) => (
                          <Badge key={tag} variant="neutral">
                            {tag}
                          </Badge>
                        ))}
                        {doc.tags.length > 3 && (
                          <Badge variant="neutral">+{doc.tags.length - 3}</Badge>
                        )}
                      </div>
                    ) : (
                      <span className="text-xs text-[var(--text-muted)]">—</span>
                    )}
                  </td>
                )}

                <td className="px-4 py-3 text-xs text-[var(--text-muted)] whitespace-nowrap">
                  {formatRelativeDate(doc.ingested_at)}
                </td>

                {onDelete && (
                  <td className="px-4 py-3 text-right">
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => {
                        setDeleteError(null);
                        setTarget(doc);
                      }}
                      aria-label={`Delete ${doc.filename}`}
                      title="Delete document"
                      className="text-[var(--text-muted)] hover:text-[var(--danger)]"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Modal
        open={target !== null}
        title="Delete document?"
        description={
          target
            ? `This removes "${target.filename}" and all ${target.chunk_count} indexed vector chunk${target.chunk_count === 1 ? "" : "s"} from Zilliz Cloud. This cannot be undone.`
            : undefined
        }
        onClose={() => !deleting && setTarget(null)}
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setTarget(null)} disabled={deleting}>
              Cancel
            </Button>
            <Button variant="danger" size="sm" onClick={() => void confirmDelete()} disabled={deleting}>
              {deleting ? "Deleting…" : "Delete"}
            </Button>
          </>
        }
      >
        {deleteError && <p className="text-xs text-[var(--danger)]">{deleteError}</p>}
      </Modal>
    </>
  );
}
