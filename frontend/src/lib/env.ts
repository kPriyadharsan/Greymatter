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

export const DEFAULT_MAX_UPLOAD_MB = 25;

export function parseMaxUploadMb(raw: string | undefined): number {
  const trimmed = raw?.trim();
  if (!trimmed) return DEFAULT_MAX_UPLOAD_MB;
  const parsed = Number(trimmed);
  if (!Number.isFinite(parsed) || parsed <= 0 || parsed > 500) {
    return DEFAULT_MAX_UPLOAD_MB;
  }
  return parsed;
}

export const ALLOWED_EXTENSIONS = [".pdf", ".txt", ".md"] as const;
export const MAX_UPLOAD_MB = parseMaxUploadMb(
  import.meta.env.VITE_MAX_UPLOAD_MB as string | undefined,
);
// Mirrors backend MAX_UPLOAD_MB (25 MB default locally; set both to 4 MB on Vercel).
export const CLIENT_MAX_FILE_BYTES = MAX_UPLOAD_MB * 1024 * 1024;
