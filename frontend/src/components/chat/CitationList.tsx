import { useState } from "react";
import { ArrowUpRight, Check, ChevronDown, ChevronUp, FileText } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/Badge";
import { cn } from "@/lib/format";
import type { SourceCitation } from "@/types/api";

interface CitationListProps {
  sources: SourceCitation[];
  citedIndices: Set<number>;
  validated: boolean;
  activeCitationIndex: number | null;
  onSelectCitation: (index: number | null) => void;
  availableDocIds?: Set<string>;
}

export function CitationList({
  sources,
  citedIndices,
  validated,
  activeCitationIndex,
  onSelectCitation,
  availableDocIds,
}: CitationListProps) {
  const [expandedAll, setExpandedAll] = useState(false);

  if (sources.length === 0) return null;

  const citedCount = sources.filter((s) => citedIndices.has(s.index)).length;

  return (
    <div className="mt-5 space-y-2.5 border-t border-[var(--row-divider)] pt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[12px] font-medium text-[var(--text-secondary)]">
          {validated
            ? `${citedCount} source${citedCount === 1 ? "" : "s"} cited · ${sources.length} referenced`
            : `Sources (${sources.length})`}
        </span>
        <button
          type="button"
          onClick={() => setExpandedAll((prev) => !prev)}
          className="inline-flex items-center gap-1 text-[12px] font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text)]"
        >
          {expandedAll ? "Hide excerpts" : "Show all excerpts"}
          {expandedAll ? (
            <ChevronUp className="h-3.5 w-3.5" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5" />
          )}
        </button>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {sources.map((src) => {
          const isActive = activeCitationIndex === src.index;
          const isCited = citedIndices.has(src.index);
          const label = src.title || src.filename;
          return (
            <button
              key={src.source_id || `${src.doc_id}-${src.chunk_index}`}
              type="button"
              onClick={() => onSelectCitation(isActive ? null : src.index)}
              className={cn(
                "inline-flex max-w-full items-center gap-1.5 rounded-full border px-2.5 py-1 text-left text-[12px] transition-colors duration-150",
                isActive
                  ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)]"
                  : isCited
                    ? "border-[var(--brand-border)] bg-[var(--brand-soft)]/50 text-[var(--text)] hover:border-[var(--brand)]"
                    : "border-[var(--border)] bg-[var(--surface-muted)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text)]",
              )}
              title={
                isCited
                  ? `Cited in answer — click to view excerpt from ${label}`
                  : `Retrieved from ${label}`
              }
            >
              {isCited && <Check className="h-3 w-3 shrink-0 text-[var(--brand)]" />}
              <span className="font-mono text-[11px] font-medium">[{src.index}]</span>
              <FileText className="h-3 w-3 shrink-0" />
              <span className="max-w-[200px] truncate">{label}</span>
              {src.page != null && (
                <span className="shrink-0 text-[var(--text-secondary)]">p.{src.page}</span>
              )}
            </button>
          );
        })}
      </div>

      {(expandedAll
        ? sources
        : sources.filter((src) => src.index === activeCitationIndex)
      ).map((src) => {
        const isCited = citedIndices.has(src.index);
        const label = src.title || src.filename;
        return (
          <div
            key={`detail-${src.source_id || `${src.doc_id}-${src.chunk_index}`}`}
            className="rounded-[12px] border border-[var(--border)] bg-[var(--surface-muted)] p-3.5 text-[13px]"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex min-w-0 flex-wrap items-center gap-2 font-medium text-[var(--text)]">
                <span className="font-mono text-[12px] text-[var(--brand)]">[{src.index}]</span>
                <span className="truncate">{label}</span>
                {src.author && (
                  <span className="font-normal text-[var(--text-secondary)]">by {src.author}</span>
                )}
                {src.title && src.title !== src.filename && (
                  <span className="truncate text-[12px] font-normal text-[var(--text-muted)]">
                    ({src.filename})
                  </span>
                )}
                {src.page != null && (
                  <span className="text-[12px] font-normal text-[var(--text-secondary)]">
                    · Page {src.page}
                  </span>
                )}
                {validated && (
                  <Badge variant={isCited ? "success" : "neutral"}>
                    {isCited ? "Cited" : "Related"}
                  </Badge>
                )}
              </div>

              {src.doc_id &&
                (availableDocIds && !availableDocIds.has(src.doc_id) ? (
                  <span className="shrink-0 text-[12px] italic text-[var(--text-muted)]">
                    Source unavailable
                  </span>
                ) : (
                  <Link
                    to={`/knowledge-base?doc=${encodeURIComponent(src.doc_id)}`}
                    className="inline-flex shrink-0 items-center gap-1 text-[12px] font-medium text-[var(--brand)] transition-opacity hover:opacity-80"
                  >
                    Open document
                    <ArrowUpRight className="h-3.5 w-3.5" />
                  </Link>
                ))}
            </div>

            {src.snippet ? (
              <p className="mt-2 whitespace-pre-wrap leading-relaxed text-[var(--text-body)]">
                {src.snippet}
              </p>
            ) : (
              <p className="mt-2 italic text-[var(--text-muted)]">
                No excerpt available for this source.
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}
