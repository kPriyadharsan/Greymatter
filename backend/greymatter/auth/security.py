"""Session cookie management, CSRF double-submit + Origin validation, and safe redirects."""

from __future__ import annotations

import secrets
from urllib.parse import urlsplit

from fastapi import Request, Response

from greymatter.core.config import Settings
from greymatter.rag.exceptions import RAGError

CSRF_HEADER_NAME = "X-CSRF-Token"


class SecurityError(RAGError):
    """Raised on authentication or CSRF/Origin verification failure."""

    def __init__(self, message: str, *, code: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def set_session_cookie(response: Response, settings: Settings, raw_token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        max_age=settings.session_max_age_seconds,
        path="/",
    )


def set_csrf_cookie(response: Response, settings: Settings, csrf_token: str) -> None:
    # Intentionally readable by same-origin JS so it can mirror the value in X-CSRF-Token.
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        max_age=settings.session_max_age_seconds,
        path="/",
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        path="/",
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
    )


def _allowed_origins(settings: Settings) -> set[str]:
    origins = {
        origin.strip().rstrip("/").lower()
        for origin in settings.cors_origins
        if origin.strip() and origin.strip() != "*"
    }
    if settings.auth_frontend_url.strip():
        parts = urlsplit(settings.auth_frontend_url.strip())
        if parts.scheme and parts.netloc:
            origins.add(f"{parts.scheme}://{parts.netloc}".lower())
    return origins


def verify_csrf(request: Request, settings: Settings) -> None:
    """Enforce exact Origin validation AND double-submit CSRF token matching."""
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    allowed = _allowed_origins(settings)

    if origin:
        if origin.strip().rstrip("/").lower() not in allowed:
            raise SecurityError(
                "Request origin is not allowed.",
                code="INVALID_ORIGIN",
                status_code=403,
            )
    elif referer:
        ref_parts = urlsplit(referer)
        ref_origin = (
            f"{ref_parts.scheme}://{ref_parts.netloc}".lower() if ref_parts.scheme else ""
        )
        if ref_origin not in allowed:
            raise SecurityError(
                "Request referer origin is not allowed.",
                code="INVALID_ORIGIN",
                status_code=403,
            )

    cookie_token = request.cookies.get(settings.csrf_cookie_name) or ""
    header_token = request.headers.get(CSRF_HEADER_NAME) or ""
    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(cookie_token, header_token)
    ):
        raise SecurityError(
            "Missing or invalid CSRF token.",
            code="CSRF_INVALID",
            status_code=403,
        )


def sanitize_return_to(return_to: str | None) -> str:
    """Allow only safe relative internal application paths (prevents open redirects)."""
    if not return_to:
        return "/"
    candidate = return_to.strip()
    if not candidate.startswith("/") or candidate.startswith("//"):
        return "/"
    parsed = urlsplit(candidate)
    if parsed.scheme or parsed.netloc:
        return "/"
    if "\\" in candidate or "\r" in candidate or "\n" in candidate:
        return "/"
    return candidate
