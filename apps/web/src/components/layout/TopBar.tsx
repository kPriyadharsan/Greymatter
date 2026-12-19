import { Menu, Moon, Sun } from "lucide-react";
import { useLocation } from "react-router-dom";
import { Button } from "@/components/ui/Button";
import type { Theme } from "@/hooks/useTheme";

interface TopBarProps {
  theme: Theme;
  onToggleTheme: () => void;
  onOpenMobileMenu: () => void;
}

const routeMeta: Record<string, { title: string; subtitle: string }> = {
  "/": {
    title: "Dashboard",
    subtitle: "Workspace overview and indexed knowledge base metrics",
  },
  "/knowledge-base": {
    title: "Knowledge Base",
    subtitle: "Upload, inspect, and manage indexed PDF, TXT, and Markdown documents",
  },
  "/assistant": {
    title: "AI Assistant",
    subtitle: "Grounded answers streamed from your indexed documents with citations",
  },
  "/settings": {
    title: "Settings",
    subtitle: "Backend connectivity, vector store status, and workspace preferences",
  },
};

export function TopBar({ theme, onToggleTheme, onOpenMobileMenu }: TopBarProps) {
  const { pathname } = useLocation();
  const meta = routeMeta[pathname] ?? {
    title: "PSYCHOBOS",
    subtitle: "Document intelligence workspace",
  };

  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-[var(--border)] bg-[var(--surface)] px-4 lg:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <Button
          variant="ghost"
          size="icon"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </Button>
        <div className="min-w-0">
          <h1 className="truncate text-sm font-semibold text-[var(--text)]">{meta.title}</h1>
          <p className="hidden truncate text-xs text-[var(--text-muted)] sm:block">
            {meta.subtitle}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <Button
          variant="ghost"
          size="icon"
          onClick={onToggleTheme}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
          title={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
        >
          {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </Button>
      </div>
    </header>
  );
}
