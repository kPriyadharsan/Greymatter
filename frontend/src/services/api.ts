import type {
  HealthResponse,
  HumanApprovalResumeRequest,
  SandboxCheckRequest,
  SandboxCheckResponse,
  WorkflowCatalogItem,
  WorkflowId,
  WorkflowRunRequest,
  WorkflowRunResponse,
} from "../types/api";

const rawBase = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").trim();
export const API_BASE_URL = rawBase.replace(/\/+$/, "");

const REQUEST_TIMEOUT_MS = 10_000;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code = "API_ERROR") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

interface ErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
  };
  detail?: string;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal: init?.signal ?? controller.signal,
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers ?? {}),
      },
    });

    const text = await response.text();
    if (!response.ok) {
      let message = `Request failed (${response.status})`;
      let code = response.status >= 500 ? "SERVER_ERROR" : "HTTP_ERROR";
      try {
        const parsed = JSON.parse(text) as ErrorEnvelope;
        if (parsed.error?.message) {
          message = parsed.error.message;
          code = parsed.error.code ?? code;
        } else if (typeof parsed.detail === "string") {
          message = parsed.detail;
        }
      } catch {
        // Keep safe fallback message.
      }
      throw new ApiError(message, response.status, code);
    }

    try {
      return JSON.parse(text) as T;
    } catch {
      throw new ApiError("Received an invalid JSON response from the API.", response.status, "INVALID_JSON");
    }
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(
        `Request timed out after ${REQUEST_TIMEOUT_MS / 1000}s. Verify the backend is running.`,
        0,
        "TIMEOUT",
      );
    }
    throw new ApiError(
      `Unable to reach backend API at ${API_BASE_URL}. Confirm the server is running and CORS allows this origin.`,
      0,
      "NETWORK_ERROR",
    );
  } finally {
    window.clearTimeout(timeout);
  }
}

export const api = {
  getHealth: (signal?: AbortSignal) => requestJson<HealthResponse>("/api/v1/health", { signal }),
  listWorkflows: (signal?: AbortSignal) =>
    requestJson<WorkflowCatalogItem[]>("/api/v1/workflows", { signal }),
  getWorkflow: (workflowId: WorkflowId, signal?: AbortSignal) =>
    requestJson<WorkflowCatalogItem>(`/api/v1/workflows/${encodeURIComponent(workflowId)}`, {
      signal,
    }),
  runWorkflow: (workflowId: WorkflowId, payload: WorkflowRunRequest) =>
    requestJson<WorkflowRunResponse>(`/api/v1/workflows/${encodeURIComponent(workflowId)}/run`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resumeHumanApproval: (payload: HumanApprovalResumeRequest) =>
    requestJson<WorkflowRunResponse>("/api/v1/workflows/human-approval/resume", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  checkSandboxPolicy: (payload: SandboxCheckRequest) =>
    requestJson<SandboxCheckResponse>("/api/v1/sandbox/check", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
