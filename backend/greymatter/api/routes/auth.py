"""Google-only OpenID Connect authentication endpoints."""

from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse

from greymatter.api.deps import (
    get_db_manager,
    get_oauth_client,
    get_optional_user,
    get_settings_dep,
    require_csrf,
)
from greymatter.api.schemas import AuthMeResponse, AuthUserResponse, LogoutResponse
from greymatter.auth import (
    GoogleOAuthClient,
    OAuthError,
    build_pkce_pair,
    clear_auth_cookies,
    generate_csrf_token,
    sanitize_return_to,
    set_csrf_cookie,
    set_session_cookie,
)
from greymatter.core.config import Settings
from greymatter.db import DatabaseManager, classify_db_error
from greymatter.db.models import UserRecord
from greymatter.db.repositories import UserRepository, hash_secret_token
from greymatter.rag import RAGError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _frontend_redirect(settings: Settings, path: str, *, error_code: str | None = None) -> str:
    base = settings.auth_frontend_url.rstrip("/")
    safe_path = sanitize_return_to(path)
    if error_code:
        sep = "&" if "?" in safe_path else "?"
        return f"{base}{safe_path}{sep}{urlencode({'auth_error': error_code})}"
    return f"{base}{safe_path}"


@router.get("/google/start")
async def google_start(
    return_to: str = Query(default="/"),
    settings: Settings = Depends(get_settings_dep),
    db: DatabaseManager = Depends(get_db_manager),
    oauth: GoogleOAuthClient = Depends(get_oauth_client),
) -> RedirectResponse:
    """Begin Google OIDC Authorization Code + PKCE (S256) flow."""
    if not settings.oauth_configured:
        raise OAuthError(
            "Google OAuth is not configured on the backend. Set GOOGLE_OAUTH_CLIENT_ID, "
            "GOOGLE_OAUTH_CLIENT_SECRET, and GOOGLE_OAUTH_REDIRECT_URI.",
            code="OAUTH_NOT_CONFIGURED",
            status_code=503,
        )

    safe_return = sanitize_return_to(return_to)
    verifier, challenge = build_pkce_pair()
    nonce = generate_csrf_token()

    try:
        async with db.session() as session:
            raw_state = await UserRepository(session).create_oauth_state(
                nonce=nonce,
                pkce_verifier=verifier,
                return_to=safe_return,
            )
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    auth_url = await oauth.build_authorization_url(
        state=raw_state,
        nonce=nonce,
        code_challenge=challenge,
    )
    return RedirectResponse(url=auth_url, status_code=302)


@router.get("/google/callback")
async def google_callback(
    request: Request,
    state: str | None = Query(default=None),
    code: str | None = Query(default=None),
    error: str | None = Query(default=None),
    settings: Settings = Depends(get_settings_dep),
    db: DatabaseManager = Depends(get_db_manager),
    oauth: GoogleOAuthClient = Depends(get_oauth_client),
) -> RedirectResponse:
    """Validate single-use state, verify Google ID token, rotate session, and redirect."""
    if error:
        return RedirectResponse(
            url=_frontend_redirect(settings, "/", error_code="oauth_cancelled"),
            status_code=302,
        )

    if not state or not code:
        raise OAuthError(
            "Missing OAuth state or authorization code.",
            code="INVALID_CALLBACK",
            status_code=400,
        )

    try:
        async with db.session() as session:
            oauth_state = await UserRepository(session).consume_oauth_state(state)
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    if oauth_state is None:
        raise OAuthError(
            "Invalid, expired, or already-used OAuth state.",
            code="INVALID_STATE",
            status_code=400,
        )

    identity = await oauth.exchange_and_verify(
        code=code,
        code_verifier=oauth_state.pkce_verifier,
        expected_nonce=oauth_state.nonce,
    )

    existing_raw_token = request.cookies.get(settings.session_cookie_name)
    rotate_hash = hash_secret_token(existing_raw_token) if existing_raw_token else None

    try:
        async with db.session() as session:
            repo = UserRepository(session)
            user = await repo.find_or_create_google_user(
                google_sub=identity.sub,
                email=identity.email,
                email_verified=identity.email_verified,
                display_name=identity.display_name,
                picture_url=identity.picture_url,
            )
            raw_session_token, _ = await repo.create_session(
                user_id=user.id,
                ttl_days=settings.session_ttl_days,
                rotate_token_hash=rotate_hash,
            )
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    csrf_token = generate_csrf_token()
    redirect = RedirectResponse(
        url=_frontend_redirect(settings, oauth_state.return_to),
        status_code=302,
    )
    set_session_cookie(redirect, settings, raw_session_token)
    set_csrf_cookie(redirect, settings, csrf_token)
    return redirect


@router.get("/me", response_model=AuthMeResponse)
async def auth_me(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings_dep),
    user: UserRecord | None = Depends(get_optional_user),
) -> AuthMeResponse:
    """Return current session identity (never exposes private data to anonymous callers)."""
    if user is None:
        if request.cookies.get(settings.session_cookie_name) or request.cookies.get(
            settings.csrf_cookie_name
        ):
            clear_auth_cookies(response, settings)
        return AuthMeResponse(
            authenticated=False,
            oauth_configured=settings.oauth_configured,
            user=None,
            csrf_token=None,
        )

    csrf_token = request.cookies.get(settings.csrf_cookie_name) or generate_csrf_token()
    set_csrf_cookie(response, settings, csrf_token)
    return AuthMeResponse(
        authenticated=True,
        oauth_configured=settings.oauth_configured,
        user=AuthUserResponse(
            id=user.id,
            email=user.email,
            email_verified=user.email_verified,
            display_name=user.display_name,
            picture_url=user.picture_url,
        ),
        csrf_token=csrf_token,
    )


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings_dep),
    db: DatabaseManager = Depends(get_db_manager),
    _csrf: None = Depends(require_csrf),
) -> LogoutResponse:
    """Revoke the current Grey Matter server session and clear auth cookies."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    if raw_token:
        try:
            async with db.session() as session:
                await UserRepository(session).revoke_session(raw_token)
        except Exception:
            pass
    clear_auth_cookies(response, settings)
    return LogoutResponse(logged_out=True)
