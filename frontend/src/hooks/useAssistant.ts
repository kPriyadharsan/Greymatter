import { useCallback, useEffect, useRef, useState } from "react";
import { BRAND_STORAGE_KEYS } from "@/lib/brand";
import {
  ApiError,
  createConversation,
  deleteConversation,
  getConversation,
  listConversations,
  renameConversation as apiRenameConversation,
  streamQueryRag,
} from "@/services/api";
import type {
  ChatMessage,
  ConversationSummary,
  PersistedMessage,
  QueryFilters,
} from "@/types/api";

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function toChatMessage(msg: PersistedMessage): ChatMessage {
  const citedIndices = msg.citations.filter((c) => c.cited).map((c) => c.index);
  return {
    id: msg.id,
    role: msg.role,
    content: msg.content,
    sources: msg.citations,
    citedIndices,
    invalidCitationIndices: [],
    citationStatus: msg.citation_status ?? undefined,
    citationWarning: msg.citation_warning,
    model: msg.model ?? undefined,
    latencyMs: msg.latency_ms ?? undefined,
    error:
      msg.status === "failed"
        ? (msg.citation_warning ?? "Generation failed.")
        : msg.status === "interrupted"
          ? "Response was interrupted before completion."
          : undefined,
    isStreaming: false,
    createdAt: msg.created_at,
  };
}

