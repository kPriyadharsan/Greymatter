import { AlertCircle, Loader2, MessageSquare } from "lucide-react";
import { cn, formatBytes } from "@/lib/format";
import type { DocumentSummary } from "@/types/api";

interface CoverTheme {
  surface: string;
  accentBar: string;
  chipBg: string;
  chipText: string;
  glyph: string;
}

const COVER_THEMES: readonly CoverTheme[] = [
  {
    surface: "bg-slate-900 text-slate-50",
    accentBar: "bg-emerald-400",
    chipBg: "bg-white/12",
    chipText: "text-slate-100",
    glyph: "border-emerald-400/25",
  },
  {
    surface: "bg-zinc-900 text-zinc-50",
    accentBar: "bg-sky-400",
    chipBg: "bg-white/12",
    chipText: "text-zinc-100",
    glyph: "border-sky-400/25",
  },
  {
    surface: "bg-stone-900 text-stone-50",
    accentBar: "bg-amber-400",
    chipBg: "bg-white/12",
    chipText: "text-stone-100",
    glyph: "border-amber-400/25",
  },
  {
    surface: "bg-neutral-900 text-neutral-50",
    accentBar: "bg-teal-400",
    chipBg: "bg-white/12",
    chipText: "text-neutral-100",
    glyph: "border-teal-400/25",
  },
  {
    surface: "bg-indigo-950 text-indigo-50",
    accentBar: "bg-indigo-300",
    chipBg: "bg-white/12",
    chipText: "text-indigo-100",
    glyph: "border-indigo-300/25",
  },
  {
    surface: "bg-emerald-950 text-emerald-50",
    accentBar: "bg-lime-300",
    chipBg: "bg-white/12",
    chipText: "text-emerald-100",
    glyph: "border-lime-300/25",
  },
];

function hashString(input: string): number {
  let h = 2166136261;
  for (let i = 0; i < input.length; i += 1) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

export function BookCoverSkeleton() {
  return (
    <div className="flex flex-col gap-2">
      <div className="aspect-[3/4] w-full animate-pulse rounded-lg border border-[var(--border)] bg-[var(--surface-muted)]" />
      <div className="h-3 w-3/4 animate-pulse rounded bg-[var(--surface-muted)]" />
      <div className="h-2.5 w-1/2 animate-pulse rounded bg-[var(--surface-muted)]" />
    </div>
  );
}

interface BookCoverCardProps {
  document: DocumentSummary;
  onSelect: (doc: DocumentSummary) => void;
  onAskAbout?: (doc: DocumentSummary) => void;
}

/**
 * Flat 2D CSS-generated portrait 3:4 digital book cover.
 * Intentionally avoids 3D effects, perspective transforms, rotation, and external images.
 */
export function BookCoverCard({ document: doc, onSelect, onAskAbout }: BookCoverCardProps) {
  const theme = COVER_THEMES[hashString(doc.doc_id) % COVER_THEMES.length];
  const displayTitle = doc.title?.trim() || doc.filename;
  const isFailed = doc.status === "failed";
  const isProcessing = doc.status === "processing" || doc.status === "pending";
  const isReady = doc.status === "indexed" || !doc.status;
  const versionBadge =
    doc.active_version_number != null
      ? `v${doc.active_version_number}`
      : doc.version_count && doc.version_count > 0
        ? `v${doc.version_count}`
        : null;

  return (
    <div className="flex w-full flex-col gap-2">
      <button
        type="button"
        onClick={() => onSelect(doc)}
        className="group flex w-full flex-col gap-2 text-left focus:outline-none"
        aria-label={`Open ${displayTitle}`}
      >
        {/* Flat 2D portrait cover */}
        <div
          className={cn(
            "relative flex aspect-[3/4] w-full flex-col justify-between overflow-hidden rounded-[12px] border border-black/15 p-3.5 transition-colors duration-150 group-hover:border-[var(--brand)] group-focus-visible:ring-2 group-focus-visible:ring-[var(--brand)]",
            theme.surface,
          )}
        >
          <div
            aria-hidden="true"
            className={cn(
              "pointer-events-none absolute -right-5 -bottom-5 h-24 w-24 rounded-full border-2",
              theme.glyph,
            )}
          />
          <div
            aria-hidden="true"
            className={cn("absolute left-0 top-0 h-full w-1", theme.accentBar)}
          />

          {/* Top row: Category pill & version */}
          <div className="relative flex items-start justify-between gap-1.5 pl-1">
            <span
              className={cn(
                "inline-flex max-w-[75%] truncate rounded px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide",
                theme.chipBg,
                theme.chipText,
              )}
            >
              {doc.category || "Other"}
            </span>
            {versionBadge && (
              <span className="shrink-0 font-mono text-[10px] opacity-75">{versionBadge}</span>
            )}
          </div>

          {/* Title & Subtitle */}
          <div className="relative my-auto py-2 pl-1">
            <p className="line-clamp-4 text-sm font-semibold leading-snug tracking-tight">
              {displayTitle}
            </p>
            {doc.subtitle && (
              <p className="mt-1 line-clamp-2 text-[11px] leading-snug opacity-70">
                {doc.subtitle}
              </p>
            )}
          </div>

          {/* Bottom row: Author / Status */}
          <div className="relative flex items-end justify-between gap-2 pl-1">
            <span className="truncate text-[11px] opacity-80">
              {doc.author || doc.file_type.toUpperCase()}
            </span>
            {isFailed && (
              <span className="inline-flex shrink-0 items-center gap-0.5 rounded bg-red-500/20 px-1.5 py-0.5 text-[10px] font-medium text-red-200">
                <AlertCircle className="h-2.5 w-2.5" />
                Needs retry
              </span>
            )}
            {isProcessing && (
              <span className="inline-flex shrink-0 items-center gap-0.5 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-medium text-amber-200">
                <Loader2 className="h-2.5 w-2.5 animate-spin" />
                Preparing
              </span>
            )}
          </div>
        </div>

        {/* Concise caption below cover */}
        <div className="min-w-0 px-0.5">
          <p className="truncate text-[13px] font-medium text-[var(--text)] group-hover:text-[var(--brand)]">
            {displayTitle}
          </p>
          <p className="truncate text-[12px] text-[var(--text-secondary)]">
            {doc.file_type.toUpperCase()}
            {doc.file_size_bytes != null && doc.file_size_bytes > 0
              ? ` · ${formatBytes(doc.file_size_bytes)}`
              : ""}
            {doc.chunk_count > 0 ? ` · ${doc.chunk_count} chunks` : ""}
          </p>
        </div>
      </button>

      {/* Contextual Ask about this document action */}
      {onAskAbout && isReady && (
        <button
          type="button"
          onClick={() => onAskAbout(doc)}
          className="inline-flex w-fit items-center gap-1 rounded-full px-2 py-1 text-[11px] font-medium text-[var(--ai-accent)] transition-colors hover:bg-[var(--ai-soft)]"
        >
          <MessageSquare className="h-3 w-3" />
          Ask about this document
        </button>
      )}
    </div>
  );
}
