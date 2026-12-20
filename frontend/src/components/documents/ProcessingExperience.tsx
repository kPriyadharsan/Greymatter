import { AlertCircle, ArrowRight, Check, Clock, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { cn, formatBytes } from "@/lib/format";
import type { DocumentUploadResponse } from "@/types/api";

export type ProcessingPhase = "uploading" | "processing" | "done" | "error";

interface ProcessingStageDef {
  id: number;
  title: string;
  description: string;
}

const PROCESSING_STAGES: readonly ProcessingStageDef[] = [
  {
    id: 1,
    title: "Uploading your document",
    description: "We're securely adding your file to your library.",
  },
  {
    id: 2,
    title: "Reading your document",
    description: "We're going through its pages and understanding its contents.",
  },
  {
    id: 3,
    title: "Organizing the information",
    description: "We're organizing the document so relevant information can be found easily.",
  },
  {
    id: 4,
    title: "Making it searchable",
    description: "We're preparing your document for accurate AI-powered answers.",
  },
  {
    id: 5,
    title: "Ready to explore",
    description: "Your document is ready. You can now ask questions about it.",
  },
] as const;

interface ProcessingExperienceProps {
  phase: ProcessingPhase;
  filename: string;
  fileSize?: number;
  uploadProgress: number; // Real byte transfer progress (0..100)
  result?: DocumentUploadResponse | null;
  errorMessage?: string | null;
  retryable?: boolean;
  retryAfterSeconds?: number;
  onRetry?: () => void;
  onAskQuestion: () => void;
  onViewLibrary: () => void;
  onUploadAnother?: () => void;
}

export function ProcessingExperience({
  phase,
  filename,
  fileSize,
  uploadProgress,
  result,
  errorMessage,
  retryable = true,
  retryAfterSeconds = 0,
  onRetry,
  onAskQuestion,
  onViewLibrary,
  onUploadAnother,
}: ProcessingExperienceProps) {
  const isUploading = phase === "uploading";
  const isProcessing = phase === "processing";
  const isDone = phase === "done";
  const isError = phase === "error";

  // Honest stage mapping: never mark stages 2-4 complete before backend confirms success.
  const getStageState = (stageId: number): "completed" | "active" | "pending" => {
    if (isDone) return "completed";
    if (isError) {
      if (stageId === 1 && uploadProgress >= 100) return "completed";
      return "pending";
    }
    if (isUploading) {
      return stageId === 1 ? "active" : "pending";
    }
    // Server is processing (single request handles read -> organize -> make searchable)
    if (stageId === 1) return "completed";
    if (stageId === 2) return "active";
    return "pending";
  };

  return (
    <div
      className="rounded-[18px] border border-[var(--border)] bg-[var(--surface)] p-6 sm:p-8"
      role="status"
      aria-live="polite"
    >
      {/* Header */}
      {isDone ? (
        <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-[var(--success-soft)] text-[var(--success)]">
            <svg
              viewBox="0 0 24 24"
              className="h-6 w-6"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M5 13l4 4L19 7" className="check-draw" />
            </svg>
          </div>
          <div className="min-w-0">
            <h2 className="text-[22px] font-semibold tracking-tight text-[var(--text)]">
              Your document is ready!
            </h2>
            <p className="mt-1 text-[14px] text-[var(--text-secondary)]">
              You can now explore your document and ask questions about its contents.
            </p>
          </div>
        </div>
      ) : isError ? (
        <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-[var(--warning-soft)] text-[var(--warning)]">
            <AlertCircle className="h-6 w-6" />
          </div>
          <div className="min-w-0">
            <h2 className="text-[22px] font-semibold tracking-tight text-[var(--text)]">
              We couldn't finish preparing your document.
            </h2>
            <p className="mt-1 text-[14px] text-[var(--text-secondary)]">
              {errorMessage || "Your document hasn't been fully prepared. Please try again."}
            </p>
          </div>
        </div>
      ) : (
        <div>
          <h2 className="text-[22px] font-semibold tracking-tight text-[var(--text)]">
            Getting your document ready
          </h2>
          <p className="mt-1 text-[14px] text-[var(--text-secondary)]">
            We're preparing your document so you can search it and ask questions. This may take a
            little while.
          </p>
        </div>
      )}

      {/* Selected file pill */}
      <div className="mt-5 flex flex-wrap items-center justify-between gap-2 rounded-[12px] border border-[var(--border)] bg-[var(--surface-muted)] px-3.5 py-2.5">
        <span className="min-w-0 truncate text-[13px] font-medium text-[var(--text)]" title={filename}>
          {filename}
        </span>
        <div className="flex shrink-0 items-center gap-3 text-[12px] text-[var(--text-secondary)] tabular-nums">
          {fileSize != null && <span>{formatBytes(fileSize)}</span>}
          {isUploading && (
            <span className="font-medium text-[var(--brand)]">{uploadProgress}%</span>
          )}
          {isProcessing && (
            <span className="font-medium text-[var(--brand)]">Preparing your document…</span>
          )}
          {isDone && result && (
            <span className="font-medium text-[var(--success)]">
              {result.status === "skipped"
                ? "Already in library"
                : `${result.chunk_count} chunk${result.chunk_count === 1 ? "" : "s"}`}
            </span>
          )}
        </div>
      </div>

      {/* Honest Progress Bar */}
      <div className="mt-4 h-2 w-full overflow-hidden rounded-full bg-[var(--surface-hover)]">
        {isUploading ? (
          <div
            className="progress-sheen h-full rounded-full transition-[width] duration-200 ease-out"
            style={{ width: `${Math.max(4, uploadProgress)}%` }}
          />
        ) : isProcessing ? (
          <div className="progress-indeterminate h-full w-1/3 rounded-full bg-gradient-to-r from-[#2563EB] via-[#38BDF8] to-[#2563EB]" />
        ) : isDone ? (
          <div className="h-full w-full rounded-full bg-[var(--success)] transition-all duration-300" />
        ) : (
          <div className="h-full w-1/4 rounded-full bg-[var(--warning)]/70" />
        )}
      </div>

      {/* Stages */}
      <ol className="mt-6 space-y-3.5">
        {PROCESSING_STAGES.map((stage) => {
          const state = getStageState(stage.id);
          return (
            <li key={stage.id} className="flex items-start gap-3">
              <div
                className={cn(
                  "mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border transition-colors duration-200",
                  state === "completed"
                    ? "border-[var(--success)] bg-[var(--success)] text-white"
                    : state === "active"
                      ? "border-[var(--brand)] bg-[var(--brand-soft)]"
                      : "border-[var(--border-strong)] bg-[var(--surface)]",
                )}
              >
                {state === "completed" ? (
                  <Check className="h-3 w-3" strokeWidth={2.5} />
                ) : state === "active" ? (
                  <span className="h-2 w-2 animate-pulse rounded-full bg-[var(--brand)]" />
                ) : (
                  <span className="h-1.5 w-1.5 rounded-full bg-[var(--border-strong)]" />
                )}
              </div>
              <div className="min-w-0">
                <p
                  className={cn(
                    "text-[14px] font-medium leading-tight",
                    state === "completed" || state === "active"
                      ? "text-[var(--text)]"
                      : "text-[var(--text-muted)]",
                  )}
                >
                  {stage.title}
                </p>
                <p className="mt-0.5 text-[13px] text-[var(--text-secondary)]">
                  {stage.description}
                </p>
              </div>
            </li>
          );
        })}
      </ol>

      {/* Actions */}
      {isDone && (
        <div className="mt-7 flex flex-wrap items-center gap-2.5 border-t border-[var(--row-divider)] pt-5">
          <Button
            variant="primary"
            size="sm"
            className="rounded-full bg-[var(--brand)] px-5 text-white hover:bg-[var(--accent-hover)]"
            onClick={onAskQuestion}
          >
            Ask a question
            <ArrowRight className="h-3.5 w-3.5" />
          </Button>
          <Button
            variant="secondary"
            size="sm"
            className="rounded-full px-5"
            onClick={onViewLibrary}
          >
            View document
          </Button>
          {onUploadAnother && (
            <Button
              variant="ghost"
              size="sm"
              className="rounded-full px-4 text-[var(--text-secondary)]"
              onClick={onUploadAnother}
            >
              Upload another
            </Button>
          )}
        </div>
      )}

      {isError && (
        <div className="mt-7 flex flex-wrap items-center gap-2.5 border-t border-[var(--row-divider)] pt-5">
          {retryable && onRetry && (
            <Button
              variant="primary"
              size="sm"
              className="rounded-full bg-[var(--brand)] px-5 text-white hover:bg-[var(--accent-hover)]"
              disabled={retryAfterSeconds > 0}
              onClick={onRetry}
            >
              {retryAfterSeconds > 0 ? (
                <>
                  <Clock className="h-3.5 w-3.5" />
                  Retry in {retryAfterSeconds}s
                </>
              ) : (
                <>
                  <RotateCcw className="h-3.5 w-3.5" />
                  Retry
                </>
              )}
            </Button>
          )}
          <Button
            variant="secondary"
            size="sm"
            className="rounded-full px-5"
            onClick={onViewLibrary}
          >
            Back to My Library
          </Button>
        </div>
      )}
    </div>
  );
}
