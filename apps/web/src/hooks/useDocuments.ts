import { useCallback, useEffect, useState } from "react";
import { ApiError, deleteDocument, listDocuments } from "@/services/api";
import type { DocumentSummary } from "@/types/api";

export function useDocuments(options?: { limit?: number; tag?: string; enabled?: boolean }) {
  const limit = options?.limit ?? 100;
  const tag = options?.tag;
  const enabled = options?.enabled ?? true;

  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(
    async (signal?: AbortSignal) => {
      if (!enabled) {
        setDocuments([]);
        setTotal(0);
        setError(null);
        setLoading(false);
        return;
      }
      setLoading(true);
      try {
        const res = await listDocuments({ limit, tag, signal });
        setDocuments(res.items);
        setTotal(res.total);
        setError(null);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(err instanceof ApiError ? err.message : "Failed to load documents.");
      } finally {
        setLoading(false);
      }
    },
    [enabled, limit, tag],
  );

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  const remove = useCallback(async (docId: string) => {
    await deleteDocument(docId);
    setDocuments((prev) => prev.filter((doc) => doc.doc_id !== docId));
    setTotal((prev) => Math.max(0, prev - 1));
  }, []);

  return { documents, total, loading, error, refresh, remove };
}
