import { useEffect, useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp, SlidersHorizontal, Square } from "lucide-react";
import { Button } from "@/components/ui/Button";

const DRAFT_STORAGE_KEY = "psychobos_pending_question";

interface ChatComposerProps {
  isStreaming: boolean;
  onSend: (question: string, options: { topK: number; tag?: string }) => void;
  onStop: () => void;
  availableTags: string[];
  requireAuth?: () => boolean;
}

export function ChatComposer({
  isStreaming,
  onSend,
  onStop,
  availableTags,
  requireAuth,
}: ChatComposerProps) {
  const [value, setValue] = useState(() => {
    if (typeof window === "undefined") return "";
    return window.sessionStorage.getItem(DRAFT_STORAGE_KEY) ?? "";
  });
  const [topK, setTopK] = useState(5);
  const [selectedTag, setSelectedTag] = useState("");
  const [showFilters, setShowFilters] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (value.trim()) {
      window.sessionStorage.setItem(DRAFT_STORAGE_KEY, value);
    } else {
      window.sessionStorage.removeItem(DRAFT_STORAGE_KEY);
    }
  }, [value]);

  const submit = () => {
    const trimmed = value.trim();
    if (!trimmed || isStreaming) return;
    if (requireAuth && !requireAuth()) {
      // Draft remains saved in sessionStorage; never auto-submitted after sign-in.
      return;
    }
    onSend(trimmed, { topK, tag: selectedTag || undefined });
    setValue("");
    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem(DRAFT_STORAGE_KEY);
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
    <form onSubmit={handleSubmit} className="space-y-2">
      {showFilters && (
        <div className="flex flex-wrap items-center gap-4 rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] px-3.5 py-2 text-xs">
          <label className="flex items-center gap-2 text-[var(--text-secondary)]">
            <span>Top K</span>
            <select
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-1 text-xs text-[var(--text)] focus:border-[var(--brand)] focus:outline-none"
            >
              {[3, 5, 8, 10].map((k) => (
                <option key={k} value={k}>
                  {k} chunks
                </option>
              ))}
            </select>
          </label>

          <label className="flex items-center gap-2 text-[var(--text-secondary)]">
            <span>Tag filter</span>
            <select
              value={selectedTag}
              onChange={(e) => setSelectedTag(e.target.value)}
              className="rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-1 text-xs text-[var(--text)] focus:border-[var(--brand)] focus:outline-none"
            >
              <option value="">All documents</option>
              {availableTags.map((tag) => (
                <option key={tag} value={tag}>
                  {tag}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      <div className="flex items-end gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-2 shadow-sm focus-within:border-[var(--border-strong)]">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={() => setShowFilters((prev) => !prev)}
          aria-label="Toggle retrieval filters"
          title="Retrieval options"
          className={selectedTag ? "text-[var(--brand)]" : undefined}
        >
          <SlidersHorizontal className="h-4 w-4" />
        </Button>

        <textarea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={1}
          placeholder="Ask a question about your indexed documents…"
          aria-label="Question input"
          className="max-h-36 min-h-[36px] flex-1 resize-none bg-transparent py-1.5 text-sm text-[var(--text)] placeholder:text-[var(--text-muted)] focus:outline-none"
        />

        {isStreaming ? (
          <Button
            type="button"
            variant="danger"
            size="icon"
            onClick={onStop}
            aria-label="Stop streaming"
            title="Stop generating"
          >
            <Square className="h-3.5 w-3.5 fill-current" />
          </Button>
        ) : (
          <Button
            type="submit"
            variant="primary"
            size="icon"
            disabled={!value.trim()}
            aria-label="Send question"
            title="Send (Enter)"
          >
            <ArrowUp className="h-4 w-4" />
          </Button>
        )}
      </div>

      <p className="text-[11px] text-[var(--text-muted)]">
        Enter to send · Shift+Enter for new line · Conversations are persisted in PostgreSQL.
      </p>
    </form>
  );
}
