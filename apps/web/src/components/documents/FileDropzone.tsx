import { useEffect, useRef, useState, type DragEvent } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  FileUp,
  RotateCcw,
  Upload,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { ALLOWED_EXTENSIONS, CLIENT_MAX_FILE_BYTES } from "@/lib/env";
import { cn, formatBytes } from "@/lib/format";
import { ApiError, uploadDocument } from "@/services/api";
import type { DocumentUploadResponse } from "@/types/api";

interface UploadItem {
  id: string;
  file: File;
  progress: number;
  state: "uploading" | "indexing" | "done" | "error";
  result?: DocumentUploadResponse;
  error?: string;
  retryable?: boolean;
  retryAfterSeconds?: number;
}

interface FileDropzoneProps {
  onUploaded: (result: DocumentUploadResponse) => void;
  requireAuth?: () => boolean;
}

function validateFile(file: File): string | null {
  const lower = file.name.toLowerCase();
  const hasAllowedExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!hasAllowedExt) {
    return `Unsupported file type. Allowed: ${ALLOWED_EXTENSIONS.join(", ")}`;
  }
  if (file.size === 0) {
    return "File is empty.";
  }
  if (file.size > CLIENT_MAX_FILE_BYTES) {
    return `File exceeds the ${formatBytes(CLIENT_MAX_FILE_BYTES)} limit.`;
  }
  return null;
}

