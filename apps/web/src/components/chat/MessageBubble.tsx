import { Fragment, useState, type ReactNode } from "react";
import { AlertCircle, AlertTriangle, Sparkles } from "lucide-react";
import { CitationList } from "@/components/chat/CitationList";
import type { ChatMessage } from "@/types/api";

function renderInlineFormatting(
  text: string,
  validatedIndices: Set<number>,
  invalidIndices: Set<number>,
  onSelectCitation: (index: number) => void,
  keyPrefix: string,
): ReactNode[] {
  // Split safely on bold (**...**) and bracketed citation tokens ([1])
  const tokens = text.split(/(\*\*[^*\n]+\*\*|\[\d+\])/g);
  return tokens.map((token, idx) => {
    const key = `${keyPrefix}-${idx}`;
    if (token.startsWith("**") && token.endsWith("**") && token.length > 4) {
      const inner = token.slice(2, -2);
      return (
        <strong key={key} className="font-semibold text-[var(--text)]">
          {renderInlineFormatting(inner, validatedIndices, invalidIndices, onSelectCitation, key)}
        </strong>
      );
    }
    const citeMatch = /^\[(\d+)\]$/.exec(token);
    if (citeMatch) {
      const num = Number(citeMatch[1]);
      if (validatedIndices.has(num)) {
        return (
          <button
            key={key}
            type="button"
            onClick={() => onSelectCitation(num)}
            className="mx-0.5 inline-flex items-center rounded bg-[var(--brand-soft)] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[var(--brand)] align-baseline transition-colors hover:bg-[var(--brand-border)]"
            title={`View source [${num}]`}
          >
            [{num}]
          </button>
        );
      }
      if (invalidIndices.has(num)) {
        return (
          <span
            key={key}
            className="mx-0.5 inline-flex items-center rounded bg-[var(--warning-soft)] px-1 py-0.5 font-mono text-[11px] font-medium text-[var(--warning)] align-baseline line-through decoration-[var(--warning)]/60"
            title={`Reference [${num}] could not be matched to a source`}
          >
            [{num}]
          </span>
        );
      }
    }
    return <Fragment key={key}>{token}</Fragment>;
  });
}

