/**
 * Centralized frontend environment helpers.
 * Never store backend secrets (Gemini / Zilliz Cloud API keys) in `VITE_*` variables.
 */

const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

export const API_BASE_URL = rawBaseUrl.trim().replace(/\/+$/, "");

export function apiUrl(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

export const ALLOWED_EXTENSIONS = [".pdf", ".txt", ".md"] as const;
export const CLIENT_MAX_FILE_BYTES = 25 * 1024 * 1024; // Mirrors backend default MAX_UPLOAD_MB=25
