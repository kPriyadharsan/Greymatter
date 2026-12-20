"""Google OpenID Connect Authorization Code + PKCE (S256) client backed by Authlib & joserfc."""

from __future__ import annotations

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from typing import Any

import httpx
from authlib.integrations.httpx_client import AsyncOAuth2Client
from joserfc import jwt
from joserfc.jwk import KeySet

from greymatter.core.config import Settings
from greymatter.rag.exceptions import RAGError

GOOGLE_DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"
GOOGLE_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})
GOOGLE_SCOPES = "openid email profile"
_JWKS_CACHE_TTL_SECONDS = 3600


class OAuthError(RAGError):
    """Raised when Google OAuth configuration, exchange, or ID token verification fails."""

    code = "OAUTH_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str = "OAUTH_ERROR",
        status_code: int = 400,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class GoogleIdentity:
    """Verified identity claims extracted strictly from Google's signed ID token."""

    sub: str
    email: str
    email_verified: bool
    display_name: str
    picture_url: str | None = None


def build_pkce_pair() -> tuple[str, str]:
    """Generate a cryptographically random PKCE verifier and S256 challenge."""
    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def verify_id_token_claims(
    id_token: str,
    *,
    key_set: KeySet,
    client_id: str,
    expected_nonce: str,
    now_ts: float | None = None,
) -> GoogleIdentity:
    """Verify signature, issuer, audience, expiry, nonce, and verified email on an ID token."""
    try:
        token = jwt.decode(id_token, key_set)
    except Exception as exc:
        raise OAuthError(
            "Invalid Google ID token signature or format.",
            code="INVALID_ID_TOKEN",
        ) from exc

    claims = dict(token.claims)
    now = now_ts if now_ts is not None else time.time()

    iss = claims.get("iss")
    if iss not in GOOGLE_ISSUERS:
        raise OAuthError("Google ID token issuer mismatch.", code="INVALID_ISSUER")

    aud = claims.get("aud")
    aud_valid = aud == client_id if isinstance(aud, str) else (
        isinstance(aud, list) and client_id in aud
    )
    if not aud_valid:
        raise OAuthError("Google ID token audience mismatch.", code="INVALID_AUDIENCE")

    exp = claims.get("exp")
    if not isinstance(exp, (int, float)) or exp <= now:
        raise OAuthError("Google ID token has expired.", code="EXPIRED_ID_TOKEN")

    nonce = claims.get("nonce")
    if not isinstance(nonce, str) or not secrets.compare_digest(nonce, expected_nonce):
        raise OAuthError("Google ID token nonce mismatch.", code="INVALID_NONCE")

    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise OAuthError("Google ID token is missing the subject (sub) claim.", code="INVALID_SUB")

    email = claims.get("email")
    email_verified = claims.get("email_verified") is True
    if not isinstance(email, str) or not email.strip() or not email_verified:
        raise OAuthError(
            "A verified Google email address is required to sign in.",
            code="EMAIL_NOT_VERIFIED",
            status_code=403,
        )

    display_name = str(claims.get("name") or email).strip()
    picture = claims.get("picture")
    picture_url = str(picture).strip() if isinstance(picture, str) and picture.strip() else None

    return GoogleIdentity(
        sub=sub.strip(),
        email=email.strip().lower(),
        email_verified=True,
        display_name=display_name,
        picture_url=picture_url,
    )


class GoogleOAuthClient:
    """Handles Google OIDC discovery, authorization redirects, code exchange, and verification."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._discovery_cache: tuple[float, dict[str, Any]] | None = None
        self._jwks_cache: tuple[float, KeySet] | None = None

    def _require_configured(self) -> tuple[str, str, str]:
        if not self._settings.oauth_configured:
            raise OAuthError(
                "Google OAuth is not configured on the backend. Set GOOGLE_OAUTH_CLIENT_ID, "
                "GOOGLE_OAUTH_CLIENT_SECRET, and GOOGLE_OAUTH_REDIRECT_URI in .env.",
                code="OAUTH_NOT_CONFIGURED",
                status_code=503,
            )
        assert self._settings.google_oauth_client_id is not None
        assert self._settings.google_oauth_client_secret is not None
        assert self._settings.google_oauth_redirect_uri is not None
        return (
            self._settings.google_oauth_client_id.strip(),
            self._settings.google_oauth_client_secret.strip(),
            self._settings.google_oauth_redirect_uri.strip(),
        )

    async def _get_discovery(self) -> dict[str, Any]:
        now = time.monotonic()
        if self._discovery_cache and now - self._discovery_cache[0] < _JWKS_CACHE_TTL_SECONDS:
            return self._discovery_cache[1]

        async with httpx.AsyncClient(timeout=15) as http:
            resp = await http.get(GOOGLE_DISCOVERY_URL)
            resp.raise_for_status()
            metadata = resp.json()
        self._discovery_cache = (now, metadata)
        return metadata

    async def _get_jwks(self, jwks_uri: str) -> KeySet:
        now = time.monotonic()
        if self._jwks_cache and now - self._jwks_cache[0] < _JWKS_CACHE_TTL_SECONDS:
            return self._jwks_cache[1]

        async with httpx.AsyncClient(timeout=15) as http:
            resp = await http.get(jwks_uri)
            resp.raise_for_status()
            key_set = KeySet.import_key_set(resp.json())
        self._jwks_cache = (now, key_set)
        return key_set

    async def build_authorization_url(
        self,
        *,
        state: str,
        nonce: str,
        code_challenge: str,
    ) -> str:
        """Build Google's Authorization Code + PKCE (S256) redirect URL."""
        client_id, _, redirect_uri = self._require_configured()
        discovery = await self._get_discovery()
        auth_endpoint = str(discovery["authorization_endpoint"])

        oauth_client = AsyncOAuth2Client(
            client_id=client_id,
            redirect_uri=redirect_uri,
            scope=GOOGLE_SCOPES,
        )
        url, _ = oauth_client.create_authorization_url(
            auth_endpoint,
            state=state,
            nonce=nonce,
            code_challenge=code_challenge,
            code_challenge_method="S256",
            prompt="select_account",
        )
        return str(url)

    async def exchange_and_verify(
        self,
        *,
        code: str,
        code_verifier: str,
        expected_nonce: str,
    ) -> GoogleIdentity:
        """Exchange authorization code for ID token and verify all OIDC claims."""
        client_id, client_secret, redirect_uri = self._require_configured()
        discovery = await self._get_discovery()
        token_endpoint = str(discovery["token_endpoint"])
        jwks_uri = str(discovery["jwks_uri"])

        try:
            async with AsyncOAuth2Client(
                client_id=client_id,
                client_secret=client_secret,
                redirect_uri=redirect_uri,
                timeout=15,
            ) as oauth_client:
                token_response = await oauth_client.fetch_token(
                    token_endpoint,
                    code=code,
                    code_verifier=code_verifier,
                )
        except Exception as exc:
            raise OAuthError(
                "Failed to exchange Google authorization code.",
                code="TOKEN_EXCHANGE_FAILED",
                status_code=401,
            ) from exc

        id_token = token_response.get("id_token")
        if not isinstance(id_token, str) or not id_token:
            raise OAuthError(
                "Google token response did not include an ID token.",
                code="MISSING_ID_TOKEN",
                status_code=401,
            )

        key_set = await self._get_jwks(jwks_uri)
        return verify_id_token_claims(
            id_token,
            key_set=key_set,
            client_id=client_id,
            expected_nonce=expected_nonce,
        )
