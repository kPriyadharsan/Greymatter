import {
  BookOpen,
  LayoutDashboard,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  X,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { cn } from "@/lib/format";
import type { HealthResponse } from "@/types/api";

interface SidebarProps {
  collapsed: boolean;
  mobileOpen: boolean;
  onToggleCollapse: () => void;
  onCloseMobile: () => void;
  health: HealthResponse | null;
  healthError: string | null;
}

const navItems = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/knowledge-base", label: "Knowledge Base", icon: BookOpen, end: false },
  { to: "/assistant", label: "AI Assistant", icon: MessageSquareText, end: false },
  { to: "/settings", label: "Settings", icon: Settings, end: false },
] as const;

export function Sidebar({
  collapsed,
  mobileOpen,
  onToggleCollapse,
  onCloseMobile,
  health,
  healthError,
}: SidebarProps) {
  const allReady = Boolean(
    health?.vector_db.ready && health?.database.ready && health?.database.migrations_ready,
  );
  const statusColor = allReady
    ? "bg-[var(--brand)]"
    : healthError || health?.status === "degraded"
      ? "bg-[var(--danger)]"
      : "bg-[var(--warning)]";

  const statusLabel = allReady
    ? "All services ready"
    : health?.status === "degraded"
      ? !health.database.ready
        ? "PostgreSQL unavailable"
        : !health.database.migrations_ready
          ? "Migrations required"
          : "Zilliz Cloud degraded"
      : healthError
        ? "API offline"
        : "Checking API…";

  const sidebarBody = (
    <div className="flex h-full flex-col">
      {/* Brand header */}
      <div
        className={cn(
          "flex h-14 shrink-0 items-center border-b border-[var(--border)] px-3.5",
          collapsed ? "lg:justify-center lg:px-2" : "justify-between",
        )}
      >
        <div className={cn("flex items-center gap-2.5 overflow-hidden", collapsed && "lg:gap-0")}>
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[var(--accent)] text-[var(--accent-fg)]">
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" aria-hidden="true">
              <path
                d="M6.5 6h6.4a3.9 3.9 0 0 1 0 7.8H9.7V18H6.5V6Zm3.2 2.9v2h3a1 1 0 0 0 0-2h-3Z"
                fill="currentColor"
              />
              <circle cx="17.5" cy="16.5" r="2" fill="var(--brand)" />
            </svg>
          </div>
          <span
            className={cn(
              "truncate text-sm font-semibold tracking-tight text-[var(--text)]",
              collapsed && "lg:hidden",
            )}
          >
            PSYCHOBOS
          </span>
        </div>

        {/* Mobile close button */}
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)] lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>

        {/* Desktop collapse button */}
        {!collapsed && (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Collapse sidebar"
            className="hidden rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)] lg:inline-flex"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Navigation */}
      <nav aria-label="Primary navigation" className="flex-1 space-y-1 p-2.5">
        {navItems.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onCloseMobile}
            title={collapsed ? label : undefined}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors duration-150",
                collapsed && "lg:justify-center lg:px-0",
                isActive
                  ? "bg-[var(--surface-muted)] text-[var(--text)]"
                  : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]",
              )
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span className={cn("truncate", collapsed && "lg:hidden")}>{label}</span>
          </NavLink>
        ))}
      </nav>

      {/* Expand button when collapsed on desktop */}
      {collapsed && (
        <div className="hidden justify-center pb-2 lg:flex">
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Expand sidebar"
            className="rounded-md p-2 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <PanelLeftOpen className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Backend status footer */}
      <div
        className={cn(
          "border-t border-[var(--border)] px-3.5 py-3",
          collapsed && "lg:flex lg:justify-center lg:px-2",
        )}
      >
        <div className="flex items-center gap-2 overflow-hidden" title={statusLabel}>
          <span className={cn("h-2 w-2 shrink-0 rounded-full", statusColor)} />
          <span
            className={cn(
              "truncate text-xs text-[var(--text-muted)]",
              collapsed && "lg:hidden",
            )}
          >
            {statusLabel}
          </span>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop rail */}
      <aside
        className={cn(
          "hidden shrink-0 border-r border-[var(--border)] bg-[var(--surface)] transition-[width] duration-200 lg:block",
          collapsed ? "w-14" : "w-60",
        )}
      >
        {sidebarBody}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
        >
          <div
            className="fixed inset-0 bg-black/40"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[80vw] border-r border-[var(--border)] bg-[var(--surface)] shadow-xl">
            {sidebarBody}
          </aside>
        </div>
      )}
    </>
  );
}
