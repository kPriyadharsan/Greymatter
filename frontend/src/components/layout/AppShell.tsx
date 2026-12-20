import {
  GitBranch,
  Layers,
  LayoutDashboard,
  ListOrdered,
  Menu,
  Moon,
  RefreshCw,
  ShieldCheck,
  Sun,
  UserCheck,
  Workflow,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";
import { BrandLockup } from "../brand/BrandLogo";
import { BRAND_NAME } from "../../config/brand";
import type { HealthResponse } from "../../types/api";
import type { Theme } from "../../hooks/useTheme";

interface AppShellProps {
  theme: Theme;
  onToggleTheme: () => void;
  health: HealthResponse | null;
  healthError: string | null;
  children: ReactNode;
}

const labLinks = [
  { to: "/playground/sequential", label: "Sequential", icon: ListOrdered },
  { to: "/playground/parallel", label: "Parallel", icon: Layers },
  { to: "/playground/conditional", label: "Conditional", icon: GitBranch },
  { to: "/playground/retry", label: "Loop & Retry", icon: RefreshCw },
  { to: "/playground/human-approval", label: "Human Approval", icon: UserCheck },
  { to: "/playground/combined", label: "Combined", icon: Workflow },
] as const;

export function AppShell({ theme, onToggleTheme, health, healthError, children }: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="app-shell">
      {mobileOpen && (
        <div
          className="mobile-backdrop"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside className={`sidebar ${mobileOpen ? "open" : ""}`} aria-label="Main navigation">
        <div className="sidebar-brand">
          <Link
            to="/"
            onClick={() => setMobileOpen(false)}
            className="sidebar-brand-link"
            aria-label={`${BRAND_NAME} home`}
          >
            <BrandLockup size="compact" />
          </Link>
          <button
            type="button"
            className="btn-icon mobile-menu-btn"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X size={16} />
          </button>
        </div>

        <NavLink to="/" end onClick={() => setMobileOpen(false)} className="nav-link">
          <LayoutDashboard size={16} />
          Dashboard
        </NavLink>

        <div className="sidebar-section-label">Orchestration Labs</div>
        {labLinks.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            onClick={() => setMobileOpen(false)}
            className="nav-link"
          >
            <Icon size={16} />
            {label}
          </NavLink>
        ))}

        <div className="sidebar-section-label">Security</div>
        <NavLink to="/sandbox" onClick={() => setMobileOpen(false)} className="nav-link">
          <ShieldCheck size={16} />
          Sandbox Simulator
        </NavLink>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="btn-icon mobile-menu-btn"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={16} />
            </button>
            <span className="muted" style={{ fontSize: 13 }}>
              Educational Demo · No API Keys Required
            </span>
          </div>

          <div className="topbar-right">
            <span
              className={`badge ${health ? "badge-completed" : healthError ? "badge-failed" : "badge-idle"}`}
              title={healthError ?? "Backend API connected"}
            >
              {health ? "API Online" : healthError ? "API Offline" : "Checking…"}
            </span>
            <button
              type="button"
              className="btn-icon"
              onClick={onToggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              title={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            >
              {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
            </button>
          </div>
        </header>

        <main className="page-content">
          <div className="page-container">{children}</div>
        </main>
      </div>
    </div>
  );
}
