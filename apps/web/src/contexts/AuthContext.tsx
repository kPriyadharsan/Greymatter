import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { buildGoogleSignInUrl, fetchAuthMe, logoutSession } from "@/services/api";
import type { AuthUser } from "@/types/api";

interface AuthContextValue {
  user: AuthUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  oauthConfigured: boolean;
  signInModalOpen: boolean;
  openSignInModal: () => void;
  closeSignInModal: () => void;
  signInWithGoogle: (returnTo?: string) => void;
  signOut: () => Promise<void>;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [oauthConfigured, setOauthConfigured] = useState(false);
  const [signInModalOpen, setSignInModalOpen] = useState(false);

  const refreshSession = useCallback(async () => {
    try {
      const data = await fetchAuthMe();
      setUser(data.authenticated && data.user ? data.user : null);
      setOauthConfigured(data.oauth_configured);
    } catch {
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  const signInWithGoogle = useCallback((returnTo?: string) => {
    const target = returnTo ?? `${window.location.pathname}${window.location.search}`;
    window.location.assign(buildGoogleSignInUrl(target));
  }, []);

  const signOut = useCallback(async () => {
    await logoutSession();
    setUser(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isAuthenticated: user !== null,
      isLoading,
      oauthConfigured,
      signInModalOpen,
      openSignInModal: () => setSignInModalOpen(true),
      closeSignInModal: () => setSignInModalOpen(false),
      signInWithGoogle,
      signOut,
      refreshSession,
    }),
    [user, isLoading, oauthConfigured, signInModalOpen, signInWithGoogle, signOut, refreshSession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
