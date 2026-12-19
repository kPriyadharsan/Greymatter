import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { SignInModal } from "@/components/auth/SignInModal";
import { AppShell } from "@/components/layout/AppShell";
import { AuthProvider } from "@/contexts/AuthContext";
import { AssistantPage } from "@/features/assistant/AssistantPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { KnowledgeBasePage } from "@/features/knowledge-base/KnowledgeBasePage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { UploadPage } from "@/features/upload/UploadPage";
import { useHealth } from "@/hooks/useHealth";
import { useTheme } from "@/hooks/useTheme";

export function App() {
  const { theme, setTheme, toggleTheme } = useTheme();
  const { health, loading: healthLoading, error: healthError, refresh: refreshHealth } = useHealth();

  return (
    <AuthProvider>
      <BrowserRouter>
        <AppShell
          theme={theme}
          onToggleTheme={toggleTheme}
          health={health}
          healthError={healthError}
        >
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route
              path="/upload"
              element={<UploadPage onMutated={() => void refreshHealth()} />}
            />
            <Route
              path="/knowledge-base"
              element={<KnowledgeBasePage onMutated={() => void refreshHealth()} />}
            />
            <Route
              path="/library"
              element={<KnowledgeBasePage onMutated={() => void refreshHealth()} />}
            />
            <Route path="/assistant" element={<AssistantPage />} />
            <Route path="/ask" element={<AssistantPage />} />
            <Route
              path="/settings"
              element={
                <SettingsPage
                  theme={theme}
                  onSetTheme={setTheme}
                  health={health}
                  healthLoading={healthLoading}
                  healthError={healthError}
                  onRefreshHealth={() => void refreshHealth()}
                />
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AppShell>
        <SignInModal />
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
