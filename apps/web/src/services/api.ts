/**
 * Centralized, typed HTTP & SSE client for the PSYCHOBOS FastAPI backend.
 * Mirrors the exact REST contract defined in `apps/api/src/psychobos/api/routes/`.
 */

import { apiUrl } from "@/lib/env";
import type {
  ApiErrorEnvelope,
  ConversationDetail,
  ConversationListResponse,
  ConversationSummary,
  DeleteConversationResponse,
  DeleteDocumentResponse,
  DocumentListResponse,
  DocumentSummary,
  DocumentUploadResponse,
  HealthResponse,
  QueryRequest,
  QueryResponse,
  SourceCitation,
  StreamDonePayload,
  StreamErrorPayload,
} from "@/types/api";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function parseErrorPayload(text: string, status: number): ApiError {
  try {
    const parsed = JSON.parse(text) as Partial<ApiErrorEnvelope> & { detail?: string };
    if (parsed.error?.message) {
      return new ApiError(
        parsed.error.message,
        status,
        parsed.error.code ?? "API_ERROR",
        parsed.error.details ?? {},
      );
    }
    if (typeof parsed.detail === "string") {
      return new ApiError(parsed.detail, status, "HTTP_ERROR");
    }
  } catch {
    // Fall through to generic message
  }
  return new ApiError(
    text.trim() || `Request failed with status ${status}`,
    status,
    status >= 500 ? "SERVER_ERROR" : "HTTP_ERROR",
  );
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiError(
      "Unable to reach the PSYCHOBOS API. Verify the backend server is running.",
      0,
      "NETWORK_ERROR",
    );
  }

  if (!response.ok) {
    const text = await response.text();
    throw parseErrorPayload(text, response.status);
  }

  return (await response.json()) as T;
}

/** GET /health */
export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  let response: Response;
  try {
    response = await fetch(apiUrl("/health"), {
      method: "GET",
      headers: { Accept: "application/json" },
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiError(
      "Backend API is unreachable.",
      0,
      "NETWORK_ERROR",
    );
  }

  // /health returns 503 with valid HealthResponse JSON when Zilliz Cloud is degraded.
  const text = await response.text();
  try {
    const parsed = JSON.parse(text) as HealthResponse;
    if (parsed && typeof parsed.status === "string" && parsed.vector_db) {
      return parsed;
    }
  } catch {
    // Fall through
  }
  throw parseErrorPayload(text, response.status);
}

/** GET /api/v1/documents */
export async function listDocuments(params?: {
  limit?: number;
  offset?: number;
  tag?: string;
  signal?: AbortSignal;
}): Promise<DocumentListResponse> {
  const qs = new URLSearchParams();
  if (params?.limit != null) qs.set("limit", String(params.limit));
  if (params?.offset != null) qs.set("offset", String(params.offset));
  if (params?.tag?.trim()) qs.set("tag", params.tag.trim());
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson<DocumentListResponse>(`/api/v1/documents${suffix}`, {
    signal: params?.signal,
  });
}

/** GET /api/v1/documents/{doc_id} */
export async function getDocument(docId: string): Promise<DocumentSummary> {
  return requestJson<DocumentSummary>(`/api/v1/documents/${encodeURIComponent(docId)}`);
}

/** DELETE /api/v1/documents/{doc_id} */
export async function deleteDocument(docId: string): Promise<DeleteDocumentResponse> {
  return requestJson<DeleteDocumentResponse>(
    `/api/v1/documents/${encodeURIComponent(docId)}`,
    { method: "DELETE" },
  );
}

/** POST /api/v1/conversations */
export async function createConversation(title?: string): Promise<ConversationSummary> {
  return requestJson<ConversationSummary>("/api/v1/conversations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(title ? { title } : {}),
  });
}

/** GET /api/v1/conversations */
export async function listConversations(params?: {
  limit?: number;
  offset?: number;
  signal?: AbortSignal;
}): Promise<ConversationListResponse> {
  const qs = new URLSearchParams();
  if (params?.limit != null) qs.set("limit", String(params.limit));
  if (params?.offset != null) qs.set("offset", String(params.offset));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson<ConversationListResponse>(`/api/v1/conversations${suffix}`, {
    signal: params?.signal,
  });
}

