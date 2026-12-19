import { useEffect, useMemo, useRef } from "react";
import { MessageSquareText, Trash2 } from "lucide-react";
import { ChatComposer } from "@/components/chat/ChatComposer";
import { MessageBubble } from "@/components/chat/MessageBubble";
import { Button } from "@/components/ui/Button";
import { useAssistant } from "@/hooks/useAssistant";
import { useDocuments } from "@/hooks/useDocuments";

export function AssistantPage() {
  const { messages, isStreaming, sendMessage, stopStreaming, clearConversation } = useAssistant();
  const { documents } = useDocuments({ limit: 100 });
  const endRef = useRef<HTMLDivElement>(null);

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

  return (
    <div className="mx-auto flex h-full max-w-4xl flex-col">
      {/* Sub-header toolbar */}
      <div className="flex shrink-0 items-center justify-between border-b border-[var(--border)] px-4 py-2.5 lg:px-6">
        <p className="text-xs text-[var(--text-muted)]">
          Streaming via <span className="font-mono">POST /api/v1/query/stream</span>
        </p>
        <Button
          variant="ghost"
          size="sm"
          onClick={clearConversation}
          disabled={messages.length === 0}
        >
          <Trash2 className="h-3.5 w-3.5" />
          Clear
        </Button>
      </div>

      {/* Messages area */}
      <div className="flex-1 overflow-y-auto px-4 py-6 lg:px-6">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)]">
              <MessageSquareText className="h-5 w-5" />
            </div>
            <h2 className="text-sm font-semibold text-[var(--text)]">
              Ask questions grounded in your documents
            </h2>
            <p className="mt-1 max-w-md text-xs leading-relaxed text-[var(--text-muted)]">
              PSYCHOBOS retrieves the most relevant chunks from Qdrant and streams an answer from
              Gemini with clickable source citations and page numbers where available.
            </p>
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

      {/* Composer footer */}
      <div className="shrink-0 border-t border-[var(--border)] bg-[var(--bg)] px-4 py-3 lg:px-6">
        <ChatComposer
          isStreaming={isStreaming}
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
  );
}
