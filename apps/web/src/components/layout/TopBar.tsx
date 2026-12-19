import { useEffect, useRef, useState } from "react";
import { LogOut, Menu, Moon, Sun, User as UserIcon } from "lucide-react";
import { useLocation } from "react-router-dom";
import { Button } from "@/components/ui/Button";
import { useAuth } from "@/contexts/AuthContext";
import type { Theme } from "@/hooks/useTheme";

interface TopBarProps {
  theme: Theme;
  onToggleTheme: () => void;
  onOpenMobileMenu: () => void;
}

const routeMeta: Record<string, { title: string; subtitle: string }> = {
  "/": {
    title: "Dashboard",
    subtitle: "Workspace overview and indexed library metrics",
  },
  "/knowledge-base": {
    title: "My Library",
    subtitle: "Your private digital bookshelf, versions, and document metadata",
  },
  "/library": {
    title: "My Library",
    subtitle: "Your private digital bookshelf, versions, and document metadata",
  },
  "/assistant": {
    title: "AI Assistant",
    subtitle: "Grounded answers streamed from your active library versions with citations",
  },
  "/settings": {
    title: "Settings",
    subtitle: "My Storage estimates, backend connectivity, and workspace preferences",
  },
};

export function TopBar({ theme, onToggleTheme, onOpenMobileMenu }: TopBarProps) {
  const { pathname } = useLocation();
  const { user, isAuthenticated, isLoading, openSignInModal, signOut } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const onDocClick = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [menuOpen]);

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

        {!isLoading &&
          (isAuthenticated && user ? (
            <div className="relative" ref={menuRef}>
              <button
                type="button"
                onClick={() => setMenuOpen((prev) => !prev)}
                className="inline-flex h-8 items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 text-xs font-medium text-[var(--text)] hover:bg-[var(--surface-hover)]"
                aria-label="Account menu"
                aria-expanded={menuOpen}
              >
                {user.picture_url ? (
                  <img
                    src={user.picture_url}
                    alt={user.display_name}
                    className="h-5 w-5 rounded-full object-cover"
                    referrerPolicy="no-referrer"
                  />
                ) : (
                  <UserIcon className="h-4 w-4 text-[var(--text-muted)]" />
                )}
                <span className="hidden max-w-[140px] truncate sm:inline">{user.display_name}</span>
              </button>

              {menuOpen && (
                <div className="absolute right-0 z-30 mt-2 w-60 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-2 shadow-lg">
                  <div className="border-b border-[var(--border)] px-2.5 py-2">
                    <p className="truncate text-xs font-semibold text-[var(--text)]">
                      {user.display_name}
                    </p>
                    <p className="truncate text-[11px] text-[var(--text-muted)]">{user.email}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setMenuOpen(false);
                      void signOut();
                    }}
                    className="mt-1 flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--danger)]"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Sign out
                  </button>
                </div>
              )}
            </div>
          ) : (
            <Button variant="primary" size="sm" onClick={openSignInModal}>
              Sign in
            </Button>
          ))}
      </div>
    </header>
  );
}
