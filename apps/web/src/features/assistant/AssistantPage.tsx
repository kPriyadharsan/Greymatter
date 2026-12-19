import { useEffect, useRef } from "react";
import { Sparkles, Upload } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { ChatComposer } from "@/components/chat/ChatComposer";
import { MessageBubble } from "@/components/chat/MessageBubble";
import { Spinner } from "@/components/ui/Spinner";
import { useAuth } from "@/contexts/AuthContext";
import { useChat } from "@/contexts/ChatContext";

export function AssistantPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { isAuthenticated, openSignInModal } = useAuth();
  const {
    messagesLoading,
    messages,
    isStreaming,
    quotaNotice,
    sendMessage,
    stopStreaming,
    startNewConversation,
    selectedDocIds,
    setSelectedDocIds,
    eligibleDocs,
    eligibleDocCount,
    docsLoading,
    docsError,
  } = useChat();

  const lastHandledDocIdRef = useRef<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  // Respect ?docId=... deep links from My Library -> Ask about this document.
  useEffect(() => {
    const paramDocId = searchParams.get("docId");
    if (!paramDocId || paramDocId === lastHandledDocIdRef.current) return;
    lastHandledDocIdRef.current = paramDocId;
    setSelectedDocIds([paramDocId]);
    startNewConversation();
  }, [searchParams, setSelectedDocIds, startNewConversation]);

  // Auto-scroll to latest message content.
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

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

  const handleSend = (question: string) => {
    void sendMessage(question, {
      filters: selectedDocIds.length > 0 ? { doc_ids: selectedDocIds } : undefined,
    });
  };

  const availableDocIds = new Set(eligibleDocs.map((d) => d.doc_id));
  const libraryEmpty = isAuthenticated && !docsLoading && !docsError && eligibleDocCount === 0;
  const showEmptyChatCanvas = messages.length === 0 && !messagesLoading;

  return (
    <div className="flex h-full flex-col overflow-hidden bg-[var(--bg)]">
      {/* Main Reading / Conversation Area */}
      <div className="flex-1 overflow-y-auto px-4 py-6 lg:px-8">
        {messagesLoading ? (
          <div className="flex h-full items-center justify-center gap-2 text-[13px] text-[var(--text-secondary)]">
            <Spinner />
            Loading conversation…
          </div>
        ) : showEmptyChatCanvas ? (
          <div className="flex h-full flex-col items-center justify-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--ai-soft)] text-[var(--ai-accent)]">
              <Sparkles className="h-6 w-6" strokeWidth={1.75} />
            </div>

            {libraryEmpty && (
              <div className="mt-4 flex flex-col items-center gap-2.5 text-center">
                <p className="text-[14px] text-[var(--text-secondary)]">
                  Upload a document to start a new chat.
                </p>
                <Link
                  to="/upload?mode=new"
                  className="inline-flex h-9 items-center gap-1.5 rounded-full bg-[var(--brand)] px-4 text-[13px] font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
                >
                  <Upload className="h-3.5 w-3.5" />
                  Upload document
                </Link>
              </div>
            )}
          </div>
        ) : (
          <div className="mx-auto max-w-3xl space-y-6 pb-4">
            {messages.map((message) => (
              <MessageBubble
                key={message.id}
                message={message}
                availableDocIds={availableDocIds}
              />
            ))}
            <div ref={endRef} />
          </div>
        )}
      </div>

      {/* Naturally Anchored Bottom Composer */}
      <div className="shrink-0 bg-[var(--bg)] px-4 pb-5 pt-2 lg:px-8">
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
            disabled={libraryEmpty && messages.length === 0}
          />
        </div>
      </div>
    </div>
  );
}
