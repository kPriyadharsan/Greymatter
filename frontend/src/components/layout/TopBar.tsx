import { useEffect, useRef, useState } from "react";
import { LogOut, Menu, Moon, Sun, User as UserIcon } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { useAuth } from "@/contexts/AuthContext";
import type { Theme } from "@/hooks/useTheme";

interface TopBarProps {
  theme: Theme;
  onToggleTheme: () => void;
  onOpenMobileMenu: () => void;
}

export function TopBar({ theme, onToggleTheme, onOpenMobileMenu }: TopBarProps) {
  const { user, isAuthenticated, isLoading, isSigningOut, openSignInModal, signOut } = useAuth();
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

  return (
    <header className="flex h-16 shrink-0 items-center justify-between gap-4 border-b border-[var(--border)] bg-[var(--surface)] px-4 lg:px-8">
      <div className="flex items-center gap-3">
        <Button
          variant="ghost"
          size="icon"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </Button>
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
                className="inline-flex h-9 items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--surface)] px-2.5 text-[13px] font-medium text-[var(--text)] transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--surface-hover)]"
                aria-label="Account menu"
                aria-expanded={menuOpen}
              >
                {user.picture_url ? (
                  <img
                    src={user.picture_url}
                    alt={user.display_name}
                    className="h-6 w-6 rounded-full object-cover"
                    referrerPolicy="no-referrer"
                  />
                ) : (
                  <UserIcon className="h-4 w-4 text-[var(--text-secondary)]" />
                )}
                <span className="hidden max-w-[140px] truncate sm:inline">{user.display_name}</span>
              </button>

              {menuOpen && (
                <div className="absolute right-0 z-30 mt-2 w-60 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-2 shadow-lg">
                  <div className="border-b border-[var(--row-divider)] px-3 py-2.5">
                    <p className="truncate text-[13px] font-semibold text-[var(--text)]">
                      {user.display_name}
                    </p>
                    <p className="truncate text-[12px] text-[var(--text-secondary)]">
                      {user.email}
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={isSigningOut}
                    onClick={() => {
                      setMenuOpen(false);
                      void signOut().catch(() => {
                        // Error state is surfaced via AuthContext.
                      });
                    }}
                    className="mt-1 flex w-full items-center gap-2 rounded-xl px-3 py-2 text-[13px] text-[var(--text-secondary)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--danger)] disabled:opacity-60"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    {isSigningOut ? "Signing out..." : "Sign out"}
                  </button>
                </div>
              )}
            </div>
          ) : (
            <Button
              variant="primary"
              size="sm"
              className="rounded-full bg-[var(--brand)] px-4 text-white hover:bg-[var(--accent-hover)]"
              onClick={openSignInModal}
            >
              Sign in
            </Button>
          ))}
      </div>
    </header>
  );
}
