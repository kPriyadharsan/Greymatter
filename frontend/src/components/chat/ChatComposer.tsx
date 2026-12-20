import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp, Check, ChevronDown, FileText, Layers, Square, X } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { BRAND_STORAGE_KEYS } from "@/lib/brand";
import { cn } from "@/lib/format";
import type { DocumentSummary } from "@/types/api";


interface ChatComposerProps {
  isStreaming: boolean;
  documents: DocumentSummary[];
  selectedDocIds: string[];
  onChangeSelectedDocIds: (docIds: string[]) => void;
  onSend: (question: string) => void;
  onStop: () => void;
  requireAuth?: () => boolean;
  disabled?: boolean;
  externalDraft?: string | null;
  onClearExternalDraft?: () => void;
}

export function ChatComposer({
  isStreaming,
  documents,
  selectedDocIds,
  onChangeSelectedDocIds,
  onSend,
  onStop,
  requireAuth,
  disabled = false,
  externalDraft,
  onClearExternalDraft,
}: ChatComposerProps) {
  const [value, setValue] = useState(() => {
    if (typeof window === "undefined") return "";
    return (
      window.sessionStorage.getItem(BRAND_STORAGE_KEYS.pendingQuestion) ??
      window.sessionStorage.getItem(BRAND_STORAGE_KEYS.legacyPendingQuestion) ??
      ""
    );
  });
  const [pickerOpen, setPickerOpen] = useState(false);
  const pickerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (externalDraft) {
      setValue(externalDraft);
      onClearExternalDraft?.();
    }
  }, [externalDraft, onClearExternalDraft]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (value.trim()) {
      window.sessionStorage.setItem(BRAND_STORAGE_KEYS.pendingQuestion, value);
      window.sessionStorage.removeItem(BRAND_STORAGE_KEYS.legacyPendingQuestion);
    } else {
      window.sessionStorage.removeItem(BRAND_STORAGE_KEYS.pendingQuestion);
      window.sessionStorage.removeItem(BRAND_STORAGE_KEYS.legacyPendingQuestion);
    }
  }, [value]);

  useEffect(() => {
    if (!pickerOpen) return;
    const onDocClick = (event: MouseEvent) => {
      if (pickerRef.current && !pickerRef.current.contains(event.target as Node)) {
        setPickerOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [pickerOpen]);

  const toggleDoc = (docId: string) => {
    if (selectedDocIds.includes(docId)) {
      onChangeSelectedDocIds(selectedDocIds.filter((id) => id !== docId));
    } else {
      onChangeSelectedDocIds([...selectedDocIds, docId]);
    }
  };

  const selectedDocs = documents.filter((d) => selectedDocIds.includes(d.doc_id));
  const scopeLabel =
    selectedDocs.length === 0
      ? "All documents"
      : selectedDocs.length === 1
        ? selectedDocs[0].title || selectedDocs[0].filename
        : `${selectedDocs.length} documents selected`;

  const submit = () => {
    const trimmed = value.trim();
    if (!trimmed || isStreaming || disabled) return;
    if (requireAuth && !requireAuth()) {
      return;
    }
    onSend(trimmed);
    setValue("");
    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem(BRAND_STORAGE_KEYS.pendingQuestion);
      window.sessionStorage.removeItem(BRAND_STORAGE_KEYS.legacyPendingQuestion);
    }
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    submit();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-2.5">
      {/* Document Scope Bar */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative" ref={pickerRef}>
          <button
            type="button"
            onClick={() => setPickerOpen((prev) => !prev)}
            className={cn(
              "inline-flex h-8 max-w-[280px] items-center gap-1.5 rounded-full border px-3 text-[12px] font-medium transition-colors",
              selectedDocs.length > 0
                ? "border-[var(--brand-border)] bg-[var(--brand-soft)]/60 text-[var(--brand)]"
                : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text)]",
            )}
            aria-expanded={pickerOpen}
            aria-label="Choose documents to search"
          >
            {selectedDocs.length > 0 ? (
              <FileText className="h-3.5 w-3.5 shrink-0" />
            ) : (
              <Layers className="h-3.5 w-3.5 shrink-0" />
            )}
            <span className="truncate">{scopeLabel}</span>
            <ChevronDown className="h-3.5 w-3.5 shrink-0 opacity-70" />
          </button>

          {pickerOpen && (
            <div className="absolute bottom-full left-0 z-30 mb-2 w-72 rounded-[16px] border border-[var(--border)] bg-[var(--surface)] p-2 shadow-xl">
              <button
                type="button"
                onClick={() => {
                  onChangeSelectedDocIds([]);
                  setPickerOpen(false);
                }}
                className={cn(
                  "flex w-full items-center justify-between gap-2 rounded-[10px] px-3 py-2 text-left text-[13px] transition-colors",
                  selectedDocIds.length === 0
                    ? "bg-[var(--brand-soft)]/70 font-medium text-[var(--brand)]"
                    : "text-[var(--text)] hover:bg-[var(--surface-hover)]",
                )}
              >
                <span className="inline-flex items-center gap-2">
                  <Layers className="h-3.5 w-3.5" />
                  All documents
                </span>
                {selectedDocIds.length === 0 && <Check className="h-3.5 w-3.5" />}
              </button>

              {documents.length > 0 && (
                <>
                  <div className="my-1.5 border-t border-[var(--row-divider)]" />
                  <div className="max-h-56 space-y-0.5 overflow-y-auto">
                    {documents.map((doc) => {
                      const checked = selectedDocIds.includes(doc.doc_id);
                      return (
                        <button
                          key={doc.doc_id}
                          type="button"
                          onClick={() => toggleDoc(doc.doc_id)}
                          className={cn(
                            "flex w-full items-center justify-between gap-2 rounded-[10px] px-3 py-2 text-left text-[13px] transition-colors",
                            checked
                              ? "bg-[var(--brand-soft)]/50 font-medium text-[var(--text)]"
                              : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]",
                          )}
                        >
                          <span className="flex min-w-0 items-center gap-2">
                            <FileText className="h-3.5 w-3.5 shrink-0" />
                            <span className="truncate">{doc.title || doc.filename}</span>
                          </span>
                          {checked && <Check className="h-3.5 w-3.5 shrink-0 text-[var(--brand)]" />}
                        </button>
                      );
                    })}
                  </div>
                </>
              )}
            </div>
          )}
        </div>

        {/* Clear selected doc pill */}
        {selectedDocs.length > 0 && (
          <button
            type="button"
            onClick={() => onChangeSelectedDocIds([])}
            className="inline-flex h-7 items-center gap-1 rounded-full px-2 text-[12px] text-[var(--text-secondary)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <X className="h-3 w-3" />
            Search all instead
          </button>
        )}
      </div>

      {/* Main composer */}
      <div className="flex items-end gap-2 rounded-[18px] border border-[var(--border)] bg-[var(--surface)] p-2.5 shadow-xs transition-colors focus-within:border-[var(--brand)]/60">
        <textarea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={1}
          disabled={disabled}
          placeholder={
            disabled
              ? "Upload a document to start asking questions..."
              : "Ask anything about your documents..."
          }
          aria-label="Ask anything about your documents"
          className="max-h-40 min-h-[40px] flex-1 resize-none bg-transparent px-2 py-2 text-[15px] text-[var(--text)] placeholder:text-[var(--text-muted)] focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
        />

        {isStreaming ? (
          <Button
            type="button"
            variant="danger"
            size="icon"
            className="h-10 w-10 shrink-0 rounded-full"
            onClick={onStop}
            aria-label="Stop generating"
            title="Stop generating"
          >
            <Square className="h-3.5 w-3.5 fill-current" />
          </Button>
        ) : (
          <Button
            type="submit"
            variant="primary"
            size="icon"
            className="h-10 w-10 shrink-0 rounded-full bg-[var(--brand)] text-white hover:bg-[var(--accent-hover)] disabled:opacity-40"
            disabled={disabled || !value.trim()}
            aria-label="Send question"
            title="Send (Enter)"
          >
            <ArrowUp className="h-4 w-4" />
          </Button>
        )}
      </div>
    </form>
  );
}
