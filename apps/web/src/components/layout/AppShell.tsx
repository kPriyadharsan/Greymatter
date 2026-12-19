import { useState, type ReactNode } from "react";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import type { Theme } from "@/hooks/useTheme";
import type { HealthResponse } from "@/types/api";

interface AppShellProps {
  theme: Theme;
  onToggleTheme: () => void;
  health: HealthResponse | null;
  healthError: string | null;
  children: ReactNode;
}

export function AppShell({
  theme,
  onToggleTheme,
  health,
  healthError,
  children,
}: AppShellProps) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex h-full overflow-hidden bg-[var(--bg)] text-[var(--text)]">
      <Sidebar
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        onToggleCollapse={() => setCollapsed((prev) => !prev)}
        onCloseMobile={() => setMobileOpen(false)}
        health={health}
        healthError={healthError}
      />

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <TopBar
          theme={theme}
          onToggleTheme={onToggleTheme}
          onOpenMobileMenu={() => setMobileOpen(true)}
        />
        <main className="flex-1 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
