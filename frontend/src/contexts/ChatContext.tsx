import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useAuth } from "@/contexts/AuthContext";
import { useAssistant } from "@/hooks/useAssistant";
import { ApiError, listDocuments } from "@/services/api";
import type {
  ChatMessage,
  ConversationSummary,
  DocumentSummary,
  QueryFilters,
} from "@/types/api";

interface ChatContextValue {
  // Conversation persistence
  conversations: ConversationSummary[];
  activeConversationId: string | null;
  historyLoading: boolean;
  historyError: string | null;
  messagesLoading: boolean;
  messages: ChatMessage[];
  isStreaming: boolean;
  quotaNotice: { message: string; retryAfterSeconds: number; isDaily: boolean } | null;
  sendMessage: (
    question: string,
    options?: { topK?: number; filters?: QueryFilters },
  ) => Promise<void>;
  stopStreaming: () => void;
  startNewConversation: () => void;
  selectConversation: (conversationId: string) => Promise<void>;
  renameConversation: (conversationId: string, title: string) => Promise<ConversationSummary>;
  removeConversation: (conversationId: string) => Promise<void>;
  refreshConversations: () => Promise<void>;

  // Selected document scope persisted across navigation
  selectedDocIds: string[];
  setSelectedDocIds: (ids: string[]) => void;

  // Real library eligibility for "+ New Chat"
  eligibleDocs: DocumentSummary[];
  eligibleDocCount: number | null;
  docsLoading: boolean;
  docsError: string | null;
  refreshLibrary: () => Promise<void>;
}

const ChatContext = createContext<ChatContextValue | null>(null);

export function ChatProvider({ children }: { children: ReactNode }) {
  const { isAuthenticated } = useAuth();
  const assistant = useAssistant(isAuthenticated);

  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [docsLoading, setDocsLoading] = useState(false);
  const [docsError, setDocsError] = useState<string | null>(null);

  const refreshLibrary = useCallback(
    async (signal?: AbortSignal) => {
      if (!isAuthenticated) {
        setDocs([]);
        setDocsError(null);
        setDocsLoading(false);
        return;
      }
      setDocsLoading(true);
      try {
        const res = await listDocuments({ limit: 200, sort: "recent_updated", signal });
        setDocs(res.items);
        setDocsError(null);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        // Never treat a failed API call as an empty library.
        setDocsError(
          err instanceof ApiError ? err.message : "Unable to check your document library.",
        );
      } finally {
        setDocsLoading(false);
      }
    },
    [isAuthenticated],
  );

  useEffect(() => {
    const controller = new AbortController();
    void refreshLibrary(controller.signal);
    return () => controller.abort();
  }, [refreshLibrary]);

  // Clear selected docs when signing out.
  useEffect(() => {
    if (!isAuthenticated) {
      setSelectedDocIds([]);
    }
  }, [isAuthenticated]);

  const eligibleDocs = useMemo(
    () =>
      docs.filter(
        (d) =>
          Boolean(d.filename?.trim()) &&
          d.file_type.toLowerCase() !== "svg" &&
          (d.status === "indexed" || !d.status),
      ),
    [docs],
  );

  // null while loading or on API error so UI never falsely disables/enables as "empty".
  const eligibleDocCount = !isAuthenticated
    ? 0
    : docsLoading && docs.length === 0
      ? null
      : docsError
        ? null
        : eligibleDocs.length;

  const value: ChatContextValue = {
    conversations: assistant.conversations,
    activeConversationId: assistant.activeConversationId,
    historyLoading: assistant.historyLoading,
    historyError: assistant.historyError,
    messagesLoading: assistant.messagesLoading,
    messages: assistant.messages,
    isStreaming: assistant.isStreaming,
    quotaNotice: assistant.quotaNotice,
    sendMessage: assistant.sendMessage,
    stopStreaming: assistant.stopStreaming,
    startNewConversation: assistant.startNewConversation,
    selectConversation: assistant.selectConversation,
    renameConversation: assistant.renameConversation,
    removeConversation: assistant.removeConversation,
    refreshConversations: assistant.refreshConversations,
    selectedDocIds,
    setSelectedDocIds,
    eligibleDocs,
    eligibleDocCount,
    docsLoading,
    docsError,
    refreshLibrary,
  };

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useChat(): ChatContextValue {
  const ctx = useContext(ChatContext);
  if (!ctx) {
    throw new Error("useChat must be used within a ChatProvider.");
  }
  return ctx;
}
