import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { SignInModal } from "@/components/auth/SignInModal";
import { AppShell } from "@/components/layout/AppShell";
import { AuthProvider } from "@/contexts/AuthContext";
import { ChatProvider, useChat } from "@/contexts/ChatContext";
import { AssistantPage } from "@/features/assistant/AssistantPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { KnowledgeBasePage } from "@/features/knowledge-base/KnowledgeBasePage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { UploadPage } from "@/features/upload/UploadPage";
import { useHealth } from "@/hooks/useHealth";
import { useTheme } from "@/hooks/useTheme";

function AppRoutes() {
  const { theme, setTheme, toggleTheme } = useTheme();
  const { health, loading: healthLoading, error: healthError, refresh: refreshHealth } = useHealth();
  const { refreshLibrary } = useChat();

  const handleDocumentsMutated = () => {
    void refreshHealth();
    void refreshLibrary();
  };

  return (
    <AppShell
      theme={theme}
      onToggleTheme={toggleTheme}
      health={health}
      healthError={healthError}
    >
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/upload" element={<UploadPage onMutated={handleDocumentsMutated} />} />
        <Route
          path="/knowledge-base"
          element={<KnowledgeBasePage onMutated={handleDocumentsMutated} />}
        />
        <Route
          path="/library"
          element={<KnowledgeBasePage onMutated={handleDocumentsMutated} />}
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
  );
}

export function App() {
  return (
    <AuthProvider>
      <ChatProvider>
        <BrowserRouter>
          <AppRoutes />
          <SignInModal />
        </BrowserRouter>
      </ChatProvider>
    </AuthProvider>
  );
}

export default App;
