import {
  BookOpen,
  LayoutDashboard,
  PanelLeftClose,
  PanelLeftOpen,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { PsychobosLogo } from "@/components/layout/PsychobosLogo";
import { cn } from "@/lib/format";
import type { HealthResponse } from "@/types/api";

interface SidebarProps {
  collapsed: boolean;
  mobileOpen: boolean;
  onToggleCollapse: () => void;
  onCloseMobile: () => void;
  health?: HealthResponse | null;
  healthError?: string | null;
}

const navItems = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/upload", label: "Upload", icon: Upload, end: false },
  { to: "/knowledge-base", label: "My Library", icon: BookOpen, end: false },
  { to: "/assistant", label: "Ask AI", icon: Sparkles, end: false },
] as const;

export function Sidebar({
  collapsed,
  mobileOpen,
  onToggleCollapse,
  onCloseMobile,
}: SidebarProps) {
  const sidebarBody = (
    <div className="flex h-full flex-col bg-[var(--sidebar-bg)]">
      {/* Brand area */}
      <div
        className={cn(
          "flex h-16 shrink-0 items-center px-4",
          collapsed ? "lg:justify-center lg:px-2" : "justify-between",
        )}
      >
        <NavLink
          to="/"
          onClick={onCloseMobile}
          className={cn(
            "flex items-center gap-2.5 overflow-hidden focus:outline-none",
            collapsed && "lg:gap-0",
          )}
        >
          <PsychobosLogo size="md" />
          <span
            className={cn(
              "truncate text-[15px] font-semibold tracking-tight text-[var(--text)]",
              collapsed && "lg:hidden",
            )}
          >
            PSYCHOBOS
          </span>
        </NavLink>

        {/* Mobile close button */}
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-lg p-1.5 text-[var(--text-secondary)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--text)] lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>

        {/* Desktop collapse button */}
        {!collapsed && (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Collapse sidebar"
            className="hidden rounded-lg p-1.5 text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--text)] lg:inline-flex"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Minimal core navigation */}
      <nav aria-label="Primary navigation" className="flex-1 space-y-1 px-3 py-2">
        {navItems.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onCloseMobile}
            title={collapsed ? label : undefined}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-2.5 rounded-[10px] px-3 py-2 text-[14px] font-medium transition-colors duration-150",
                collapsed && "lg:justify-center lg:px-0",
                isActive
                  ? "bg-[var(--surface-hover)] text-[var(--text)]"
                  : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]/70 hover:text-[var(--text)]",
              )
            }
          >
            <Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} />
            <span className={cn("truncate", collapsed && "lg:hidden")}>{label}</span>
          </NavLink>
        ))}
      </nav>

      {/* Expand button when collapsed on desktop */}
      {collapsed && (
        <div className="hidden justify-center pb-4 lg:flex">
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Expand sidebar"
            className="rounded-lg p-2 text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <PanelLeftOpen className="h-4 w-4" />
          </button>
        </div>
      )}
    </div>
  );

  return (
    <>
      {/* Desktop rail */}
      <aside
        className={cn(
          "hidden shrink-0 border-r border-[var(--border)] bg-[var(--sidebar-bg)] transition-[width] duration-200 lg:block",
          collapsed ? "w-16" : "w-60",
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
            className="fixed inset-0 bg-black/25 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[80vw] border-r border-[var(--border)] bg-[var(--sidebar-bg)] shadow-lg">
            {sidebarBody}
          </aside>
        </div>
      )}
    </>
  );
}
