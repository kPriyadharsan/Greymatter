import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { useAuth } from "@/contexts/AuthContext";

function GoogleIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.52 12.27c0-.85-.08-1.68-.22-2.48H12v4.69h6.46a5.52 5.52 0 0 1-2.4 3.62v3h3.88c2.27-2.09 3.58-5.17 3.58-8.83Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.07 7.94-2.91l-3.88-3c-1.07.72-2.45 1.15-4.06 1.15-3.12 0-5.77-2.11-6.72-4.95H1.27v3.1A12 12 0 0 0 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.29A7.2 7.2 0 0 1 4.9 12c0-.8.14-1.57.38-2.29v-3.1H1.27A12 12 0 0 0 0 12c0 1.94.46 3.77 1.27 5.39l4.01-3.1Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.77c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.27 6.61l4.01 3.1C6.23 6.88 8.88 4.77 12 4.77Z"
      />
    </svg>
  );
}

export function SignInModal() {
  const { signInModalOpen, closeSignInModal, signInWithGoogle, oauthConfigured, authError } =
    useAuth();

  return (
    <Modal
      open={signInModalOpen}
      title="Sign in to use Grey Matter"
      description="Continue with your Google account to upload documents, search your knowledge base and use the AI Assistant."
      onClose={closeSignInModal}
    >
      <div className="space-y-3">
        {authError && (
          <p
            role="alert"
            className="rounded-lg border border-[var(--danger)]/25 bg-[var(--danger-soft)] px-3 py-2 text-[11px] text-[var(--danger)]"
          >
            {authError}
          </p>
        )}

        <Button
          variant="primary"
          className="h-10 w-full justify-center gap-2.5"
          disabled={!oauthConfigured}
          onClick={() => signInWithGoogle()}
        >
          <GoogleIcon />
          Continue with Google
        </Button>

        {!oauthConfigured && (
          <p className="rounded-lg border border-[var(--warning)]/25 bg-[var(--warning-soft)] px-3 py-2 text-[11px] text-[var(--warning)]">
            Google OAuth credentials are not yet configured on the backend environment.
          </p>
        )}

        <p className="text-center text-[11px] text-[var(--text-muted)]">
          Google identity verification only (openid, email, profile). No passwords stored.
        </p>
      </div>
    </Modal>
  );
}
