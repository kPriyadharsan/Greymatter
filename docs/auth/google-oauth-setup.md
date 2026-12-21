# Google OAuth Setup Guide (Identity Only)

Grey Matter uses **Google OpenID Connect only** (`openid`, `email`, `profile`) with Authorization Code Flow + PKCE (`S256`). No passwords, OTPs, magic links, or other OAuth providers are supported.

## 1. Create an OAuth Client in Google Cloud Console

1. Open **Google Cloud Console** and select/create a project (no billing required for OAuth identity).
2. Go to **Google Auth Platform** (or **APIs & Services → OAuth consent screen**).
3. Choose **External** audience so general Google accounts can sign in.
4. Fill in application name (`Grey Matter`) and developer contact email.
5. Keep scopes strictly to:
   - `openid`
   - `email`
   - `profile`
6. While publishing status is **Testing**, add your Google account under **Test users**.
7. Go to **Clients → Create Client → Web application**.
8. Configure **Authorized JavaScript origins** (local dev):
   - `http://localhost:5173`
9. Configure **Authorized redirect URIs** (local dev via Vite proxy):
   - `http://localhost:5173/api/v1/auth/google/callback`
   *(If calling FastAPI directly without the Vite proxy, also register `http://127.0.0.1:8000/api/v1/auth/google/callback` and set `GOOGLE_OAUTH_REDIRECT_URI` to match exactly.)*
10. Copy the **Client ID** and **Client Secret** into the repository root `.env`:

```env
GOOGLE_OAUTH_CLIENT_ID=<your-client-id>.apps.googleusercontent.com
GOOGLE_OAUTH_CLIENT_SECRET=<your-client-secret>
GOOGLE_OAUTH_REDIRECT_URI=http://localhost:5173/api/v1/auth/google/callback
AUTH_FRONTEND_URL=http://localhost:5173
SESSION_COOKIE_SECURE=false
SESSION_COOKIE_SAMESITE=lax
```

> `GOOGLE_API_KEY` (used for Gemini) is completely separate from Google OAuth credentials.

## 2. Production Same-Site Cookie Topology

- Host frontend and API under the same registrable domain so `SameSite=Lax` + `HttpOnly` + `Secure` cookies work reliably:
  - Frontend: `https://app.yourdomain.com` (`AUTH_FRONTEND_URL`)
  - API: `https://api.yourdomain.com` (`GOOGLE_OAUTH_REDIRECT_URI=https://api.yourdomain.com/api/v1/auth/google/callback`)
  - `CORS_ORIGINS=["https://app.yourdomain.com"]`
  - `SESSION_COOKIE_SECURE=true`
- Do **not** rely on unrelated `*.vercel.app` hostnames for cross-site `SameSite=Lax` session cookies.
