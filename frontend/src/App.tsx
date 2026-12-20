import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { useHealth } from "./hooks/useHealth";
import { useLocalProgress } from "./hooks/useLocalProgress";
import { useTheme } from "./hooks/useTheme";
import { DashboardPage } from "./pages/DashboardPage";
import { PlaygroundPage } from "./pages/PlaygroundPage";
import { SandboxPage } from "./pages/SandboxPage";
import { api, ApiError } from "./services/api";
import type { WorkflowCatalogItem } from "./types/api";

export function App() {
  const { theme, toggleTheme } = useTheme();
  const { health, error: healthError } = useHealth();
  const { completedWorkflows, recentRuns, recordRun, clearProgress } = useLocalProgress();
  const [workflows, setWorkflows] = useState<WorkflowCatalogItem[]>([]);
  const [catalogError, setCatalogError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api
      .listWorkflows(controller.signal)
      .then((items) => {
        setWorkflows(items);
        setCatalogError(null);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setCatalogError(err instanceof ApiError ? err.message : "Failed to load workflow catalog.");
      });
    return () => controller.abort();
  }, []);

  return (
    <BrowserRouter>
      <AppShell theme={theme} onToggleTheme={toggleTheme} health={health} healthError={healthError}>
        <Routes>
          <Route
            path="/"
            element={
              <DashboardPage
                workflows={workflows}
                catalogError={catalogError}
                completedWorkflows={completedWorkflows}
                recentRuns={recentRuns}
                onClearProgress={clearProgress}
              />
            }
          />
          <Route
            path="/playground/:workflowId"
            element={
              <PlaygroundPage
                workflows={workflows}
                catalogError={catalogError}
                onRunRecorded={recordRun}
              />
            }
          />
          <Route path="/sandbox" element={<SandboxPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell>
    </BrowserRouter>
  );
}

export default App;
