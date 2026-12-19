import { useCallback, useRef, useState } from "react";
import { ApiError, streamQueryRag } from "@/services/api";
import type { ChatMessage, QueryFilters } from "@/types/api";

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export function useAssistant() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const stopStreaming = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
    setMessages((prev) =>
      prev.map((m) => (m.isStreaming ? { ...m, isStreaming: false } : m)),
    );
  }, []);

  const clearConversation = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
    setMessages([]);
  }, []);

  const sendMessage = useCallback(
    async (
      question: string,
      options?: { topK?: number; filters?: QueryFilters },
    ) => {
      const trimmed = question.trim();
      if (!trimmed || isStreaming) return;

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
      }
    },
    [isStreaming],
  );

  return {
    messages,
    isStreaming,
    sendMessage,
    stopStreaming,
    clearConversation,
  };
}
