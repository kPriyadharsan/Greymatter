import { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, History, MessageSquareText, Plus, Trash2 } from "lucide-react";
import { ChatComposer } from "@/components/chat/ChatComposer";
import { MessageBubble } from "@/components/chat/MessageBubble";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { Spinner } from "@/components/ui/Spinner";
import { useAuth } from "@/contexts/AuthContext";
import { useAssistant } from "@/hooks/useAssistant";
import { useDocuments } from "@/hooks/useDocuments";
import { cn, formatRelativeDate } from "@/lib/format";
import type { ConversationSummary } from "@/types/api";

export function AssistantPage() {
  const { isAuthenticated, openSignInModal } = useAuth();
  const {
    conversations,
    activeConversationId,
    historyLoading,
    historyError,
    messagesLoading,
    messages,
    isStreaming,
    quotaNotice,
    sendMessage,
    stopStreaming,
    startNewConversation,
    selectConversation,
    removeConversation,
    refreshConversations,
  } = useAssistant(isAuthenticated);
  const { documents } = useDocuments({ limit: 100, enabled: isAuthenticated });

  const requireAuth = () => {
    if (!isAuthenticated) {
      openSignInModal();
      return false;
    }
    return true;
  };
  const endRef = useRef<HTMLDivElement>(null);
  const [deleteTarget, setDeleteTarget] = useState<ConversationSummary | null>(null);
  const [deleting, setDeleting] = useState(false);

  const availableTags = useMemo(() => {
    const tagSet = new Set<string>();
    for (const doc of documents) {
      for (const tag of doc.tags) {
        tagSet.add(tag);
      }
    }
    return Array.from(tagSet).sort();
  }, [documents]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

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

  return (
    <div className="flex h-full overflow-hidden">
      {/* Compact conversation history panel */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-[var(--border)] bg-[var(--surface)] md:flex">
        <div className="flex items-center justify-between border-b border-[var(--border)] px-3 py-2.5">
          <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)]">
            <History className="h-3.5 w-3.5" />
            <span>History</span>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => {
              if (!requireAuth()) return;
              startNewConversation();
            }}
          >
            <Plus className="h-3.5 w-3.5" />
            New
          </Button>
        </div>

        <div className="flex-1 overflow-y-auto p-2">
          {!isAuthenticated ? (
            <div className="space-y-2 px-2 py-6 text-center">
              <p className="text-xs text-[var(--text-muted)]">
                Sign in with Google to view saved conversations.
              </p>
              <Button variant="primary" size="sm" onClick={openSignInModal}>
                Sign in
              </Button>
            </div>
          ) : historyLoading && conversations.length === 0 ? (
            <div className="flex items-center justify-center gap-2 py-8 text-xs text-[var(--text-muted)]">
              <Spinner />
              Loading…
            </div>
          ) : historyError ? (
            <div className="space-y-2 rounded-lg border border-[var(--danger)]/25 bg-[var(--danger-soft)] p-3 text-[11px] text-[var(--danger)]">
              <div className="flex items-start gap-1.5">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{historyError}</span>
              </div>
              <Button variant="secondary" size="sm" onClick={() => void refreshConversations()}>
                Retry
              </Button>
            </div>
          ) : conversations.length === 0 ? (
            <p className="px-2 py-6 text-center text-xs text-[var(--text-muted)]">
              No saved conversations yet.
            </p>
          ) : (
            <ul className="space-y-1">
              {conversations.map((conv) => {
                const isActive = conv.id === activeConversationId;
                return (
                  <li key={conv.id} className="group flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => void selectConversation(conv.id)}
                      className={cn(
                        "min-w-0 flex-1 rounded-lg px-2.5 py-2 text-left transition-colors",
                        isActive
                          ? "bg-[var(--surface-muted)] text-[var(--text)]"
                          : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]",
                      )}
                    >
                      <p className="truncate text-xs font-medium">{conv.title}</p>
                      <p className="mt-0.5 text-[10px] text-[var(--text-muted)]">
                        {formatRelativeDate(conv.updated_at)}
                      </p>
                    </button>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => setDeleteTarget(conv)}
                      aria-label={`Delete conversation ${conv.title}`}
                      className="h-7 w-7 opacity-0 transition-opacity group-hover:opacity-100 hover:text-[var(--danger)]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </aside>

      {/* Main chat pane */}
      <div className="mx-auto flex min-w-0 flex-1 max-w-4xl flex-col">
        <div className="flex shrink-0 items-center justify-between gap-2 border-b border-[var(--border)] px-4 py-2.5 lg:px-6">
          <p className="truncate text-xs text-[var(--text-muted)]">
            Saved to PostgreSQL · Streaming via{" "}
            <span className="font-mono">POST /api/v1/query/stream</span>
          </p>
          <div className="flex items-center gap-1.5">
            <Button variant="secondary" size="sm" onClick={startNewConversation} className="md:hidden">
              <Plus className="h-3.5 w-3.5" />
              New
            </Button>
            {activeConversationId && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  const current = conversations.find((c) => c.id === activeConversationId);
                  if (current) setDeleteTarget(current);
                }}
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete
              </Button>
            )}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-6 lg:px-6">
          {messagesLoading ? (
            <div className="flex h-full items-center justify-center gap-2 text-xs text-[var(--text-muted)]">
              <Spinner />
              Loading conversation…
            </div>
          ) : messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)]">
                <MessageSquareText className="h-5 w-5" />
              </div>
              <h2 className="text-sm font-semibold text-[var(--text)]">
                Ask questions grounded in your documents
              </h2>
              <p className="mt-1 max-w-md text-xs leading-relaxed text-[var(--text-muted)]">
                PSYCHOBOS retrieves the most relevant chunks from Zilliz Cloud and streams an answer
                from Gemini with clickable source citations and page numbers where available.
              </p>
              {historyError && (
                <p className="mt-3 rounded-lg border border-[var(--danger)]/25 bg-[var(--danger-soft)] px-3 py-1.5 text-xs text-[var(--danger)]">
                  {historyError}
                </p>
              )}
              {documents.length === 0 && (
                <p className="mt-3 rounded-lg border border-[var(--warning)]/25 bg-[var(--warning-soft)] px-3 py-1.5 text-xs text-[var(--warning)]">
                  Your knowledge base is empty. Upload documents first for grounded answers.
                </p>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              {messages.map((message) => (
                <MessageBubble key={message.id} message={message} />
              ))}
              <div ref={endRef} />
            </div>
          )}
        </div>

        <div className="shrink-0 border-t border-[var(--border)] bg-[var(--bg)] px-4 py-3 lg:px-6">
          {quotaNotice && (
            <div
              role="status"
              className="mb-2 flex items-center justify-between gap-2 rounded-lg border border-[var(--warning)]/25 bg-[var(--warning-soft)] px-3 py-2 text-xs text-[var(--warning)]"
            >
              <span>{quotaNotice.message}</span>
              {quotaNotice.retryAfterSeconds > 0 && (
                <span className="shrink-0 font-mono tabular-nums">
                  {quotaNotice.retryAfterSeconds}s
                </span>
              )}
            </div>
          )}
          <ChatComposer
            isStreaming={isStreaming}
            requireAuth={requireAuth}
            onSend={(question, options) =>
              void sendMessage(question, {
                topK: options.topK,
                filters: options.tag ? { tags: [options.tag] } : undefined,
              })
            }
            onStop={stopStreaming}
            availableTags={availableTags}
          />
        </div>
      </div>

      <Modal
        open={deleteTarget !== null}
        title="Delete conversation?"
        description={
          deleteTarget
            ? `This permanently deletes "${deleteTarget.title}" and all saved messages from PostgreSQL.`
            : undefined
        }
        onClose={() => !deleting && setDeleteTarget(null)}
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setDeleteTarget(null)}
              disabled={deleting}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              onClick={() => void confirmDelete()}
              disabled={deleting}
            >
              {deleting ? "Deleting…" : "Delete"}
            </Button>
          </>
        }
      />
    </div>
  );
}
