import { useCallback, useEffect, useState } from "react";
import { ApiError, fetchHealth } from "@/services/api";
import type { HealthResponse } from "@/types/api";

export function useHealth(pollIntervalMs = 30_000) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    try {
      const data = await fetchHealth(signal);
      setHealth(data);
      setError(null);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setHealth(null);
      setError(err instanceof ApiError ? err.message : "Failed to check backend health.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);

    if (pollIntervalMs <= 0) {
      return () => controller.abort();
    }

    const timer = window.setInterval(() => {
      void refresh();
    }, pollIntervalMs);

    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [pollIntervalMs, refresh]);

  return { health, loading, error, refresh };
}
