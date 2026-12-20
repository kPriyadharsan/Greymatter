import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertCircle,
  BookOpen,
  LayoutDashboard,
  MessageSquare,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Plus,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { GreyMatterLogo } from "@/components/layout/GreyMatterLogo";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { Spinner } from "@/components/ui/Spinner";
import { useAuth } from "@/contexts/AuthContext";
import { useChat } from "@/contexts/ChatContext";
import { cn } from "@/lib/format";
import { ApiError } from "@/services/api";
import type { ConversationSummary, HealthResponse } from "@/types/api";

interface SidebarProps {
  collapsed: boolean;
  mobileOpen: boolean;
  onToggleCollapse: () => void;
  onCloseMobile: () => void;
  health?: HealthResponse | null;
  healthError?: string | null;
}

const appNavItems = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/upload", label: "Upload", icon: Upload, end: false },
  { to: "/knowledge-base", label: "My Library", icon: BookOpen, end: false },
] as const;

export function Sidebar({
  collapsed,
  mobileOpen,
  onToggleCollapse,
  onCloseMobile,
}: SidebarProps) {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { isAuthenticated, openSignInModal } = useAuth();
  const {
    conversations,
    activeConversationId,
    historyLoading,
    historyError,
    eligibleDocCount,
    docsLoading,
    docsError,
    startNewConversation,
    selectConversation,
    renameConversation,
    removeConversation,
    refreshConversations,
    refreshLibrary,
    setSelectedDocIds,
  } = useChat();

  const [menuOpenId, setMenuOpenId] = useState<string | null>(null);
  const [renameTarget, setRenameTarget] = useState<ConversationSummary | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [renameError, setRenameError] = useState<string | null>(null);
  const [renaming, setRenaming] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<ConversationSummary | null>(null);
  const [deleting, setDeleting] = useState(false);

  const menuContainerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpenId) return;
    const onDocClick = (event: MouseEvent) => {
      if (menuContainerRef.current && !menuContainerRef.current.contains(event.target as Node)) {
        setMenuOpenId(null);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [menuOpenId]);

  const isOnChatRoute = pathname === "/assistant" || pathname === "/ask";
  const libraryEmpty = isAuthenticated && !docsLoading && !docsError && eligibleDocCount === 0;
  const newChatDisabled = !isAuthenticated || docsLoading || Boolean(docsError) || libraryEmpty;

  const newChatTooltip = !isAuthenticated
    ? "Sign in to start a new chat."
    : docsLoading && eligibleDocCount === null
      ? "Checking your library…"
      : docsError
        ? "Unable to check your library right now."
        : libraryEmpty
          ? "Upload a document to start a new chat."
          : "Start a new chat";

  const handleNewChat = () => {
    if (newChatDisabled) return;
    setSelectedDocIds([]);
    startNewConversation();
    onCloseMobile();
    navigate("/assistant");
  };

  const handleOpenConversation = (convId: string) => {
    setMenuOpenId(null);
    onCloseMobile();
    void selectConversation(convId);
    navigate("/assistant");
  };

  const openRenameModal = (conv: ConversationSummary) => {
    setMenuOpenId(null);
    setRenameTarget(conv);
    setRenameValue(conv.title);
    setRenameError(null);
  };

  const submitRename = async (event: FormEvent) => {
    event.preventDefault();
    if (!renameTarget) return;
    const trimmed = renameValue.trim();
    if (!trimmed) {
      setRenameError("Enter a conversation title.");
      return;
    }
    setRenaming(true);
    setRenameError(null);
    try {
      await renameConversation(renameTarget.id, trimmed);
      setRenameTarget(null);
    } catch (err) {
      setRenameError(err instanceof ApiError ? err.message : "Could not rename conversation.");
    } finally {
      setRenaming(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await removeConversation(deleteTarget.id);
      setDeleteTarget(null);
    } finally {
      setDeleting(false);
    }
  };

  const sidebarBody = (
    <div className="flex h-full flex-col bg-[var(--sidebar-bg)]">
      {/* 1. Brand area */}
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
          <GreyMatterLogo size="md" />
          <span
            className={cn(
              "truncate text-[15px] font-semibold tracking-tight text-[var(--text)]",
              collapsed && "lg:hidden",
            )}
          >
            Grey Matter
          </span>
        </NavLink>

        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-lg p-1.5 text-[var(--text-secondary)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--text)] lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>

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

      {/* 2. Prominent first action — + New Chat */}
      <div className={cn("shrink-0 px-3 pb-2", collapsed && "lg:flex lg:flex-col lg:items-center lg:px-2")}>
        <button
          type="button"
          onClick={handleNewChat}
          disabled={newChatDisabled}
          title={newChatTooltip}
          aria-label="New Chat"
          aria-disabled={newChatDisabled}
          className={cn(
            "flex w-full items-center gap-2 rounded-[10px] border px-3 py-2 text-[14px] font-medium transition-colors",
            collapsed && "lg:h-10 lg:w-10 lg:justify-center lg:px-0",
            newChatDisabled
              ? "cursor-not-allowed border-[var(--border)] bg-[var(--surface-muted)] text-[var(--text-muted)]"
              : "border-[var(--border)] bg-[var(--surface)] text-[var(--text)] shadow-xs hover:border-[var(--border-strong)] hover:bg-[var(--surface-hover)]",
          )}
        >
          <Plus className="h-4 w-4 shrink-0" strokeWidth={2} />
          <span className={cn("truncate", collapsed && "lg:hidden")}>New Chat</span>
        </button>

        {/* Supporting guidance when disabled due to empty library or API error */}
        {!collapsed && libraryEmpty && (
          <p className="mt-2 px-1 text-[11px] leading-snug text-[var(--text-muted)]">
            Upload a document to start a new chat.{" "}
            <Link
              to="/upload?mode=new"
              onClick={onCloseMobile}
              className="font-medium text-[var(--brand)] hover:underline"
            >
              Upload
            </Link>
          </p>
        )}
        {!collapsed && isAuthenticated && docsError && (
          <p className="mt-2 flex items-center justify-between gap-1 px-1 text-[11px] text-[var(--warning)]">
            <span className="truncate">Library unavailable.</span>
            <button
              type="button"
              onClick={() => void refreshLibrary()}
              className="shrink-0 font-medium underline"
            >
              Retry
            </button>
          </p>
        )}
      </div>

      {/* 3. Scrollable Recent Chats (always preserved even if library is empty) */}
      <div
        className={cn(
          "flex min-h-0 flex-1 flex-col overflow-hidden px-3 py-2",
          collapsed && "lg:hidden",
        )}
      >
        <p className="mb-1.5 px-2 text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
          Recent chats
        </p>

        <div className="min-h-0 flex-1 overflow-y-auto pr-0.5" ref={menuContainerRef}>
          {!isAuthenticated ? (
            <div className="px-2 py-3 text-[12px] text-[var(--text-muted)]">
              <button
                type="button"
                onClick={openSignInModal}
                className="font-medium text-[var(--brand)] hover:underline"
              >
                Sign in
              </button>{" "}
              to view saved chats.
            </div>
          ) : historyLoading && conversations.length === 0 ? (
            <div className="flex items-center gap-2 px-2 py-3 text-[12px] text-[var(--text-muted)]">
              <Spinner />
              Loading chats…
            </div>
          ) : historyError ? (
            <div className="space-y-1.5 rounded-[10px] border border-[var(--danger)]/20 bg-[var(--danger-soft)] p-2.5 text-[11px] text-[var(--danger)]">
              <div className="flex items-start gap-1.5">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>Unable to load chats.</span>
              </div>
              <button
                type="button"
                onClick={() => void refreshConversations()}
                className="font-medium underline"
              >
                Retry
              </button>
            </div>
          ) : conversations.length === 0 ? (
            <p className="px-2 py-2 text-[12px] text-[var(--text-muted)]">No conversations yet.</p>
          ) : (
            <ul className="space-y-0.5">
              {conversations.map((conv) => {
                const isActive = isOnChatRoute && conv.id === activeConversationId;
                const menuOpen = menuOpenId === conv.id;
                return (
                  <li key={conv.id} className="group relative flex items-center">
                    <button
                      type="button"
                      onClick={() => handleOpenConversation(conv.id)}
                      title={conv.title}
                      className={cn(
                        "flex min-w-0 flex-1 items-center gap-2 rounded-[8px] px-2 py-1.5 pr-8 text-left text-[13px] transition-colors duration-150",
                        isActive
                          ? "bg-[var(--surface-hover)] font-medium text-[var(--text)]"
                          : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]/70 hover:text-[var(--text)]",
                      )}
                    >
                      <MessageSquare className="h-3.5 w-3.5 shrink-0 opacity-70" strokeWidth={1.75} />
                      <span className="truncate">{conv.title}</span>
                    </button>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setMenuOpenId((prev) => (prev === conv.id ? null : conv.id));
                      }}
                      aria-label={`Options for ${conv.title}`}
                      className={cn(
                        "absolute right-1 rounded-md p-1 text-[var(--text-muted)] transition-opacity hover:bg-[var(--border)]/60 hover:text-[var(--text)]",
                        menuOpen ? "opacity-100" : "opacity-0 group-hover:opacity-100 focus:opacity-100",
                      )}
                    >
                      <MoreHorizontal className="h-3.5 w-3.5" />
                    </button>

                    {menuOpen && (
                      <div className="absolute right-1 top-8 z-30 w-36 rounded-[10px] border border-[var(--border)] bg-[var(--surface)] p-1 shadow-lg">
                        <button
                          type="button"
                          onClick={() => openRenameModal(conv)}
                          className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[12px] text-[var(--text)] hover:bg-[var(--surface-hover)]"
                        >
                          <Pencil className="h-3.5 w-3.5 text-[var(--text-secondary)]" />
                          Rename
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setMenuOpenId(null);
                            setDeleteTarget(conv);
                          }}
                          className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[12px] text-[var(--danger)] hover:bg-[var(--danger-soft)]"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Delete
                        </button>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>

      {/* Collapsed spacer */}
      {collapsed && <div className="hidden flex-1 lg:block" />}

      {/* 4. Application navigation below subtle divider */}
      <nav
        aria-label="Primary navigation"
        className="shrink-0 space-y-0.5 border-t border-[var(--border)] px-3 py-3"
      >
        {appNavItems.map(({ to, label, icon: Icon, end }) => (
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
        <div className="hidden justify-center pb-3 lg:flex">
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
          collapsed ? "w-16" : "w-64",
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
          <aside className="relative z-10 w-64 max-w-[82vw] border-r border-[var(--border)] bg-[var(--sidebar-bg)] shadow-lg">
            {sidebarBody}
          </aside>
        </div>
      )}

      {/* Rename Conversation Modal */}
      <Modal
        open={renameTarget !== null}
        title="Rename conversation"
        onClose={() => !renaming && setRenameTarget(null)}
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              className="rounded-full"
              onClick={() => setRenameTarget(null)}
              disabled={renaming}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              className="rounded-full bg-[var(--brand)] text-white hover:bg-[var(--accent-hover)]"
              onClick={(e) => void submitRename(e)}
              disabled={renaming || !renameValue.trim()}
            >
              {renaming ? "Saving…" : "Save"}
            </Button>
          </>
        }
      >
        <form onSubmit={(e) => void submitRename(e)} className="space-y-2">
          <input
            type="text"
            value={renameValue}
            onChange={(e) => setRenameValue(e.target.value)}
            maxLength={200}
            autoFocus
            aria-label="Conversation title"
            className="h-10 w-full rounded-[10px] border border-[var(--border)] bg-[var(--surface)] px-3 text-[14px] text-[var(--text)] focus:border-[var(--brand)] focus:outline-none"
          />
          {renameError && <p className="text-[12px] text-[var(--danger)]">{renameError}</p>}
        </form>
      </Modal>

      {/* Delete Conversation Confirmation Modal */}
      <Modal
        open={deleteTarget !== null}
        title="Delete conversation?"
        description={
          deleteTarget
            ? `This removes "${deleteTarget.title}" and its saved messages. Your uploaded documents will not be deleted.`
            : undefined
        }
        onClose={() => !deleting && setDeleteTarget(null)}
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              className="rounded-full"
              onClick={() => setDeleteTarget(null)}
              disabled={deleting}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              className="rounded-full"
              onClick={() => void confirmDelete()}
              disabled={deleting}
            >
              {deleting ? "Deleting…" : "Delete"}
            </Button>
          </>
        }
      />
    </>
  );
}
