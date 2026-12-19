import { useEffect, useMemo, useRef, useState, type DragEvent, type FormEvent } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  FilePlus2,
  FileUp,
  Info,
  RefreshCcw,
  RotateCcw,
  Search,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { ALLOWED_EXTENSIONS, CLIENT_MAX_FILE_BYTES } from "@/lib/env";
import { cn, formatBytes } from "@/lib/format";
import { ApiError, uploadDocument, uploadDocumentVersion } from "@/services/api";
import {
  DOCUMENT_CATEGORIES,
  type DocumentCategory,
  type DocumentSummary,
  type DocumentUploadResponse,
} from "@/types/api";

export type UploadMode = "new" | "update";

interface UploadDocumentPanelProps {
  documents: DocumentSummary[];
  initialMode?: UploadMode;
  initialTargetDoc?: DocumentSummary | null;
  onUploaded: (result: DocumentUploadResponse) => void;
  requireAuth?: () => boolean;
}

function validateFile(file: File): string | null {
  const lower = file.name.toLowerCase();
  const hasAllowedExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!hasAllowedExt) {
    return `Unsupported file type. Allowed: ${ALLOWED_EXTENSIONS.join(", ")}`;
  }
  if (file.size === 0) return "File is empty.";
  if (file.size > CLIENT_MAX_FILE_BYTES) {
    return `File exceeds the ${formatBytes(CLIENT_MAX_FILE_BYTES)} limit.`;
  }
  return null;
}

function deriveTitle(filename: string): string {
  const withoutExt = filename.replace(/\.[^/.]+$/, "");
  return withoutExt.replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim() || filename;
}

