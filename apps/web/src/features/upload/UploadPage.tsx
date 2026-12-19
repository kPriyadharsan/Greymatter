import { useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import {
  ArrowLeft,
  Check,
  FilePlus2,
  FileText,
  FileUp,
  RefreshCw,
  Search,
  Upload,
} from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  ProcessingExperience,
  type ProcessingPhase,
} from "@/components/documents/ProcessingExperience";
import { Button } from "@/components/ui/Button";
import { useAuth } from "@/contexts/AuthContext";
import { useDocuments } from "@/hooks/useDocuments";
import { ALLOWED_EXTENSIONS, CLIENT_MAX_FILE_BYTES } from "@/lib/env";
import { cn, formatBytes, formatRelativeDate } from "@/lib/format";
import { ApiError, uploadDocument, uploadDocumentVersion } from "@/services/api";
import type { DocumentUploadResponse } from "@/types/api";

type UploadMode = "new" | "update";

interface UploadPageProps {
  onMutated: () => void;
}

function validateFile(file: File): string | null {
  const lower = file.name.toLowerCase();
  const hasAllowedExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!hasAllowedExt) {
    return "Please choose a PDF, TXT, or Markdown file.";
  }
  if (file.size === 0) {
    return "This file appears to be empty.";
  }
  if (file.size > CLIENT_MAX_FILE_BYTES) {
    return `This file is larger than the ${formatBytes(CLIENT_MAX_FILE_BYTES)} limit.`;
  }
  return null;
}

function deriveTitle(filename: string): string {
  const withoutExt = filename.replace(/\.[^/.]+$/, "");
  return withoutExt.replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim() || filename;
}

