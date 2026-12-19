import { Fragment, useState, type ReactNode } from "react";
import { AlertCircle, AlertTriangle, Bot, User } from "lucide-react";
import { CitationList } from "@/components/chat/CitationList";
import { cn } from "@/lib/format";
import type { ChatMessage } from "@/types/api";

function renderWithInlineCitations(
  text: string,
  validatedIndices: Set<number>,
  invalidIndices: Set<number>,
  onSelectCitation: (index: number) => void,
): ReactNode[] {
  const parts = text.split(/(\[\d+\])/g);
  return parts.map((part, idx) => {
    const match = /^\[(\d+)\]$/.exec(part);
    if (match) {
      const num = Number(match[1]);
      if (validatedIndices.has(num)) {
        return (
          <button
            key={idx}
            type="button"
            onClick={() => onSelectCitation(num)}
            className="mx-0.5 inline-flex items-center rounded bg-[var(--brand-soft)] px-1 py-0.5 font-mono text-[11px] font-medium text-[var(--brand)] align-baseline hover:underline"
            title={`Inspect verified source [${num}]`}
          >
            [{num}]
          </button>
        );
      }
      if (invalidIndices.has(num)) {
        return (
          <span
            key={idx}
            className="mx-0.5 inline-flex items-center rounded bg-[var(--warning-soft)] px-1 py-0.5 font-mono text-[11px] font-medium text-[var(--warning)] align-baseline line-through decoration-[var(--warning)]/60"
            title={`Unverified citation [${num}] — does not match any retrieved source`}
          >
            [{num}]
          </span>
        );
      }
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });
}

export function MessageBubble({ message }: { message: ChatMessage }) {
  const [activeCitation, setActiveCitation] = useState<number | null>(null);
  const isUser = message.role === "user";

  // Only allow citation clicks after validation finishes and index matches a retrieved source.
  const sourceIndices = new Set((message.sources ?? []).map((s) => s.index));
  const validatedIndices = new Set(
    !message.isStreaming
      ? (message.citedIndices ?? []).filter((idx) => sourceIndices.has(idx))
      : [],
  );
  const invalidIndices = new Set(!message.isStreaming ? (message.invalidCitationIndices ?? []) : []);

  return (
    <div className={cn("flex gap-3", isUser ? "justify-end" : "justify-start")}>
      {!isUser && (
        <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)]">
          <Bot className="h-4 w-4" />
        </div>
      )}

      <div
        className={cn(
          "min-w-0 max-w-[85%] rounded-xl px-4 py-3 text-sm leading-relaxed sm:max-w-[78%]",
          isUser
            ? "bg-[var(--accent)] text-[var(--accent-fg)]"
            : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text)]",
        )}
      >
        {message.content ? (
          <div className="whitespace-pre-wrap break-words">
            {isUser
              ? message.content
              : renderWithInlineCitations(
                  message.content,
                  validatedIndices,
                  invalidIndices,
                  (idx) => setActiveCitation((prev) => (prev === idx ? null : idx)),
                )}
            {message.isStreaming && (
              <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-[var(--brand)] align-middle" />
            )}
          </div>
        ) : message.isStreaming ? (
          <span className="text-xs text-[var(--text-muted)]">Retrieving context…</span>
        ) : null}

        {!isUser && !message.isStreaming && message.citationWarning && (
          <div className="mt-2 flex items-start gap-2 rounded-lg border border-[var(--warning)]/25 bg-[var(--warning-soft)] px-3 py-2 text-xs text-[var(--warning)]">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{message.citationWarning}</span>
          </div>
        )}

        {message.error && (
          <div className="mt-2 flex items-start gap-2 rounded-lg border border-[var(--danger)]/25 bg-[var(--danger-soft)] px-3 py-2 text-xs text-[var(--danger)]">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{message.error}</span>
          </div>
        )}

        {!isUser && message.sources && message.sources.length > 0 && (
          <CitationList
            sources={message.sources}
            citedIndices={validatedIndices}
            validated={!message.isStreaming && message.citationStatus !== undefined}
            activeCitationIndex={activeCitation}
            onSelectCitation={setActiveCitation}
          />
        )}

        {!isUser && !message.isStreaming && (message.model || message.latencyMs != null) && (
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[var(--text-muted)] tabular-nums">
            {message.model && <span>{message.model}</span>}
            {message.latencyMs != null && <span>{message.latencyMs}ms</span>}
            {message.usage &&
              (message.usage.input_tokens != null || message.usage.output_tokens != null) && (
                <span>
                  {message.usage.input_tokens ?? "—"} in / {message.usage.output_tokens ?? "—"} out
                  tokens
                </span>
              )}
          </div>
        )}
      </div>

      {isUser && (
        <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[var(--surface-muted)] text-[var(--text-secondary)]">
          <User className="h-4 w-4" />
        </div>
      )}
    </div>
  );
}