export function FileDropzone({ onUploaded, requireAuth }: FileDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [tagsInput, setTagsInput] = useState("");
  const [overwrite, setOverwrite] = useState(false);
  const [items, setItems] = useState<UploadItem[]>([]);

  // Decrement per-item retry cooldowns once per second without auto-retrying.
  useEffect(() => {
    const hasCountdown = items.some(
      (item) => item.state === "error" && (item.retryAfterSeconds ?? 0) > 0,
    );
    if (!hasCountdown) return;
    const timer = window.setInterval(() => {
      setItems((prev) =>
        prev.map((item) =>
          item.state === "error" && (item.retryAfterSeconds ?? 0) > 0
            ? { ...item, retryAfterSeconds: Math.max(0, (item.retryAfterSeconds ?? 0) - 1) }
            : item,
        ),
      );
    }, 1000);
    return () => window.clearInterval(timer);
  }, [items]);

  const parseTags = (): string[] =>
    tagsInput
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);

  const runUpload = async (itemId: string, file: File) => {
    const validationError = validateFile(file);
    if (validationError) {
      setItems((prev) =>
        prev.map((item) =>
          item.id === itemId
            ? { ...item, state: "error", error: validationError, retryable: false }
            : item,
        ),
      );
      return;
    }

    setItems((prev) =>
      prev.map((item) =>
        item.id === itemId
          ? {
              ...item,
              state: "uploading",
              progress: 0,
              error: undefined,
              retryable: false,
              retryAfterSeconds: undefined,
            }
          : item,
      ),
    );

    try {
      const result = await uploadDocument({
        file,
        tags: parseTags(),
        overwrite,
        onProgress: (percent) => {
          setItems((prev) =>
            prev.map((item) =>
              item.id === itemId
                ? {
                    ...item,
                    progress: percent,
                    state: percent >= 100 ? "indexing" : "uploading",
                  }
                : item,
            ),
          );
        },
      });
      setItems((prev) =>
        prev.map((item) =>
          item.id === itemId ? { ...item, state: "done", progress: 100, result } : item,
        ),
      );
      onUploaded(result);
    } catch (err) {
      if (
        err instanceof ApiError &&
        (err.status === 429 ||
          err.code === "GEMINI_RATE_LIMITED" ||
          err.code === "GEMINI_DAILY_QUOTA_LIMITED")
      ) {
        const isDaily = err.code === "GEMINI_DAILY_QUOTA_LIMITED";
        setItems((prev) =>
          prev.map((item) =>
            item.id === itemId
              ? {
                  ...item,
                  state: "error",
                  retryable: !isDaily,
                  retryAfterSeconds: isDaily ? 0 : (err.retryAfterSeconds ?? 15),
                  error: isDaily
                    ? "The daily Gemini embedding budget has been reached. Your file is preserved locally here; please try again after the daily quota resets."
                    : "The AI embedding service has reached its temporary request limit. Your document was not fully indexed. Please retry after the indicated delay.",
                }
              : item,
          ),
        );
        return;
      }

      const message =
        err instanceof ApiError
          ? err.message
          : "Upload failed. Please try again.";
      setItems((prev) =>
        prev.map((item) =>
          item.id === itemId
            ? {
                ...item,
                state: "error",
                retryable: err instanceof ApiError ? err.retryable : true,
                error: message,
              }
            : item,
        ),
      );
    }
  };

  const enqueueFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    if (requireAuth && !requireAuth()) {
      return;
    }
    const files = Array.from(fileList);
    const newItems: UploadItem[] = files.map((file) => ({
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      file,
      progress: 0,
      state: "uploading",
    }));

    setItems((prev) => [...newItems, ...prev].slice(0, 8));
    newItems.forEach((item) => {
      void runUpload(item.id, item.file);
    });
  };

  const onDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(true);
  };

  const onDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    enqueueFiles(event.dataTransfer.files);
  };

  return (
    <div className="space-y-4">
      <div
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
        className={cn(
          "flex flex-col items-center justify-center rounded-xl border border-dashed px-6 py-8 text-center transition-colors duration-150",
          dragging
            ? "border-[var(--brand)] bg-[var(--brand-soft)]"
            : "border-[var(--border-strong)] bg-[var(--surface)] hover:bg-[var(--surface-hover)]",
        )}
      >
        <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] text-[var(--text-secondary)]">
          <FileUp className="h-5 w-5" />
        </div>
        <p className="text-sm font-medium text-[var(--text)]">
          Drop documents here to index into Zilliz Cloud
        </p>
        <p className="mt-1 text-xs text-[var(--text-muted)]">
          Supports PDF, TXT, and Markdown up to {formatBytes(CLIENT_MAX_FILE_BYTES)} per file
        </p>

        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown"
          className="hidden"
          onChange={(e) => {
            enqueueFiles(e.target.files);
            e.target.value = "";
          }}
        />

        <Button
          variant="primary"
          size="sm"
          className="mt-4"
          onClick={() => {
            if (requireAuth && !requireAuth()) return;
            inputRef.current?.click();
          }}
        >
          <Upload className="h-3.5 w-3.5" />
          Choose files
        </Button>
      </div>

      {/* Upload options */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-1 items-center gap-2">
          <label htmlFor="upload-tags" className="shrink-0 text-xs text-[var(--text-muted)]">
            Tags
          </label>
          <input
            id="upload-tags"
            type="text"
            value={tagsInput}
            onChange={(e) => setTagsInput(e.target.value)}
            placeholder="e.g. product, legal, onboarding"
            className="h-8 w-full max-w-xs rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 text-xs text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--brand)] focus:outline-none"
          />
        </div>

        <label className="inline-flex items-center gap-2 text-xs text-[var(--text-secondary)]">
          <input
            type="checkbox"
            checked={overwrite}
            onChange={(e) => setOverwrite(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-[var(--border-strong)] accent-[var(--brand)]"
          />
          Overwrite if duplicate content exists
        </label>
      </div>

      {/* Upload progress & indexing states */}
      {items.length > 0 && (
        <ul className="space-y-2" aria-live="polite">
          {items.map((item) => {
            const cooldown = item.retryAfterSeconds ?? 0;
            return (
              <li
                key={item.id}
                className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2.5"
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-xs font-medium text-[var(--text)]">
                        {item.file.name}
                      </span>
                      <span className="text-[11px] text-[var(--text-muted)] tabular-nums">
                        {formatBytes(item.file.size)}
                      </span>
                    </div>

                    {item.state === "uploading" && (
                      <div className="mt-2 space-y-1">
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-muted)]">
                          <div
                            className="h-full rounded-full bg-[var(--brand)] transition-[width] duration-150"
                            style={{ width: `${item.progress}%` }}
                          />
                        </div>
                        <p className="text-[11px] text-[var(--text-muted)] tabular-nums">
                          Uploading file bytes… {item.progress}%
                        </p>
                      </div>
                    )}

                    {item.state === "indexing" && (
                      <div className="mt-2 space-y-1">
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-muted)]">
                          <div className="h-full w-full animate-pulse rounded-full bg-[var(--brand)]/60" />
                        </div>
                        <p className="text-[11px] text-[var(--text-muted)]">
                          File received · extracting chunks, generating Gemini embeddings &amp;
                          indexing in Zilliz Cloud…
                        </p>
                      </div>
                    )}

                    {item.state === "done" && item.result && (
                      <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                        {item.result.status === "skipped"
                          ? "Already indexed (duplicate content hash)."
                          : `Indexed ${item.result.chunk_count} chunk${item.result.chunk_count === 1 ? "" : "s"}${item.result.page_count ? ` across ${item.result.page_count} page${item.result.page_count === 1 ? "" : "s"}` : ""}.`}
                      </p>
                    )}

                    {item.state === "error" && item.error && (
                      <p className="mt-1 text-[11px] text-[var(--danger)]">{item.error}</p>
                    )}
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    {item.state === "done" && item.result && (
                      <Badge variant={item.result.status === "indexed" ? "success" : "warning"}>
                        <CheckCircle2 className="h-3 w-3" />
                        {item.result.status}
                      </Badge>
                    )}
                    {item.state === "error" && (
                      <>
                        <Badge variant={item.retryable ? "warning" : "danger"}>
                          {cooldown > 0 ? (
                            <>
                              <Clock className="h-3 w-3" />
                              Retry in {cooldown}s
                            </>
                          ) : (
                            <>
                              <AlertCircle className="h-3 w-3" />
                              {item.retryable ? "Retryable" : "Failed"}
                            </>
                          )}
                        </Badge>
                        {item.retryable && (
                          <Button
                            variant="ghost"
                            size="icon"
                            disabled={cooldown > 0}
                            onClick={() => void runUpload(item.id, item.file)}
                            aria-label={`Retry uploading ${item.file.name}`}
                            title={
                              cooldown > 0 ? `Wait ${cooldown}s before retrying` : "Retry upload"
                            }
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                          </Button>
                        )}
                      </>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
