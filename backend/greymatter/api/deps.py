"""FastAPI dependency providers including verified session auth and CSRF checks."""

from __future__ import annotations

from fastapi import Depends, Request

from greymatter.auth import GoogleOAuthClient, verify_csrf
from greymatter.auth.security import SecurityError
from greymatter.core.config import Settings
from greymatter.db import DatabaseManager, classify_db_error
from greymatter.db.models import UserRecord
from greymatter.db.repositories import UserRepository
from greymatter.rag import RAGError, RAGService
from greymatter.rag.quota import QuotaCoordinator


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_rag_service(request: Request) -> RAGService:
    return request.app.state.rag_service


def get_db_manager(request: Request) -> DatabaseManager:
    return request.app.state.db_manager


def get_oauth_client(request: Request) -> GoogleOAuthClient:
    return request.app.state.oauth_client


def get_quota_coordinator(request: Request) -> QuotaCoordinator:
    return request.app.state.quota_coordinator


async def get_optional_user(
    request: Request,
    settings: Settings = Depends(get_settings_dep),
    db: DatabaseManager = Depends(get_db_manager),
) -> UserRecord | None:
    """Return verified user from opaque session cookie, or ``None`` for anonymous callers."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        return None
    try:
        async with db.session() as session:
            result = await UserRepository(session).get_valid_session_user(raw_token)
            return result[1] if result is not None else None
    except RAGError:
        return None
    except Exception:
        return None


async def require_current_user(
    request: Request,
    settings: Settings = Depends(get_settings_dep),
    db: DatabaseManager = Depends(get_db_manager),
) -> UserRecord:
    """Strictly require a valid, unrevoked, unexpired server-managed session."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise SecurityError(
            "Sign in with Google to perform this action.",
            code="UNAUTHENTICATED",
            status_code=401,
        )
    try:
        async with db.session() as session:
            result = await UserRepository(session).get_valid_session_user(raw_token)
    except RAGError:
        raise
    except Exception as exc:
        raise classify_db_error(exc) from exc

    if result is None:
        raise SecurityError(
            "Your session has expired or is invalid. Please sign in with Google again.",
            code="UNAUTHENTICATED",
            status_code=401,
        )
    return result[1]


def require_csrf(
    request: Request,
    settings: Settings = Depends(get_settings_dep),
) -> None:
    """Enforce Origin validation + double-submit CSRF token on state-changing routes."""
    verify_csrf(request, settings)