export function UploadPage({ onMutated }: UploadPageProps) {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { isAuthenticated, openSignInModal } = useAuth();
  const inputRef = useRef<HTMLInputElement>(null);

  const initialMode: UploadMode = searchParams.get("mode") === "update" ? "update" : "new";
  const paramDocId = searchParams.get("docId") ?? "";

  const [mode, setMode] = useState<UploadMode>(initialMode);
  const [selectedDocId, setSelectedDocId] = useState<string>(paramDocId);
  const [pickerQuery, setPickerQuery] = useState("");

  // Sync URL query params into local mode / selected doc state.
  useEffect(() => {
    const nextMode: UploadMode = searchParams.get("mode") === "update" ? "update" : "new";
    setMode(nextMode);
    const nextDocId = searchParams.get("docId") ?? "";
    if (nextDocId) {
      setSelectedDocId(nextDocId);
    }
  }, [searchParams]);

  const {
    documents,
    loading: docsLoading,
    refresh: refreshDocs,
  } = useDocuments({
    limit: 200,
    sort: "recent_updated",
    enabled: isAuthenticated && mode === "update",
  });

  const eligibleDocs = useMemo(
    () =>
      documents.filter(
        (d) => Boolean(d.filename?.trim()) && d.file_type.toLowerCase() !== "svg",
      ),
    [documents],
  );

  const filteredDocs = useMemo(() => {
    const q = pickerQuery.trim().toLowerCase();
    if (!q) return eligibleDocs;
    return eligibleDocs.filter(
      (d) =>
        (d.title || d.filename).toLowerCase().includes(q) ||
        (d.author ?? "").toLowerCase().includes(q) ||
        d.filename.toLowerCase().includes(q),
    );
  }, [eligibleDocs, pickerQuery]);

  const targetDoc = useMemo(
    () => eligibleDocs.find((d) => d.doc_id === selectedDocId) ?? null,
    [eligibleDocs, selectedDocId],
  );

  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);

  const [phase, setPhase] = useState<ProcessingPhase | null>(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [result, setResult] = useState<DocumentUploadResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [retryable, setRetryable] = useState(true);
  const [retryAfterSeconds, setRetryAfterSeconds] = useState(0);

  useEffect(() => {
    if (retryAfterSeconds <= 0) return;
    const timer = window.setInterval(() => {
      setRetryAfterSeconds((prev) => Math.max(0, prev - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [retryAfterSeconds]);

  const switchMode = (nextMode: UploadMode) => {
    setMode(nextMode);
    setFile(null);
    setValidationError(null);
    setPhase(null);
    setResult(null);
    setErrorMessage(null);
    setRetryAfterSeconds(0);
    if (nextMode === "new") {
      setSearchParams({ mode: "new" }, { replace: true });
    } else {
      const nextParams: Record<string, string> = { mode: "update" };
      if (selectedDocId) nextParams.docId = selectedDocId;
      setSearchParams(nextParams, { replace: true });
    }
  };

  const handleSelectTargetDoc = (docId: string) => {
    setSelectedDocId(docId);
    setValidationError(null);
    setSearchParams({ mode: "update", docId }, { replace: true });
  };

  const handleSelectFile = (chosen: File | null) => {
    if (!chosen) return;
    const err = validateFile(chosen);
    setFile(chosen);
    setValidationError(err);
    setPhase(null);
    setResult(null);
    setErrorMessage(null);
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    if (event.dataTransfer.files?.[0]) {
      handleSelectFile(event.dataTransfer.files[0]);
    }
  };

  const startUpload = async () => {
    if (!isAuthenticated) {
      openSignInModal();
      return;
    }
    if (mode === "update" && !targetDoc) {
      setValidationError("Select an existing document to update first.");
      return;
    }
    if (!file) {
      setValidationError("Choose a PDF, TXT, or Markdown file to upload.");
      return;
    }
    const err = validateFile(file);
    if (err) {
      setValidationError(err);
      return;
    }

    setValidationError(null);
    setPhase("uploading");
    setUploadProgress(0);
    setResult(null);
    setErrorMessage(null);
    setRetryable(true);
    setRetryAfterSeconds(0);

    try {
      const payload = {
        file,
        title:
          mode === "update" && targetDoc
            ? targetDoc.title || targetDoc.filename
            : deriveTitle(file.name),
        onProgress: (percent: number) => {
          setUploadProgress(percent);
          if (percent >= 100) {
            setPhase("processing");
          }
        },
      };

      const res =
        mode === "update" && targetDoc
          ? await uploadDocumentVersion(targetDoc.doc_id, payload)
          : await uploadDocument(payload);

      setUploadProgress(100);
      setResult(res);
      setPhase("done");
      onMutated();
      if (mode === "update") {
        void refreshDocs();
      }
    } catch (uploadErr) {
      setPhase("error");
      if (
        uploadErr instanceof ApiError &&
        (uploadErr.status === 429 ||
          uploadErr.code === "GEMINI_RATE_LIMITED" ||
          uploadErr.code === "GEMINI_DAILY_QUOTA_LIMITED")
      ) {
        const isDaily = uploadErr.code === "GEMINI_DAILY_QUOTA_LIMITED";
        setRetryable(!isDaily);
        setRetryAfterSeconds(isDaily ? 0 : (uploadErr.retryAfterSeconds ?? 15));
        setErrorMessage(
          isDaily
            ? "The daily limit for preparing documents has been reached. Please try again later."
            : "The service is temporarily busy. Please wait a moment and try again.",
        );
        return;
      }
      setRetryable(uploadErr instanceof ApiError ? uploadErr.retryable : true);
      setErrorMessage(
        uploadErr instanceof ApiError
          ? uploadErr.message
          : "Your document hasn't been fully prepared. Please try again.",
      );
    }
  };

  const resetForm = () => {
    setFile(null);
    setValidationError(null);
    setPhase(null);
    setUploadProgress(0);
    setResult(null);
    setErrorMessage(null);
    setRetryAfterSeconds(0);
  };

  const completedDocId = result?.doc_id ?? (mode === "update" ? targetDoc?.doc_id : undefined);

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6 lg:py-14">
      <button
        type="button"
        onClick={() => navigate("/")}
        className="mb-6 inline-flex items-center gap-1.5 text-[13px] font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text)]"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Dashboard
      </button>

      {/* Two-mode segmented selector */}
      <div
        role="tablist"
        aria-label="Upload mode"
        className="mb-8 inline-flex w-full rounded-[14px] border border-[var(--border)] bg-[var(--sidebar-bg)] p-1 sm:w-auto"
      >
        <button
          type="button"
          role="tab"
          aria-selected={mode === "new"}
          onClick={() => switchMode("new")}
          className={cn(
            "flex flex-1 items-center justify-center gap-2 rounded-[10px] px-4 py-2 text-[13px] font-medium transition-all sm:flex-initial",
            mode === "new"
              ? "bg-[var(--surface)] text-[var(--text)] shadow-xs"
              : "text-[var(--text-secondary)] hover:text-[var(--text)]",
          )}
        >
          <FilePlus2 className="h-4 w-4" />
          Upload new document
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === "update"}
          onClick={() => switchMode("update")}
          className={cn(
            "flex flex-1 items-center justify-center gap-2 rounded-[10px] px-4 py-2 text-[13px] font-medium transition-all sm:flex-initial",
            mode === "update"
              ? "bg-[var(--surface)] text-[var(--text)] shadow-xs"
              : "text-[var(--text-secondary)] hover:text-[var(--text)]",
          )}
        >
          <RefreshCw className="h-4 w-4" />
          Update existing document
        </button>
      </div>

      {/* Mode Heading & Description */}
      <div className="mb-7">
        <h1 className="text-[30px] font-semibold tracking-tight text-[var(--text)] sm:text-[36px]">
          {mode === "update" ? "Update an existing document" : "Upload a new document"}
        </h1>
        <p className="mt-2 text-[15px] text-[var(--text-secondary)]">
          {mode === "update"
            ? "Choose a document from your library to replace or refresh its contents."
            : "Add a new PDF, TXT, or Markdown file to your library."}
        </p>
      </div>

      {phase ? (
        <ProcessingExperience
          phase={phase}
          filename={file?.name ?? "document"}
          fileSize={file?.size}
          uploadProgress={uploadProgress}
          result={result}
          errorMessage={errorMessage}
          retryable={retryable}
          retryAfterSeconds={retryAfterSeconds}
          onRetry={() => void startUpload()}
          onAskQuestion={() =>
            navigate(
              completedDocId
                ? `/assistant?docId=${encodeURIComponent(completedDocId)}`
                : "/assistant",
            )
          }
          onViewLibrary={() =>
            navigate(
              completedDocId
                ? `/knowledge-base?doc=${encodeURIComponent(completedDocId)}`
                : "/knowledge-base",
            )
          }
          onUploadAnother={resetForm}
        />
      ) : (
        <div className="space-y-6">
          {/* Update mode: Existing document selector */}
          {mode === "update" && (
            <section className="rounded-[16px] border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <span className="text-[13px] font-medium text-[var(--text)]">
                  1. Select a document to update
                </span>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
                  <input
                    type="text"
                    value={pickerQuery}
                    onChange={(e) => setPickerQuery(e.target.value)}
                    placeholder="Search your library…"
                    aria-label="Search documents to update"
                    className="h-8 w-full rounded-[10px] border border-[var(--border)] bg-[var(--surface-muted)] pl-8 pr-2.5 text-[13px] text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--brand)] focus:bg-[var(--surface)] focus:outline-none sm:w-52"
                  />
                </div>
              </div>

              {!isAuthenticated ? (
                <div className="mt-4 flex flex-col items-start justify-between gap-3 rounded-[12px] border border-[var(--border)] bg-[var(--surface-muted)] p-4 sm:flex-row sm:items-center">
                  <p className="text-[13px] text-[var(--text-secondary)]">
                    Sign in with Google to view your existing documents.
                  </p>
                  <Button
                    variant="primary"
                    size="sm"
                    className="rounded-full bg-[var(--brand)] px-4 text-white hover:bg-[var(--accent-hover)]"
                    onClick={openSignInModal}
                  >
                    Continue with Google
                  </Button>
                </div>
              ) : docsLoading ? (
                <div className="py-6 text-center text-[13px] text-[var(--text-secondary)]">
                  Loading your library…
                </div>
              ) : filteredDocs.length === 0 ? (
                <div className="mt-3 rounded-[12px] border border-[var(--border)] bg-[var(--surface-muted)] p-4 text-center text-[13px] text-[var(--text-secondary)]">
                  {eligibleDocs.length === 0
                    ? "No documents in your library yet. Switch to Upload new document first."
                    : "No matching documents found."}
                </div>
              ) : (
                <div className="mt-3 max-h-56 space-y-1.5 overflow-y-auto pr-1">
                  {filteredDocs.map((doc) => {
                    const isSelected = doc.doc_id === selectedDocId;
                    const versionLabel = `v${doc.active_version_number ?? doc.version_count ?? 1}`;
                    return (
                      <button
                        key={doc.doc_id}
                        type="button"
                        onClick={() => handleSelectTargetDoc(doc.doc_id)}
                        className={cn(
                          "flex w-full items-center justify-between gap-3 rounded-[12px] border px-3.5 py-2.5 text-left transition-colors",
                          isSelected
                            ? "border-[var(--brand)] bg-[var(--brand-soft)]/50"
                            : "border-[var(--border)] bg-[var(--surface)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-muted)]",
                        )}
                      >
                        <div className="flex min-w-0 items-center gap-2.5">
                          <div
                            className={cn(
                              "flex h-5 w-5 shrink-0 items-center justify-center rounded-full border",
                              isSelected
                                ? "border-[var(--brand)] bg-[var(--brand)] text-white"
                                : "border-[var(--border-strong)] bg-[var(--surface)]",
                            )}
                          >
                            {isSelected && <Check className="h-3 w-3" strokeWidth={2.5} />}
                          </div>
                          <div className="min-w-0">
                            <p className="truncate text-[14px] font-medium text-[var(--text)]">
                              {doc.title || doc.filename}
                            </p>
                            <p className="truncate text-[12px] text-[var(--text-secondary)]">
                              {doc.filename} · Updated {formatRelativeDate(doc.ingested_at)}
                            </p>
                          </div>
                        </div>
                        <span className="shrink-0 rounded-md bg-[var(--surface-hover)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--text-secondary)]">
                          {versionLabel}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
            </section>
          )}

          {/* Drag-and-Drop File Area */}
          <div className="space-y-2">
            {mode === "update" && (
              <p className="text-[13px] font-medium text-[var(--text)]">
                2. Choose replacement file
              </p>
            )}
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
              onClick={() => {
                if (!isAuthenticated) {
                  openSignInModal();
                  return;
                }
                inputRef.current?.click();
              }}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  if (!isAuthenticated) {
                    openSignInModal();
                    return;
                  }
                  inputRef.current?.click();
                }
              }}
              className={cn(
                "flex min-h-[220px] flex-col items-center justify-center rounded-[18px] border border-dashed px-6 py-10 text-center transition-colors duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--brand)]",
                dragging
                  ? "border-[var(--brand)] bg-[var(--brand-soft)]/50"
                  : "border-[var(--border-strong)] bg-[var(--surface)] hover:border-[var(--brand)]/60 hover:bg-[var(--surface-muted)]",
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

              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--border)] bg-[var(--surface)] text-[var(--brand)] shadow-xs">
                {file ? <FileText className="h-6 w-6" /> : <FileUp className="h-6 w-6" />}
              </div>

              {file ? (
                <div className="max-w-full space-y-1">
                  <p
                    className="truncate text-[15px] font-medium text-[var(--text)]"
                    title={file.name}
                  >
                    {file.name}
                  </p>
                  <p className="text-[13px] text-[var(--text-secondary)] tabular-nums">
                    {formatBytes(file.size)} · Click to choose a different file
                  </p>
                </div>
              ) : (
                <div className="space-y-1.5">
                  <p className="text-[15px] font-medium text-[var(--text)]">
                    {mode === "update"
                      ? "Drop the replacement file here, or click to browse"
                      : "Drop your file here, or click to browse"}
                  </p>
                  <p className="text-[13px] text-[var(--text-secondary)]">
                    PDF, TXT, or MD up to {formatBytes(CLIENT_MAX_FILE_BYTES)}
                  </p>
                </div>
              )}
            </div>
          </div>

          {/* Review card before confirming update */}
          {mode === "update" && targetDoc && file && !validationError && (
            <div className="rounded-[12px] border border-[var(--brand-border)] bg-[var(--brand-soft)]/40 p-4 text-[13px]">
              <p className="font-medium text-[var(--text)]">Ready to update</p>
              <p className="mt-1 text-[var(--text-secondary)]">
                Replacing <strong className="text-[var(--text)]">{targetDoc.title || targetDoc.filename}</strong>{" "}
                with <strong className="text-[var(--text)]">{file.name}</strong> (
                {formatBytes(file.size)}). Your existing document stays searchable until the new
                file finishes preparing.
              </p>
            </div>
          )}

          {validationError && (
            <p className="text-[13px] text-[var(--danger)]" role="alert">
              {validationError}
            </p>
          )}

          <div className="flex flex-wrap items-center justify-end gap-3">
            {file && (
              <Button variant="ghost" size="md" className="rounded-full" onClick={resetForm}>
                Clear
              </Button>
            )}
            <Button
              variant="primary"
              size="md"
              className="rounded-full bg-[var(--brand)] px-6 text-white hover:bg-[var(--accent-hover)]"
              disabled={
                !file ||
                Boolean(validationError) ||
                (mode === "update" && !targetDoc)
              }
              onClick={() => void startUpload()}
            >
              {mode === "update" ? (
                <>
                  <RefreshCw className="h-4 w-4" />
                  Confirm update
                </>
              ) : (
                <>
                  <Upload className="h-4 w-4" />
                  Upload document
                </>
              )}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
