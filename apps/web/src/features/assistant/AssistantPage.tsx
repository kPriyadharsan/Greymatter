import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  History,
  Plus,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ChatComposer } from "@/components/chat/ChatComposer";
import { MessageBubble } from "@/components/chat/MessageBubble";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { Modal } from "@/components/ui/Modal";
import { Spinner } from "@/components/ui/Spinner";
import { useAuth } from "@/contexts/AuthContext";
import { useAssistant } from "@/hooks/useAssistant";
import { useDocuments } from "@/hooks/useDocuments";
import { cn, formatRelativeDate } from "@/lib/format";
import type { ConversationSummary } from "@/types/api";

const EXAMPLE_PROMPTS = [
  "What are the main ideas in my documents?",
  "Summarize this book.",
  "Explain the important concepts.",
  "Compare the information across my documents.",
] as const;

export function AssistantPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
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

  const { documents, loading: docsLoading } = useDocuments({
    limit: 200,
    enabled: isAuthenticated,
  });

  // Eligible indexed documents only (no empty/svg placeholders).
  const eligibleDocs = useMemo(
    () =>
      documents.filter(
        (d) =>
          Boolean(d.filename?.trim()) &&
          d.file_type.toLowerCase() !== "svg" &&
          (d.status === "indexed" || !d.status),
      ),
    [documents],
  );

  const [selectedDocIds, setSelectedDocIds] = useState<string[]>(() => {
    const docId = searchParams.get("docId");
    return docId ? [docId] : [];
  });
  const [draftPrompt, setDraftPrompt] = useState<string | null>(null);

  const lastHandledDocIdRef = useRef<string | null>(searchParams.get("docId"));

  // Sync URL ?docId=... when navigating from My Library -> Ask about this document,
  // without resetting the active conversation when changing the scope dropdown directly.
  useEffect(() => {
    const paramDocId = searchParams.get("docId");
    if (paramDocId === lastHandledDocIdRef.current) return;
    lastHandledDocIdRef.current = paramDocId;
    if (paramDocId) {
      setSelectedDocIds([paramDocId]);
      startNewConversation();
    } else {
      setSelectedDocIds([]);
    }
  }, [searchParams, startNewConversation]);

  const handleChangeSelectedDocIds = (nextIds: string[]) => {
    setSelectedDocIds(nextIds);
    const next = new URLSearchParams(searchParams);
    if (nextIds.length === 1) {
      lastHandledDocIdRef.current = nextIds[0];
      next.set("docId", nextIds[0]);
    } else {
      lastHandledDocIdRef.current = null;
      next.delete("docId");
    }
    setSearchParams(next, { replace: true });
  };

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

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = (question: string) => {
    void sendMessage(question, {
      filters: selectedDocIds.length > 0 ? { doc_ids: selectedDocIds } : undefined,
    });
  };

  const handleExampleClick = (prompt: string) => {
    if (!isAuthenticated) {
      setDraftPrompt(prompt);
      openSignInModal();
      return;
    }
    if (eligibleDocs.length === 0) return;
    handleSend(prompt);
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

  const activeDocNames = eligibleDocs
    .filter((d) => selectedDocIds.includes(d.doc_id))
    .map((d) => d.title || d.filename);

  return (
    <div className="flex h-full overflow-hidden bg-[var(--bg)]">
      {/* Compact Conversation History Rail */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-[var(--border)] bg-[var(--sidebar-bg)] md:flex">
        <div className="flex items-center justify-between border-b border-[var(--border)] px-3.5 py-3">
          <div className="flex items-center gap-1.5 text-[12px] font-medium text-[var(--text-secondary)]">
            <History className="h-3.5 w-3.5" />
            <span>History</span>
          </div>
          <Button
            variant="secondary"
            size="sm"
            className="h-7 rounded-full px-3 text-[12px]"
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
            <div className="space-y-2.5 px-2 py-6 text-center">
              <p className="text-[12px] text-[var(--text-secondary)]">
                Sign in to see your saved conversations.
              </p>
              <Button
                variant="primary"
                size="sm"
                className="rounded-full bg-[var(--brand)] px-4 text-white hover:bg-[var(--accent-hover)]"
                onClick={openSignInModal}
              >
                Sign in
              </Button>
            </div>
          ) : historyLoading && conversations.length === 0 ? (
            <div className="flex items-center justify-center gap-2 py-8 text-[12px] text-[var(--text-muted)]">
              <Spinner />
              Loading…
            </div>
          ) : historyError ? (
            <div className="space-y-2 rounded-[12px] border border-[var(--danger)]/25 bg-[var(--danger-soft)] p-3 text-[12px] text-[var(--danger)]">
              <div className="flex items-start gap-1.5">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{historyError}</span>
              </div>
              <Button
                variant="secondary"
                size="sm"
                className="rounded-full"
                onClick={() => void refreshConversations()}
              >
                Retry
              </Button>
            </div>
          ) : conversations.length === 0 ? (
            <p className="px-2 py-6 text-center text-[12px] text-[var(--text-muted)]">
              Your conversations will appear here.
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
                        "min-w-0 flex-1 rounded-[10px] px-2.5 py-2 text-left transition-colors",
                        isActive
                          ? "bg-[var(--surface-hover)] text-[var(--text)]"
                          : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]/70 hover:text-[var(--text)]",
                      )}
                    >
                      <p className="truncate text-[13px] font-medium">{conv.title}</p>
                      <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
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

      {/* Main Research Workspace */}
      <div className="mx-auto flex min-w-0 flex-1 max-w-4xl flex-col">
        {/* Clean Header */}
        <div className="flex shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-4 py-3 lg:px-8">
          <div className="min-w-0">
            <h1 className="truncate text-[18px] font-semibold tracking-tight text-[var(--text)]">
              Ask your library
            </h1>
            <p className="hidden truncate text-[12px] text-[var(--text-secondary)] sm:block">
              {activeDocNames.length === 1
                ? `Searching in "${activeDocNames[0]}"`
                : activeDocNames.length > 1
                  ? `Searching in ${activeDocNames.length} selected documents`
                  : "Ask questions about your uploaded documents and get clear answers with relevant sources."}
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <Link to="/knowledge-base">
              <Button variant="ghost" size="sm" className="rounded-full text-[var(--text-secondary)]">
                <BookOpen className="h-3.5 w-3.5" />
                My Library
              </Button>
            </Link>
            <Button
              variant="secondary"
              size="sm"
              className="rounded-full md:hidden"
              onClick={startNewConversation}
            >
              <Plus className="h-3.5 w-3.5" />
              New
            </Button>
            {activeConversationId && (
              <Button
                variant="ghost"
                size="sm"
                className="rounded-full text-[var(--text-secondary)] hover:text-[var(--danger)]"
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

        {/* Conversation / Empty State Canvas */}
        <div className="flex-1 overflow-y-auto px-4 py-8 lg:px-8">
          {messagesLoading ? (
            <div className="flex h-full items-center justify-center gap-2 text-[13px] text-[var(--text-secondary)]">
              <Spinner />
              Loading conversation…
            </div>
          ) : messages.length === 0 ? (
            isAuthenticated && !docsLoading && eligibleDocs.length === 0 ? (
              <div className="flex h-full items-center justify-center">
                <EmptyState
                  icon={<Upload className="h-5 w-5 text-[var(--brand)]" />}
                  title="Your library is still empty."
                  description="Upload your first document to start asking questions and discovering useful information."
                  action={
                    <Button
                      variant="primary"
                      size="sm"
                      className="rounded-full bg-[var(--brand)] px-5 text-white hover:bg-[var(--accent-hover)]"
                      onClick={() => navigate("/upload?mode=new")}
                    >
                      <Upload className="h-3.5 w-3.5" />
                      Upload document
                    </Button>
                  }
                />
              </div>
            ) : (
              <div className="mx-auto flex h-full max-w-2xl flex-col items-center justify-center text-center">
                <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--ai-soft)] text-[var(--ai-accent)]">
                  <Sparkles className="h-6 w-6" />
                </div>
                <h2 className="text-[28px] font-semibold tracking-tight text-[var(--text)] sm:text-[34px]">
                  Ask your library
                </h2>
                <p className="mt-2 max-w-md text-[15px] leading-relaxed text-[var(--text-secondary)]">
                  Your documents hold the answers. Ask anything and explore what you've uploaded.
                </p>

                {/* Interactive suggested prompts */}
                <div className="mt-8 grid w-full grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {EXAMPLE_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleExampleClick(prompt)}
                      className="rounded-[14px] border border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-left text-[13px] font-medium text-[var(--text-body)] transition-colors hover:border-[var(--ai-accent)]/40 hover:bg-[var(--ai-soft)]/50 hover:text-[var(--text)]"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            )
          ) : (
            <div className="mx-auto max-w-3xl space-y-6">
              {messages.map((message) => (
                <MessageBubble key={message.id} message={message} />
              ))}
              <div ref={endRef} />
            </div>
          )}
        </div>

        {/* Composer */}
        <div className="shrink-0 border-t border-[var(--border)] bg-[var(--bg)] px-4 py-4 lg:px-8">
          <div className="mx-auto max-w-3xl">
            {quotaNotice && (
              <div
                role="status"
                className="mb-3 flex items-center justify-between gap-2 rounded-[10px] border border-[var(--warning)]/25 bg-[var(--warning-soft)] px-3.5 py-2 text-[13px] text-[var(--warning)]"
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
              documents={eligibleDocs}
              selectedDocIds={selectedDocIds}
              onChangeSelectedDocIds={handleChangeSelectedDocIds}
              requireAuth={requireAuth}
              onSend={handleSend}
              onStop={stopStreaming}
              externalDraft={draftPrompt}
              onClearExternalDraft={() => setDraftPrompt(null)}
            />
          </div>
        </div>
      </div>

      <Modal
        open={deleteTarget !== null}
        title="Delete conversation?"
        description={
          deleteTarget
            ? `This permanently deletes "${deleteTarget.title}" and its messages.`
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
    </div>
  );
}
