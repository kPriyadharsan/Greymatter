import { useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import { ArrowLeft, FileText, FileUp, Upload } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  ProcessingExperience,
  type ProcessingPhase,
} from "@/components/documents/ProcessingExperience";
import { Button } from "@/components/ui/Button";
import { useAuth } from "@/contexts/AuthContext";
import { useDocuments } from "@/hooks/useDocuments";
import { ALLOWED_EXTENSIONS, CLIENT_MAX_FILE_BYTES } from "@/lib/env";
import { cn, formatBytes } from "@/lib/format";
import { ApiError, uploadDocument, uploadDocumentVersion } from "@/services/api";
import type { DocumentUploadResponse } from "@/types/api";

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
  const [searchParams] = useSearchParams();
  const { isAuthenticated, openSignInModal } = useAuth();
  const inputRef = useRef<HTMLInputElement>(null);

  const isUpdateMode = searchParams.get("mode") === "update";
  const targetDocId = searchParams.get("docId") ?? "";

  const { documents } = useDocuments({
    limit: 200,
    enabled: isAuthenticated && isUpdateMode && Boolean(targetDocId),
  });

  const targetDoc = useMemo(
    () => documents.find((d) => d.doc_id === targetDocId) ?? null,
    [documents, targetDocId],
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

  // Cooldown countdown (manual retry only)
  useEffect(() => {
    if (retryAfterSeconds <= 0) return;
    const timer = window.setInterval(() => {
      setRetryAfterSeconds((prev) => Math.max(0, prev - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [retryAfterSeconds]);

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
        title: isUpdateMode && targetDoc ? targetDoc.title || targetDoc.filename : deriveTitle(file.name),
        onProgress: (percent: number) => {
          setUploadProgress(percent);
          if (percent >= 100) {
            setPhase("processing");
          }
        },
      };

      const res =
        isUpdateMode && targetDocId
          ? await uploadDocumentVersion(targetDocId, payload)
          : await uploadDocument(payload);

      setUploadProgress(100);
      setResult(res);
      setPhase("done");
      onMutated();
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

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6 lg:py-16">
      <button
        type="button"
        onClick={() => navigate("/")}
        className="mb-6 inline-flex items-center gap-1.5 text-[13px] font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text)]"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Dashboard
      </button>

      <div className="mb-8">
        <h1 className="text-[32px] font-semibold tracking-tight text-[var(--text)] sm:text-[36px]">
          {isUpdateMode ? "Update document" : "Upload a document"}
        </h1>
        <p className="mt-2 text-[15px] text-[var(--text-secondary)]">
          {isUpdateMode && targetDoc
            ? `Upload a newer file for "${targetDoc.title || targetDoc.filename}".`
            : "Add a PDF, TXT, or Markdown file to your library."}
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
          onAskQuestion={() => navigate("/assistant")}
          onViewLibrary={() => navigate("/knowledge-base")}
          onUploadAnother={isUpdateMode ? undefined : resetForm}
        />
      ) : (
        <div className="space-y-5">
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
              "flex min-h-[260px] flex-col items-center justify-center rounded-[18px] border border-dashed px-6 py-12 text-center transition-colors duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--brand)]",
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
                <p className="truncate text-[15px] font-medium text-[var(--text)]" title={file.name}>
                  {file.name}
                </p>
                <p className="text-[13px] text-[var(--text-secondary)] tabular-nums">
                  {formatBytes(file.size)} · Click to choose a different file
                </p>
              </div>
            ) : (
              <div className="space-y-1.5">
                <p className="text-[15px] font-medium text-[var(--text)]">
                  Drop your file here, or click to browse
                </p>
                <p className="text-[13px] text-[var(--text-secondary)]">
                  PDF, TXT, or MD up to {formatBytes(CLIENT_MAX_FILE_BYTES)}
                </p>
              </div>
            )}
          </div>

          {validationError && (
            <p className="text-[13px] text-[var(--danger)]" role="alert">
              {validationError}
            </p>
          )}

          <div className="flex flex-wrap items-center justify-end gap-3">
            {file && (
              <Button
                variant="ghost"
                size="md"
                className="rounded-full"
                onClick={resetForm}
              >
                Clear
              </Button>
            )}
            <Button
              variant="primary"
              size="md"
              className="rounded-full bg-[var(--brand)] px-6 text-white hover:bg-[var(--accent-hover)]"
              disabled={!file || Boolean(validationError)}
              onClick={() => void startUpload()}
            >
              <Upload className="h-4 w-4" />
              {isUpdateMode ? "Upload updated version" : "Upload document"}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
