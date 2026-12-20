import { useCallback, useEffect, useState } from "react";
import { BRAND_STORAGE_KEYS } from "../config/brand";
import type { LocalRunRecord, WorkflowId, WorkflowRunResponse } from "../types/api";

interface ProgressState {
  completedWorkflows: WorkflowId[];
  recentRuns: LocalRunRecord[];
}

function readStored(): ProgressState {
  try {
    const raw =
      localStorage.getItem(BRAND_STORAGE_KEYS.progress) ??
      localStorage.getItem(BRAND_STORAGE_KEYS.legacyProgress);
    if (!raw) return { completedWorkflows: [], recentRuns: [] };
    const parsed = JSON.parse(raw) as Partial<ProgressState>;
    return {
      completedWorkflows: Array.isArray(parsed.completedWorkflows) ? parsed.completedWorkflows : [],
      recentRuns: Array.isArray(parsed.recentRuns) ? parsed.recentRuns : [],
    };
  } catch {
    return { completedWorkflows: [], recentRuns: [] };
  }
}

/** Browser-local progress tracker (NOT durable server-side history). */
export function useLocalProgress() {
  const [progress, setProgress] = useState<ProgressState>(readStored);

  useEffect(() => {
    try {
      localStorage.setItem(BRAND_STORAGE_KEYS.progress, JSON.stringify(progress));
      if (localStorage.getItem(BRAND_STORAGE_KEYS.legacyProgress) !== null) {
        localStorage.removeItem(BRAND_STORAGE_KEYS.legacyProgress);
      }
    } catch {
      // Ignore storage quota errors in restricted browsing modes.
    }
  }, [progress]);

  const recordRun = useCallback((res: WorkflowRunResponse) => {
    setProgress((prev) => {
      const done = new Set<WorkflowId>(prev.completedWorkflows);
      if (res.status === "completed" || res.status === "rejected" || res.status === "failed") {
        done.add(res.workflow_id);
      }
      const nextEntry: LocalRunRecord = {
        run_id: res.run_id,
        workflow_id: res.workflow_id,
        status: res.status,
        completed_at: res.completed_at,
        step_count: res.steps.length,
      };
      return {
        completedWorkflows: Array.from(done),
        recentRuns: [nextEntry, ...prev.recentRuns.filter((r) => r.run_id !== res.run_id)].slice(
          0,
          10,
        ),
      };
    });
  }, []);

  const clearProgress = useCallback(() => {
    setProgress({ completedWorkflows: [], recentRuns: [] });
  }, []);

  return { ...progress, recordRun, clearProgress };
}
