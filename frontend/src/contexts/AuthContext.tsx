import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { ApiError, buildGoogleSignInUrl, fetchAuthMe, logoutSession, setCsrfToken } from "@/services/api";
import type { AuthUser } from "@/types/api";

const AUTH_ERROR_MESSAGES: Record<string, string> = {
  oauth_cancelled: "Google sign-in was cancelled. Please try again when ready.",
};

interface AuthContextValue {
  user: AuthUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  isSigningOut: boolean;
  oauthConfigured: boolean;
  authError: string | null;
  signInModalOpen: boolean;
  openSignInModal: () => void;
  closeSignInModal: () => void;
  clearAuthError: () => void;
  signInWithGoogle: (returnTo?: string) => void;
  signOut: () => Promise<void>;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSigningOut, setIsSigningOut] = useState(false);
  const [oauthConfigured, setOauthConfigured] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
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

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const errorCode = params.get("auth_error");
    if (!errorCode) return;

    setAuthError(
      AUTH_ERROR_MESSAGES[errorCode] ?? "Sign-in could not be completed. Please try again.",
    );
    setSignInModalOpen(true);
    params.delete("auth_error");
    const nextSearch = params.toString();
    const nextUrl = `${window.location.pathname}${nextSearch ? `?${nextSearch}` : ""}${window.location.hash}`;
    window.history.replaceState({}, "", nextUrl);
  }, []);

  const clearAuthError = useCallback(() => setAuthError(null), []);

  const signInWithGoogle = useCallback((returnTo?: string) => {
    setAuthError(null);
    const target = returnTo ?? `${window.location.pathname}${window.location.search}`;
    window.location.assign(buildGoogleSignInUrl(target));
  }, []);

  const signOut = useCallback(async () => {
    if (isSigningOut) return;
    setIsSigningOut(true);
    try {
      await logoutSession();
      setUser(null);
      setAuthError(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 403 && err.code === "CSRF_INVALID") {
        // Resync CSRF token from backend and retry logout once if session is still active.
        const fresh = await fetchAuthMe();
        if (!fresh.authenticated) {
          setCsrfToken(null);
          setUser(null);
          setAuthError(null);
          return;
        }
        await logoutSession();
        setUser(null);
        setAuthError(null);
        return;
      }
      setAuthError(
        err instanceof ApiError ? err.message : "Unable to sign out right now. Please try again.",
      );
      throw err;
    } finally {
      setIsSigningOut(false);
    }
  }, [isSigningOut]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isAuthenticated: user !== null,
      isLoading,
      isSigningOut,
      oauthConfigured,
      authError,
      signInModalOpen,
      openSignInModal: () => setSignInModalOpen(true),
      closeSignInModal: () => {
        setAuthError(null);
        setSignInModalOpen(false);
      },
      clearAuthError,
      signInWithGoogle,
      signOut,
      refreshSession,
    }),
    [
      user,
      isLoading,
      isSigningOut,
      oauthConfigured,
      authError,
      signInModalOpen,
      clearAuthError,
      signInWithGoogle,
      signOut,
      refreshSession,
    ],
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
