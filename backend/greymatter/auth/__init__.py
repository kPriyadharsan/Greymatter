"""Google-only OIDC authentication, opaque sessions, and CSRF protection."""

from greymatter.auth.google_oidc import (
    GoogleIdentity,
    GoogleOAuthClient,
    OAuthError,
    build_pkce_pair,
)
from greymatter.auth.security import (
    CSRF_HEADER_NAME,
    clear_auth_cookies,
    generate_csrf_token,
    sanitize_return_to,
    set_csrf_cookie,
    set_session_cookie,
    verify_csrf,
)

__all__ = [
    "CSRF_HEADER_NAME",
    "GoogleIdentity",
    "GoogleOAuthClient",
    "OAuthError",
    "build_pkce_pair",
    "clear_auth_cookies",
    "generate_csrf_token",
    "sanitize_return_to",
    "set_csrf_cookie",
    "set_session_cookie",
    "verify_csrf",
]
