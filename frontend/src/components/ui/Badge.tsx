import type { ReactNode } from "react";
import { cn } from "@/lib/format";

type BadgeVariant = "neutral" | "success" | "warning" | "danger";

interface BadgeProps {
  children: ReactNode;
  variant?: BadgeVariant;
  className?: string;
}

const variantClasses: Record<BadgeVariant, string> = {
  neutral:
    "bg-[var(--surface-muted)] text-[var(--text-secondary)] border-[var(--border)]",
  success:
    "bg-[var(--brand-soft)] text-[var(--brand)] border-[var(--brand-border)]",
  warning:
    "bg-[var(--warning-soft)] text-[var(--warning)] border-[var(--warning)]/25",
  danger:
    "bg-[var(--danger-soft)] text-[var(--danger)] border-[var(--danger)]/25",
};

export function Badge({ children, variant = "neutral", className }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap",
        variantClasses[variant],
        className,
      )}
    >
      {children}
    </span>
  );
}