export function useAssistant(enabled = true) {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [historyLoading, setHistoryLoading] = useState(enabled);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [messagesLoading, setMessagesLoading] = useState(false);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [quotaNotice, setQuotaNotice] = useState<{
    message: string;
    retryAfterSeconds: number;
    isDaily: boolean;
  } | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!quotaNotice || quotaNotice.retryAfterSeconds <= 0) return;
    const timer = window.setInterval(() => {
      setQuotaNotice((prev) =>
        prev && prev.retryAfterSeconds > 0
          ? { ...prev, retryAfterSeconds: Math.max(0, prev.retryAfterSeconds - 1) }
          : prev,
      );
    }, 1000);
    return () => window.clearInterval(timer);
  }, [quotaNotice]);

  const refreshConversations = useCallback(
    async (signal?: AbortSignal) => {
      if (!enabled) {
        setConversations([]);
        setActiveConversationId(null);
        setMessages([]);
        setHistoryError(null);
        setHistoryLoading(false);
        return;
      }
      setHistoryLoading(true);
      try {
        const res = await listConversations({ limit: 50, signal });
        setConversations(res.items);
        setHistoryError(null);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setHistoryError(
          err instanceof ApiError ? err.message : "Unable to load conversation history.",
        );
      } finally {
        setHistoryLoading(false);
      }
    },
    [enabled],
  );

  useEffect(() => {
    const controller = new AbortController();
    void refreshConversations(controller.signal);
    return () => controller.abort();
  }, [refreshConversations]);

  const selectConversation = useCallback(async (conversationId: string) => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
    setActiveConversationId(conversationId);
    setMessagesLoading(true);
    try {
      const detail = await getConversation(conversationId);
      setMessages(detail.messages.map(toChatMessage));
      setHistoryError(null);
    } catch (err) {
      setHistoryError(
        err instanceof ApiError ? err.message : "Failed to load conversation messages.",
      );
    } finally {
      setMessagesLoading(false);
    }
  }, []);

  const startNewConversation = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
    setActiveConversationId(null);
    setMessages([]);
  }, []);

  const renameConversation = useCallback(async (conversationId: string, title: string) => {
    const updated = await apiRenameConversation(conversationId, title);
    setConversations((prev) =>
      prev
        .map((c) => (c.id === conversationId ? updated : c))
        .sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()),
    );
    return updated;
  }, []);

  const removeConversation = useCallback(
    async (conversationId: string) => {
      await deleteConversation(conversationId);
      setConversations((prev) => prev.filter((c) => c.id !== conversationId));
      if (activeConversationId === conversationId) {
        startNewConversation();
      }
    },
    [activeConversationId, startNewConversation],
  );

  const stopStreaming = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
    setMessages((prev) =>
      prev.map((m) => (m.isStreaming ? { ...m, isStreaming: false } : m)),
    );
  }, []);

  const sendMessage = useCallback(
    async (
      question: string,
      options?: { topK?: number; filters?: QueryFilters },
    ) => {
      const trimmed = question.trim();
      if (!trimmed || isStreaming) return;
      setQuotaNotice(null);

      let convId = activeConversationId;
      if (!convId) {
        try {
          const created = await createConversation();
          convId = created.id;
          setActiveConversationId(created.id);
          setConversations((prev) => [created, ...prev]);
          setHistoryError(null);
        } catch (err) {
          setHistoryError(
            err instanceof ApiError
              ? err.message
              : "Unable to create persistent conversation in PostgreSQL.",
          );
          return;
        }
      }

      const userMsg: ChatMessage = {
        id: makeId(),
        role: "user",
        content: trimmed,
        createdAt: new Date().toISOString(),
      };

      const assistantId = makeId();
      const assistantMsg: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
        sources: [],
        isStreaming: true,
        createdAt: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setIsStreaming(true);

      const controller = new AbortController();
      abortRef.current = controller;

      const updateAssistant = (updater: (msg: ChatMessage) => ChatMessage) => {
        setMessages((prev) => prev.map((m) => (m.id === assistantId ? updater(m) : m)));
      };

      try {
        await streamQueryRag(
          {
            question: trimmed,
            conversation_id: convId,
            top_k: options?.topK,
            filters: options?.filters,
            include_snippets: true,
          },
          {
            onSources: (sources) => {
              updateAssistant((m) => ({ ...m, sources }));
            },
            onToken: (text) => {
              updateAssistant((m) => ({ ...m, content: m.content + text }));
            },
            onDone: (payload) => {
              updateAssistant((m) => {
                const validIds = new Set(payload.cited_indices ?? []);
                const annotatedSources = (m.sources ?? []).map((src) => ({
                  ...src,
                  cited: validIds.has(src.index),
                }));
                return {
                  ...m,
                  sources: annotatedSources,
                  citedIndices: payload.cited_indices ?? [],
                  invalidCitationIndices: payload.invalid_citation_indices ?? [],
                  citationStatus: payload.citation_status,
                  citationWarning: payload.citation_warning ?? null,
                  model: payload.model,
                  usage: payload.usage,
                  latencyMs: payload.latency_ms,
                  isStreaming: false,
                };
              });
            },
            onError: (err) => {
              const isQuota =
                err.code === "GEMINI_RATE_LIMITED" || err.code === "GEMINI_DAILY_QUOTA_LIMITED";
              if (isQuota) {
                const isDaily = err.code === "GEMINI_DAILY_QUOTA_LIMITED";
                setQuotaNotice({
                  message: isDaily
                    ? "The daily chat request budget has been reached. Please retry after the daily quota resets."
                    : "The AI assistant is temporarily rate-limited. Please retry after the indicated delay.",
                  retryAfterSeconds: isDaily ? 0 : (err.retry_after_seconds ?? 20),
                  isDaily,
                });
                // Preserve unsent question in sessionStorage without leaving duplicate empty turn.
                if (typeof window !== "undefined") {
                  window.sessionStorage.setItem(BRAND_STORAGE_KEYS.pendingQuestion, trimmed);
                  window.sessionStorage.removeItem(BRAND_STORAGE_KEYS.legacyPendingQuestion);
                }
                setMessages((prev) => prev.filter((m) => m.id !== userMsg.id && m.id !== assistantId));
                return;
              }
              updateAssistant((m) => ({
                ...m,
                error: `${err.code}: ${err.message}`,
                isStreaming: false,
              }));
            },
          },
          controller.signal,
        );
      } catch (err) {
        const message =
          err instanceof ApiError
            ? `${err.code}: ${err.message}`
            : "An unexpected error occurred while querying the assistant.";
        updateAssistant((m) => ({
          ...m,
          error: message,
          isStreaming: false,
        }));
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
        setIsStreaming(false);
        updateAssistant((m) => (m.isStreaming ? { ...m, isStreaming: false } : m));
        void refreshConversations();
      }
    },
    [activeConversationId, isStreaming, refreshConversations],
  );

  return {
    conversations,
    activeConversationId,
    historyLoading,
    historyError,
    messagesLoading,
    messages,
    isStreaming,
    quotaNotice,
    dismissQuotaNotice: () => setQuotaNotice(null),
    sendMessage,
    stopStreaming,
    startNewConversation,
    selectConversation,
    renameConversation,
    removeConversation,
    refreshConversations,
  };
}