function renderFormattedAnswer(
  content: string,
  validatedIndices: Set<number>,
  invalidIndices: Set<number>,
  onSelectCitation: (index: number) => void,
): ReactNode[] {
  const lines = content.split(/\r?\n/);
  const nodes: ReactNode[] = [];
  let listItems: { ordered: boolean; text: string; key: string }[] = [];

  const flushList = (flushKey: string) => {
    if (listItems.length === 0) return;
    const isOrdered = listItems[0].ordered;
    const items = listItems.map((item) => (
      <li key={item.key} className="leading-[1.7] text-[var(--text-body)]">
        {renderInlineFormatting(
          item.text,
          validatedIndices,
          invalidIndices,
          onSelectCitation,
          item.key,
        )}
      </li>
    ));
    nodes.push(
      isOrdered ? (
        <ol key={flushKey} className="my-2 list-decimal space-y-1.5 pl-5">
          {items}
        </ol>
      ) : (
        <ul key={flushKey} className="my-2 list-disc space-y-1.5 pl-5">
          {items}
        </ul>
      ),
    );
    listItems = [];
  };

  lines.forEach((rawLine, index) => {
    const line = rawLine.trim();
    const key = `line-${index}`;

    if (!line) {
      flushList(`flush-${index}`);
      return;
    }

    const headingMatch = /^(#{1,3})\s+(.+)$/.exec(line);
    if (headingMatch) {
      flushList(`flush-h-${index}`);
      const level = headingMatch[1].length;
      const headingText = headingMatch[2];
      nodes.push(
        <h3
          key={key}
          className={
            level === 1
              ? "mt-4 mb-1.5 text-[18px] font-semibold tracking-tight text-[var(--text)]"
              : level === 2
                ? "mt-4 mb-1.5 text-[16px] font-semibold tracking-tight text-[var(--text)]"
                : "mt-3 mb-1 text-[15px] font-semibold text-[var(--text)]"
          }
        >
          {renderInlineFormatting(
            headingText,
            validatedIndices,
            invalidIndices,
            onSelectCitation,
            key,
          )}
        </h3>,
      );
      return;
    }

    const bulletMatch = /^[-*•]\s+(.+)$/.exec(line);
    if (bulletMatch) {
      if (listItems.length > 0 && listItems[0].ordered) flushList(`flush-b-${index}`);
      listItems.push({ ordered: false, text: bulletMatch[1], key });
      return;
    }

    const orderedMatch = /^\d+\.\s+(.+)$/.exec(line);
    if (orderedMatch) {
      if (listItems.length > 0 && !listItems[0].ordered) flushList(`flush-o-${index}`);
      listItems.push({ ordered: true, text: orderedMatch[1], key });
      return;
    }

    flushList(`flush-p-${index}`);
    nodes.push(
      <p key={key} className="my-2 leading-[1.7] text-[var(--text-body)] first:mt-0">
        {renderInlineFormatting(line, validatedIndices, invalidIndices, onSelectCitation, key)}
      </p>,
    );
  });

  flushList("flush-end");
  return nodes;
}

/**
 * Editorial research-workspace response layout (avoids generic chatbot bubble styling).
 */
export function MessageBubble({
  message,
  availableDocIds,
}: {
  message: ChatMessage;
  availableDocIds?: Set<string>;
}) {
  const [activeCitation, setActiveCitation] = useState<number | null>(null);
  const isUser = message.role === "user";

  const sourceIndices = new Set((message.sources ?? []).map((s) => s.index));
  const validatedIndices = new Set(
    !message.isStreaming
      ? (message.citedIndices ?? []).filter((idx) => sourceIndices.has(idx))
      : [],
  );
  const invalidIndices = new Set(!message.isStreaming ? (message.invalidCitationIndices ?? []) : []);

  if (isUser) {
    return (
      <div className="pt-4 first:pt-0">
        <div className="inline-block max-w-full rounded-[14px] border border-[var(--border)] bg-[var(--surface-muted)] px-4 py-2.5 text-[15px] font-medium leading-relaxed text-[var(--text)]">
          <p className="whitespace-pre-wrap break-words">{message.content}</p>
        </div>
      </div>
    );
  }

  return (
    <article className="border-b border-[var(--row-divider)] pb-6 last:border-b-0">
      <div className="mb-2.5 flex items-center gap-2">
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[var(--ai-soft)] text-[var(--ai-accent)]">
          <Sparkles className="h-3.5 w-3.5" />
        </span>
        <span className="text-[12px] font-semibold tracking-wide text-[var(--text-secondary)]">
          Answer
        </span>
      </div>

      <div className="text-[15px] break-words">
        {message.content ? (
          <div>
            {renderFormattedAnswer(
              message.content,
              validatedIndices,
              invalidIndices,
              (idx) => setActiveCitation((prev) => (prev === idx ? null : idx)),
            )}
            {message.isStreaming && (
              <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-[var(--ai-accent)] align-middle" />
            )}
          </div>
        ) : message.isStreaming ? (
          <p className="text-[14px] text-[var(--text-secondary)]">
            Searching your selected documents…
          </p>
        ) : null}

        {!message.isStreaming && message.citationWarning && (
          <div className="mt-3 flex items-start gap-2 rounded-[10px] border border-[var(--warning)]/25 bg-[var(--warning-soft)] px-3.5 py-2.5 text-[13px] text-[var(--warning)]">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{message.citationWarning}</span>
          </div>
        )}

        {message.error && (
          <div className="mt-3 flex items-start gap-2 rounded-[10px] border border-[var(--danger)]/25 bg-[var(--danger-soft)] px-3.5 py-2.5 text-[13px] text-[var(--danger)]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{message.error}</span>
          </div>
        )}

        {message.sources && message.sources.length > 0 && (
          <CitationList
            sources={message.sources}
            citedIndices={validatedIndices}
            validated={!message.isStreaming && message.citationStatus !== undefined}
            activeCitationIndex={activeCitation}
            onSelectCitation={setActiveCitation}
            availableDocIds={availableDocIds}
          />
        )}
      </div>
    </article>
  );
}
