import { useState } from "react";
import { Check, ChevronDown, ChevronUp, FileText } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { cn, truncateId } from "@/lib/format";
import type { SourceCitation } from "@/types/api";

interface CitationListProps {
  sources: SourceCitation[];
  citedIndices: Set<number>;
  validated: boolean;
  activeCitationIndex: number | null;
  onSelectCitation: (index: number | null) => void;
}

export function CitationList({
  sources,
  citedIndices,
  validated,
  activeCitationIndex,
  onSelectCitation,
}: CitationListProps) {
  const [expandedAll, setExpandedAll] = useState(false);

  if (sources.length === 0) return null;

  const citedCount = sources.filter((s) => citedIndices.has(s.index)).length;

  return (
    <div className="mt-3 space-y-2 border-t border-[var(--border)] pt-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
          {validated
            ? `${citedCount} cited · ${sources.length} retrieved`
            : `Retrieved sources (${sources.length})`}
        </span>
        <button
          type="button"
          onClick={() => setExpandedAll((prev) => !prev)}
          className="inline-flex items-center gap-1 text-[11px] text-[var(--text-muted)] hover:text-[var(--text)]"
        >
          {expandedAll ? "Collapse" : "Inspect all"}
          {expandedAll ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
        </button>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {sources.map((src) => {
          const isActive = activeCitationIndex === src.index;
          const isCited = citedIndices.has(src.index);
          return (
            <button
              key={src.source_id || `${src.doc_id}-${src.chunk_index}`}
              type="button"
              onClick={() => onSelectCitation(isActive ? null : src.index)}
              className={cn(
                "inline-flex max-w-full items-center gap-1.5 rounded-md border px-2 py-1 text-left text-[11px] transition-colors duration-150",
                isActive
                  ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)]"
                  : isCited
                    ? "border-[var(--brand-border)] bg-[var(--brand-soft)]/60 text-[var(--text)] hover:border-[var(--brand)]"
                    : "border-[var(--border)] bg-[var(--surface-muted)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text)]",
              )}
              title={
                isCited
                  ? "Cited in answer — click to inspect excerpt"
                  : "Retrieved from Zilliz Cloud (not explicitly cited in answer)"
              }
            >
              {isCited && <Check className="h-3 w-3 shrink-0 text-[var(--brand)]" />}
              <span className="font-mono font-semibold">[{src.index}]</span>
              <FileText className="h-3 w-3 shrink-0" />
              <span className="max-w-[180px] truncate">{src.title || src.filename}</span>
              {src.page != null && <span className="shrink-0 opacity-80">p.{src.page}</span>}
            </button>
          );
        })}
      </div>

      {(expandedAll
        ? sources
        : sources.filter((src) => src.index === activeCitationIndex)
      ).map((src) => {
        const isCited = citedIndices.has(src.index);
        return (
          <div
            key={`detail-${src.source_id || `${src.doc_id}-${src.chunk_index}`}`}
            className="rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-3 text-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2 font-medium text-[var(--text)]">
                <span className="font-mono text-[var(--brand)]">[{src.index}]</span>
                <span>{src.title || src.filename}</span>
                {src.author && (
                  <span className="font-normal text-[var(--text-secondary)]">by {src.author}</span>
                )}
                {src.title && src.title !== src.filename && (
                  <span className="font-mono text-[11px] font-normal text-[var(--text-muted)]">
                    ({src.filename})
                  </span>
                )}
                {src.page != null && (
                  <span className="text-[var(--text-muted)]">· Page {src.page}</span>
                )}
                {validated && (
                  <Badge variant={isCited ? "success" : "neutral"}>
                    {isCited ? "Cited" : "Retrieved only"}
                  </Badge>
                )}
              </div>
              <span className="font-mono text-[11px] text-[var(--text-muted)] tabular-nums">
                score {src.score.toFixed(4)} · chunk {src.chunk_index} · {truncateId(src.doc_id)}
              </span>
            </div>
            {src.snippet ? (
              <p className="mt-2 whitespace-pre-wrap leading-relaxed text-[var(--text-secondary)]">
                {src.snippet}
              </p>
            ) : (
              <p className="mt-2 italic text-[var(--text-muted)]">
                No excerpt snippet returned for this chunk.
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}