/** GET /api/v1/conversations/{conversation_id} */
export async function getConversation(
  conversationId: string,
  signal?: AbortSignal,
): Promise<ConversationDetail> {
  return requestJson<ConversationDetail>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}`,
    { signal },
  );
}

/** DELETE /api/v1/conversations/{conversation_id} */
export async function deleteConversation(
  conversationId: string,
): Promise<DeleteConversationResponse> {
  return requestJson<DeleteConversationResponse>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}`,
    { method: "DELETE" },
  );
}

/**
 * POST /api/v1/documents (multipart/form-data)
 * Uses XMLHttpRequest to expose real byte-level upload progress.
 */
export function uploadDocument(options: {
  file: File;
  tags?: string[];
  overwrite?: boolean;
  onProgress?: (percent: number) => void;
}): Promise<DocumentUploadResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", apiUrl("/api/v1/documents"), true);
    xhr.setRequestHeader("Accept", "application/json");

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && options.onProgress) {
        options.onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as DocumentUploadResponse);
        } catch {
          reject(new ApiError("Malformed JSON returned by upload endpoint.", xhr.status));
        }
        return;
      }
      reject(parseErrorPayload(xhr.responseText, xhr.status));
    };

    xhr.onerror = () => {
      reject(
        new ApiError(
          "Upload failed due to a network error. Verify the backend API is running.",
          0,
          "NETWORK_ERROR",
        ),
      );
    };

    const formData = new FormData();
    formData.append("file", options.file);
    if (options.tags && options.tags.length > 0) {
      formData.append("tags", JSON.stringify(options.tags));
    }
    if (options.overwrite) {
      formData.append("overwrite", "true");
    }

    xhr.send(formData);
  });
}

/** POST /api/v1/query */
export async function queryRag(
  payload: QueryRequest,
  signal?: AbortSignal,
): Promise<QueryResponse> {
  return requestJson<QueryResponse>("/api/v1/query", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
}

export interface StreamCallbacks {
  onSources: (sources: SourceCitation[]) => void;
  onToken: (text: string) => void;
  onDone: (payload: StreamDonePayload) => void;
  onError: (error: StreamErrorPayload) => void;
}

/**
 * POST /api/v1/query/stream (Server-Sent Events)
 * Parses `event:` / `data:` blocks safely across arbitrary chunk boundaries.
 */
export async function streamQueryRag(
  payload: QueryRequest,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(apiUrl("/api/v1/query/stream"), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify(payload),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      return;
    }
    throw new ApiError(
      "Unable to reach the streaming endpoint. Verify the backend API is running.",
      0,
      "NETWORK_ERROR",
    );
  }

  if (!response.ok) {
    const text = await response.text();
    throw parseErrorPayload(text, response.status);
  }

  if (!response.body) {
    throw new ApiError("Streaming response body is unavailable.", 0, "STREAM_ERROR");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let receivedTerminalEvent = false;

  const dispatchBlock = (block: string) => {
    const lines = block.split(/\r?\n/);
    let eventName = "message";
    const dataLines: string[] = [];

    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }

    if (dataLines.length === 0) return;
    const rawData = dataLines.join("\n");

    let parsed: unknown;
    try {
      parsed = JSON.parse(rawData);
    } catch {
      callbacks.onError({ code: "STREAM_PARSE_ERROR", message: "Received malformed SSE payload." });
      receivedTerminalEvent = true;
      return;
    }

    switch (eventName) {
      case "sources":
        callbacks.onSources(parsed as SourceCitation[]);
        break;
      case "token": {
        const tokenObj = parsed as { text?: string };
        if (typeof tokenObj.text === "string") {
          callbacks.onToken(tokenObj.text);
        }
        break;
      }
      case "done":
        receivedTerminalEvent = true;
        callbacks.onDone(parsed as StreamDonePayload);
        break;
      case "error":
        receivedTerminalEvent = true;
        callbacks.onError(parsed as StreamErrorPayload);
        break;
      default:
        break;
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() ?? "";
      for (const block of parts) {
        if (block.trim()) dispatchBlock(block);
      }
    }

    buffer += decoder.decode();
    if (buffer.trim()) {
      dispatchBlock(buffer);
    }

    if (!receivedTerminalEvent && !signal?.aborted) {
      callbacks.onError({
        code: "STREAM_INTERRUPTED",
        message: "Response stream ended before completion.",
      });
    }
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      return;
    }
    throw new ApiError("Connection interrupted while streaming answer.", 0, "STREAM_INTERRUPTED");
  } finally {
    reader.releaseLock();
  }
}