export function UploadDocumentPanel({
  documents,
  initialMode = "new",
  initialTargetDoc = null,
  onUploaded,
  requireAuth,
}: UploadDocumentPanelProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<UploadMode>(initialMode);
  const [selectedDocId, setSelectedDocId] = useState<string>(initialTargetDoc?.doc_id ?? "");
  const [pickerQuery, setPickerQuery] = useState("");

  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);

  const [title, setTitle] = useState("");
  const [author, setAuthor] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [category, setCategory] = useState<DocumentCategory>("Book");
  const [publicationYear, setPublicationYear] = useState("");
  const [description, setDescription] = useState("");
  const [tagsInput, setTagsInput] = useState("");

  const [stage, setStage] = useState<"idle" | "uploading" | "indexing" | "done" | "error">("idle");
  const [progress, setProgress] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [retryable, setRetryable] = useState(false);
  const [retryAfterSeconds, setRetryAfterSeconds] = useState(0);
  const [result, setResult] = useState<DocumentUploadResponse | null>(null);

  // Sync external update trigger from DocumentDetailDrawer.
  useEffect(() => {
    if (initialTargetDoc) {
      setMode("update");
      setSelectedDocId(initialTargetDoc.doc_id);
    }
  }, [initialTargetDoc]);

  const selectedDoc = useMemo(
    () => documents.find((d) => d.doc_id === selectedDocId) ?? null,
    [documents, selectedDocId],
  );

  // Prepopulate metadata when switching target doc in Update mode.
  useEffect(() => {
    if (mode !== "update" || !selectedDoc) return;
    setTitle(selectedDoc.title || selectedDoc.filename);
    setAuthor(selectedDoc.author ?? "");
    setSubtitle(selectedDoc.subtitle ?? "");
    setCategory(
      DOCUMENT_CATEGORIES.includes(selectedDoc.category as DocumentCategory)
        ? (selectedDoc.category as DocumentCategory)
        : "Other",
    );
    setPublicationYear(
      selectedDoc.publication_year != null ? String(selectedDoc.publication_year) : "",
    );
    setDescription(selectedDoc.description ?? "");
    setTagsInput((selectedDoc.tags ?? []).join(", "));
  }, [mode, selectedDoc]);

  // Cooldown countdown (manual retry only).
  useEffect(() => {
    if (retryAfterSeconds <= 0) return;
    const id = window.setInterval(() => {
      setRetryAfterSeconds((prev) => Math.max(0, prev - 1));
    }, 1000);
    return () => window.clearInterval(id);
  }, [retryAfterSeconds]);

  const filteredDocs = useMemo(() => {
    const q = pickerQuery.trim().toLowerCase();
    if (!q) return documents;
    return documents.filter(
      (d) =>
        (d.title || d.filename).toLowerCase().includes(q) ||
        (d.author ?? "").toLowerCase().includes(q) ||
        d.filename.toLowerCase().includes(q),
    );
  }, [documents, pickerQuery]);

  const handleSelectFile = (chosen: File | null) => {
    if (!chosen) return;
    const validationErr = validateFile(chosen);
    if (validationErr) {
      setFile(chosen);
      setStage("error");
      setErrorMsg(validationErr);
      setRetryable(false);
      return;
    }
    setFile(chosen);
    setStage("idle");
    setErrorMsg(null);
    setResult(null);
    if (mode === "new" && !title.trim()) {
      setTitle(deriveTitle(chosen.name));
    }
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files?.[0]) {
      handleSelectFile(e.dataTransfer.files[0]);
    }
  };

  const switchMode = (next: UploadMode) => {
    setMode(next);
    setStage("idle");
    setErrorMsg(null);
    setResult(null);
    if (next === "new") {
      setSelectedDocId("");
      setTitle(file ? deriveTitle(file.name) : "");
      setAuthor("");
      setSubtitle("");
      setCategory("Book");
      setPublicationYear("");
      setDescription("");
      setTagsInput("");
    }
  };

  const runSubmit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (requireAuth && !requireAuth()) return;

    if (!file) {
      setStage("error");
      setErrorMsg("Choose a PDF, TXT, or Markdown file to upload.");
      setRetryable(false);
      return;
    }
    const validationErr = validateFile(file);
    if (validationErr) {
      setStage("error");
      setErrorMsg(validationErr);
      setRetryable(false);
      return;
    }
    if (mode === "update" && !selectedDoc) {
      setStage("error");
      setErrorMsg("Select an existing document to update.");
      setRetryable(false);
      return;
    }

    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setStage("error");
      setErrorMsg("Document title is required.");
      setRetryable(false);
      return;
    }

    setStage("uploading");
    setProgress(0);
    setErrorMsg(null);
    setRetryable(false);
    setRetryAfterSeconds(0);
    setResult(null);

    const parsedTags = tagsInput
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);

    const payload = {
      file,
      title: trimmedTitle,
      author: author.trim(),
      subtitle: subtitle.trim(),
      category,
      publicationYear: publicationYear.trim(),
      description: description.trim(),
      tags: parsedTags,
      onProgress: (percent: number) => {
        setProgress(percent);
        if (percent >= 100) setStage("indexing");
      },
    };

    try {
      const res =
        mode === "update" && selectedDoc
          ? await uploadDocumentVersion(selectedDoc.doc_id, payload)
          : await uploadDocument(payload);
      setResult(res);
      setStage("done");
      setProgress(100);
      setFile(null);
      if (mode === "new") {
        setTitle("");
        setAuthor("");
        setSubtitle("");
        setPublicationYear("");
        setDescription("");
        setTagsInput("");
      }
      onUploaded(res);
    } catch (err) {
      setStage("error");
      if (
        err instanceof ApiError &&
        (err.status === 429 ||
          err.code === "GEMINI_RATE_LIMITED" ||
          err.code === "GEMINI_DAILY_QUOTA_LIMITED")
      ) {
        const isDaily = err.code === "GEMINI_DAILY_QUOTA_LIMITED";
        setRetryable(!isDaily);
        setRetryAfterSeconds(isDaily ? 0 : (err.retryAfterSeconds ?? 15));
        setErrorMsg(
          isDaily
            ? "The daily Gemini embedding budget has been reached. Your file stays selected here for retry after quota resets."
            : "Gemini embedding quota is temporarily busy. Any previous active version remains safe and searchable.",
        );
        return;
      }
      setRetryable(err instanceof ApiError ? err.retryable : true);
      setErrorMsg(err instanceof ApiError ? err.message : "Upload failed. Please try again.");
    }
  };

  const busy = stage === "uploading" || stage === "indexing";
  const inputClass =
    "h-8 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 text-xs text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--brand)] focus:outline-none";

  return (
    <form onSubmit={(e) => void runSubmit(e)} className="space-y-4">
      {/* Mode selector */}
      <div className="inline-flex rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-0.5">
        <button
          type="button"
          onClick={() => switchMode("new")}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
            mode === "new"
              ? "bg-[var(--surface)] text-[var(--text)] shadow-xs"
              : "text-[var(--text-secondary)] hover:text-[var(--text)]",
          )}
        >
          <FilePlus2 className="h-3.5 w-3.5" />
          New Document
        </button>
        <button
          type="button"
          onClick={() => switchMode("update")}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
            mode === "update"
              ? "bg-[var(--surface)] text-[var(--text)] shadow-xs"
              : "text-[var(--text-secondary)] hover:text-[var(--text)]",
          )}
        >
          <RefreshCcw className="h-3.5 w-3.5" />
          Update Existing Document
        </button>
      </div>

      {/* Existing document picker (Update mode) */}
      {mode === "update" && (
        <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-3">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <span className="text-xs font-medium text-[var(--text)]">
              Select document to update
            </span>
            <div className="relative">
              <Search className="pointer-events-none absolute left-2 top-1/2 h-3 w-3 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                type="text"
                value={pickerQuery}
                onChange={(e) => setPickerQuery(e.target.value)}
                placeholder="Search your library…"
                className="h-7 w-full rounded-md border border-[var(--border)] bg-[var(--surface)] pl-7 pr-2 text-xs text-[var(--text)] focus:border-[var(--brand)] focus:outline-none sm:w-52"
              />
            </div>
          </div>

          {filteredDocs.length === 0 ? (
            <p className="text-xs text-[var(--text-muted)]">
              No matching documents in your library. Switch to New Document to add one.
            </p>
          ) : (
            <div className="max-h-36 space-y-1 overflow-y-auto">
              {filteredDocs.map((d) => {
                const isSelected = d.doc_id === selectedDocId;
                return (
                  <button
                    key={d.doc_id}
                    type="button"
                    onClick={() => setSelectedDocId(d.doc_id)}
                    className={cn(
                      "flex w-full items-center justify-between gap-2 rounded-md border px-2.5 py-1.5 text-left text-xs transition-colors",
                      isSelected
                        ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--text)]"
                        : "border-transparent bg-[var(--surface)] text-[var(--text-secondary)] hover:border-[var(--border)] hover:text-[var(--text)]",
                    )}
                  >
                    <span className="truncate font-medium">{d.title || d.filename}</span>
                    <span className="shrink-0 font-mono text-[10px] text-[var(--text-muted)]">
                      v{d.active_version_number ?? d.version_count ?? 1}
                    </span>
                  </button>
                );
              })}
            </div>
          )}

          {selectedDoc && (
            <p className="text-[11px] text-[var(--text-secondary)]">
              Updating <strong>{selectedDoc.title || selectedDoc.filename}</strong> (current version:{" "}
              <span className="font-mono">
                v{selectedDoc.active_version_number ?? selectedDoc.version_count ?? 1}
              </span>
              ). Keeps the same document ID; previous version stays searchable until the new version
              finishes indexing.
            </p>
          )}
        </div>
      )}

      {/* File Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={(e) => {
          e.preventDefault();
          setDragging(false);
        }}
        onDrop={onDrop}
        className={cn(
          "flex flex-col items-center justify-center rounded-xl border border-dashed px-4 py-6 text-center transition-colors",
          dragging
            ? "border-[var(--brand)] bg-[var(--brand-soft)]"
            : "border-[var(--border-strong)] bg-[var(--surface)] hover:bg-[var(--surface-hover)]",
        )}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown"
          className="hidden"
          onChange={(e) => {
            handleSelectFile(e.target.files?.[0] ?? null);
            e.target.value = "";
          }}
        />
        <FileUp className="mb-2 h-5 w-5 text-[var(--text-secondary)]" />
        {file ? (
          <div className="space-y-1">
            <p className="text-xs font-medium text-[var(--text)]">{file.name}</p>
            <p className="text-[11px] text-[var(--text-muted)] tabular-nums">
              {formatBytes(file.size)} · Ready to{" "}
              {mode === "update" ? "stage new version" : "index"}
            </p>
          </div>
        ) : (
          <>
            <p className="text-xs font-medium text-[var(--text)]">
              {mode === "update"
                ? "Drop the revised PDF, TXT, or Markdown file here"
                : "Drop a PDF, TXT, or Markdown file here"}
            </p>
            <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
              Max {formatBytes(CLIENT_MAX_FILE_BYTES)} per file
            </p>
          </>
        )}
        <Button
          type="button"
          variant="secondary"
          size="sm"
          className="mt-3"
          disabled={busy}
          onClick={() => {
            if (requireAuth && !requireAuth()) return;
            inputRef.current?.click();
          }}
        >
          {file ? "Change file" : "Choose file"}
        </Button>
      </div>

      {/* Metadata fields */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div className="sm:col-span-2 lg:col-span-1">
          <label htmlFor="up-title" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
            Title *
          </label>
          <input
            id="up-title"
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Defaults from filename"
            className={inputClass}
          />
        </div>
        <div>
          <label htmlFor="up-author" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
            Author (optional)
          </label>
          <input
            id="up-author"
            type="text"
            value={author}
            onChange={(e) => setAuthor(e.target.value)}
            placeholder="Author name"
            className={inputClass}
          />
        </div>
        <div>
          <label htmlFor="up-cat" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
            Category
          </label>
          <select
            id="up-cat"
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
        <div>
          <label htmlFor="up-subtitle" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
            Subtitle (optional)
          </label>
          <input
            id="up-subtitle"
            type="text"
            value={subtitle}
            onChange={(e) => setSubtitle(e.target.value)}
            placeholder="Optional subtitle"
            className={inputClass}
          />
        </div>
        <div>
          <label htmlFor="up-year" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
            Publication year
          </label>
          <input
            id="up-year"
            type="number"
            min={1000}
            max={2200}
            value={publicationYear}
            onChange={(e) => setPublicationYear(e.target.value)}
            placeholder="e.g. 2024"
            className={inputClass}
          />
        </div>
        <div>
          <label htmlFor="up-tags" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
            Tags (comma-separated)
          </label>
          <input
            id="up-tags"
            type="text"
            value={tagsInput}
            onChange={(e) => setTagsInput(e.target.value)}
            placeholder="policy, finance"
            className={inputClass}
          />
        </div>
      </div>

      <div>
        <label htmlFor="up-desc" className="mb-1 block text-[11px] text-[var(--text-secondary)]">
          Description (optional)
        </label>
        <input
          id="up-desc"
          type="text"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Brief notes about this document"
          className={inputClass}
        />
      </div>

      {/* Non-archival notice & Submit */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="inline-flex items-start gap-1.5 text-[11px] text-[var(--text-muted)]">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          Original PDFs are not stored or downloadable. Keep your local copy if you need to re-upload
          later.
        </p>

        <Button type="submit" variant="primary" size="sm" disabled={busy || retryAfterSeconds > 0}>
          {busy ? <Spinner /> : <FileUp className="h-3.5 w-3.5" />}
          {mode === "update" ? "Upload new version" : "Add to library"}
        </Button>
      </div>

      {/* Live status feedback */}
      {stage === "uploading" && (
        <div className="space-y-1 rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-3">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--border)]">
            <div
              className="h-full rounded-full bg-[var(--brand)] transition-[width] duration-150"
              style={{ width: `${progress}%` }}
            />
          </div>
          <p className="text-[11px] text-[var(--text-muted)] tabular-nums">
            Uploading file bytes… {progress}%
          </p>
        </div>
      )}

      {stage === "indexing" && (
        <div className="space-y-1 rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-3">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--border)]">
            <div className="h-full w-full animate-pulse rounded-full bg-[var(--brand)]/60" />
          </div>
          <p className="text-[11px] text-[var(--text-muted)]">
            Extracting text, generating Gemini embeddings under shared quota, staging vectors in
            Zilliz Cloud &amp; activating version…
          </p>
        </div>
      )}

      {stage === "done" && result && (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--brand-border)] bg-[var(--brand-soft)] px-3 py-2 text-xs text-[var(--text)]">
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 className="h-4 w-4 text-[var(--brand)]" />
            {result.status === "skipped"
              ? "Identical content is already indexed in your library."
              : `Indexed "${result.title || result.filename}"${result.version_number ? ` (v${result.version_number})` : ""} — ${result.chunk_count} chunk${result.chunk_count === 1 ? "" : "s"}.`}
          </span>
          <Badge variant={result.status === "indexed" ? "success" : "warning"}>
            {result.status}
          </Badge>
        </div>
      )}

      {stage === "error" && errorMsg && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--danger)]/35 bg-[var(--danger-soft)] px-3 py-2 text-xs text-[var(--danger)]">
          <span className="inline-flex items-center gap-1.5">
            <AlertCircle className="h-4 w-4 shrink-0" />
            {errorMsg}
          </span>
          {retryable && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={retryAfterSeconds > 0}
              onClick={() => void runSubmit()}
            >
              {retryAfterSeconds > 0 ? (
                <>
                  <Clock className="h-3 w-3" /> Retry in {retryAfterSeconds}s
                </>
              ) : (
                <>
                  <RotateCcw className="h-3 w-3" /> Retry
                </>
              )}
            </Button>
          )}
        </div>
      )}
    </form>
  );
}
