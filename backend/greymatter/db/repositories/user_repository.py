"""Repository for Google OIDC users, opaque server sessions, and single-use OAuth states."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from greymatter.db.models.oauth_state import OAuthStateRecord
from greymatter.db.models.user import UserRecord
from greymatter.db.models.user_session import UserSessionRecord


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def hash_secret_token(raw_token: str) -> str:
    """Return SHA-256 hex digest so raw tokens/states are never persisted."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class UserRepository:
    """Async repository managing users, opaque sessions, and OAuth states."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_user_by_id(self, user_id: uuid.UUID) -> UserRecord | None:
        return await self._session.get(UserRecord, user_id)

    async def find_or_create_google_user(
        self,
        *,
        google_sub: str,
        email: str,
        email_verified: bool,
        display_name: str,
        picture_url: str | None = None,
    ) -> UserRecord:
        """Lookup strictly by Google ``sub`` (never merge accounts by email)."""
        now = _utcnow()
        stmt = select(UserRecord).where(UserRecord.google_sub == google_sub)
        existing = (await self._session.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            existing.email = email
            existing.email_verified = email_verified
            existing.display_name = display_name or existing.display_name
            existing.picture_url = picture_url
            existing.last_login_at = now
            existing.updated_at = now
            await self._session.commit()
            await self._session.refresh(existing)
            return existing

        user = UserRecord(
            id=uuid.uuid4(),
            google_sub=google_sub,
            email=email,
            email_verified=email_verified,
            display_name=display_name or email,
            picture_url=picture_url,
            created_at=now,
            updated_at=now,
            last_login_at=now,
        )
        self._session.add(user)
        await self._session.commit()
        await self._session.refresh(user)
        return user

    async def create_session(
        self,
        *,
        user_id: uuid.UUID,
        ttl_days: int = 7,
        rotate_token_hash: str | None = None,
    ) -> tuple[str, UserSessionRecord]:
        """Issue a new cryptographically random session token (storing only SHA-256 hash).

        Optionally revokes ``rotate_token_hash`` atomically for session rotation on login.
        """
        now = _utcnow()
        if rotate_token_hash:
            old_stmt = select(UserSessionRecord).where(
                UserSessionRecord.token_hash == rotate_token_hash,
                UserSessionRecord.revoked_at.is_(None),
            )
            old_session = (await self._session.execute(old_stmt)).scalar_one_or_none()
            if old_session is not None:
                old_session.revoked_at = now

        raw_token = secrets.token_urlsafe(32)
        record = UserSessionRecord(
            id=uuid.uuid4(),
            user_id=user_id,
            token_hash=hash_secret_token(raw_token),
            created_at=now,
            expires_at=now + timedelta(days=ttl_days),
            last_used_at=now,
        )
        self._session.add(record)
        await self._session.commit()
        await self._session.refresh(record)
        return raw_token, record

    async def get_valid_session_user(
        self,
        raw_token: str,
    ) -> tuple[UserSessionRecord, UserRecord] | None:
        """Return ``(session, user)`` if token exists, is unrevoked, and is unexpired."""
        token_hash = hash_secret_token(raw_token)
        stmt = select(UserSessionRecord).where(UserSessionRecord.token_hash == token_hash)
        sess = (await self._session.execute(stmt)).scalar_one_or_none()
        if sess is None or sess.revoked_at is not None:
            return None

        now = _utcnow()
        if _as_utc(sess.expires_at) <= now:
            return None

        user = await self._session.get(UserRecord, sess.user_id)
        if user is None:
            return None

        sess.last_used_at = now
        await self._session.commit()
        return sess, user

    async def revoke_session(self, raw_token: str) -> bool:
        """Revoke an active session matching ``raw_token``."""
        token_hash = hash_secret_token(raw_token)
        stmt = select(UserSessionRecord).where(UserSessionRecord.token_hash == token_hash)
        sess = (await self._session.execute(stmt)).scalar_one_or_none()
        if sess is None or sess.revoked_at is not None:
            return False
        sess.revoked_at = _utcnow()
        await self._session.commit()
        return True

    async def create_oauth_state(
        self,
        *,
        nonce: str,
        pkce_verifier: str,
        return_to: str = "/",
        ttl_minutes: int = 10,
    ) -> str:
        """Persist a single-use OAuth state hash and return the raw state value."""
        raw_state = secrets.token_urlsafe(32)
        now = _utcnow()
        record = OAuthStateRecord(
            id=uuid.uuid4(),
            state_hash=hash_secret_token(raw_state),
            nonce=nonce,
            pkce_verifier=pkce_verifier,
            return_to=return_to,
            created_at=now,
            expires_at=now + timedelta(minutes=ttl_minutes),
        )
        self._session.add(record)
        await self._session.commit()
        return raw_state

    async def consume_oauth_state(self, raw_state: str) -> OAuthStateRecord | None:
        """Atomically validate and mark an OAuth state as consumed (prevents replay)."""
        if not raw_state:
            return None
        state_hash = hash_secret_token(raw_state)
        stmt = select(OAuthStateRecord).where(OAuthStateRecord.state_hash == state_hash)
        record = (await self._session.execute(stmt)).scalar_one_or_none()
        if record is None or record.consumed_at is not None:
            return None

        now = _utcnow()
        if _as_utc(record.expires_at) <= now:
            return None

        record.consumed_at = now
        await self._session.commit()
        await self._session.refresh(record)
        return record
