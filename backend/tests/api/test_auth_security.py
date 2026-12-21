"""Comprehensive OAuth, session, CSRF, and cross-user multi-tenant security tests."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey
from sqlalchemy import update

from conftest import make_test_user_client
from greymatter.api.app import create_app
from greymatter.auth.google_oidc import (
    GOOGLE_ISSUERS,
    GoogleIdentity,
    GoogleOAuthClient,
    OAuthError,
    build_pkce_pair,
    verify_id_token_claims,
)
from greymatter.auth.security import sanitize_return_to
from greymatter.core.config import Settings
from greymatter.db import DatabaseManager
from greymatter.db.models import OAuthStateRecord, UserSessionRecord
from greymatter.db.repositories import DocumentRepository, UserRepository, hash_secret_token
from greymatter.rag import RAGService, VectorStoreError
from greymatter.rag.models import DocumentSummary


def _make_signed_id_token(
    key: RSAKey,
    *,
    iss: str = "https://accounts.google.com",
    aud: str = "test-client-id.apps.googleusercontent.com",
    exp_offset: int = 300,
    nonce: str = "expected-nonce",
    sub: str = "google-sub-123",
    email: str = "user@example.com",
    email_verified: bool = True,
) -> str:
    header = {"alg": "RS256", "kid": "test-kid"}
    claims = {
        "iss": iss,
        "aud": aud,
        "exp": int(time.time()) + exp_offset,
        "iat": int(time.time()),
        "nonce": nonce,
        "sub": sub,
        "email": email,
        "email_verified": email_verified,
        "name": "Test User",
    }
    return jwt.encode(header, claims, key)


def test_google_id_token_verification_matrix() -> None:
    rsa_key = RSAKey.generate_key(2048, {"kid": "test-kid", "use": "sig"})
    other_key = RSAKey.generate_key(2048, {"kid": "test-kid", "use": "sig"})
    key_set = KeySet([rsa_key])
    client_id = "test-client-id.apps.googleusercontent.com"

    assert "https://accounts.google.com" in GOOGLE_ISSUERS

    # Valid token
    valid = _make_signed_id_token(rsa_key, aud=client_id)
    identity = verify_id_token_claims(
        valid, key_set=key_set, client_id=client_id, expected_nonce="expected-nonce"
    )
    assert identity.sub == "google-sub-123"
    assert identity.email == "user@example.com"

    # Bad signature
    with pytest.raises(OAuthError, match="signature"):
        verify_id_token_claims(
            _make_signed_id_token(other_key, aud=client_id),
            key_set=key_set,
            client_id=client_id,
            expected_nonce="expected-nonce",
        )

    # Wrong issuer
    with pytest.raises(OAuthError, match="issuer"):
        verify_id_token_claims(
            _make_signed_id_token(rsa_key, iss="https://evil.example.com", aud=client_id),
            key_set=key_set,
            client_id=client_id,
            expected_nonce="expected-nonce",
        )

    # Wrong audience
    with pytest.raises(OAuthError, match="audience"):
        verify_id_token_claims(
            _make_signed_id_token(rsa_key, aud="other-app.apps.googleusercontent.com"),
            key_set=key_set,
            client_id=client_id,
            expected_nonce="expected-nonce",
        )

    # Expired token
    with pytest.raises(OAuthError, match="expired"):
        verify_id_token_claims(
            _make_signed_id_token(rsa_key, aud=client_id, exp_offset=-10),
            key_set=key_set,
            client_id=client_id,
            expected_nonce="expected-nonce",
        )

    # Nonce mismatch
    with pytest.raises(OAuthError, match="nonce"):
        verify_id_token_claims(
            _make_signed_id_token(rsa_key, aud=client_id, nonce="wrong-nonce"),
            key_set=key_set,
            client_id=client_id,
            expected_nonce="expected-nonce",
        )

    # Unverified email
    with pytest.raises(OAuthError, match="verified Google email"):
        verify_id_token_claims(
            _make_signed_id_token(rsa_key, aud=client_id, email_verified=False),
            key_set=key_set,
            client_id=client_id,
            expected_nonce="expected-nonce",
        )


def test_pkce_and_open_redirect_protection() -> None:
    verifier, challenge = build_pkce_pair()
    assert len(verifier) >= 43
    assert challenge != verifier
    assert sanitize_return_to("/knowledge-base?tab=all") == "/knowledge-base?tab=all"
    assert sanitize_return_to("https://evil.example.com") == "/"
    assert sanitize_return_to("//evil.example.com") == "/"
    assert sanitize_return_to("/\\evil") == "/"


def test_clear_auth_cookies_preserves_secure_and_samesite_flags() -> None:
    from fastapi import Response

    from greymatter.auth.security import clear_auth_cookies

    prod_settings = Settings(
        _env_file=None,
        session_cookie_secure=True,
        session_cookie_samesite="none",
    )
    resp = Response()
    clear_auth_cookies(resp, prod_settings)
    headers = [v.lower() for v in resp.headers.getlist("set-cookie")]
    session_hdr = next(h for h in headers if h.startswith("greymatter_session="))
    csrf_hdr = next(h for h in headers if h.startswith("greymatter_csrf="))
    assert "httponly" in session_hdr
    assert "secure" in session_hdr
    assert "samesite=none" in session_hdr
    assert "secure" in csrf_hdr
    assert "samesite=none" in csrf_hdr
    assert "httponly" not in csrf_hdr


async def test_oauth_callback_state_replay_expiry_and_cancel(
    test_settings: Settings,
    rag_service: RAGService,
    test_db: DatabaseManager,
) -> None:
    mock_oauth = GoogleOAuthClient(test_settings)
    mock_oauth.build_authorization_url = AsyncMock(  # type: ignore[method-assign]
        return_value="https://accounts.google.com/o/oauth2/v2/auth?mock=1"
    )
    mock_oauth.exchange_and_verify = AsyncMock(  # type: ignore[method-assign]
        return_value=GoogleIdentity(
            sub="sub-oauth-alice",
            email="alice@example.com",
            email_verified=True,
            display_name="Alice",
            picture_url="https://lh3.googleusercontent.com/a/alice",
        )
    )

    app = create_app(
        settings=test_settings,
        rag_service=rag_service,
        db_manager=test_db,
        oauth_client=mock_oauth,
    )

    with TestClient(app) as client:
        # Cancellation redirects cleanly with auth_error
        cancelled = client.get(
            "/api/v1/auth/google/callback?error=access_denied",
            follow_redirects=False,
        )
        assert cancelled.status_code == 302
        assert "auth_error=oauth_cancelled" in cancelled.headers["location"]

        # Invalid state rejected
        bad_state = client.get("/api/v1/auth/google/callback?state=bogus&code=abc")
        assert bad_state.status_code == 400
        assert bad_state.json()["error"]["code"] == "INVALID_STATE"

        # Valid state -> create via DB, test callback + replay block
        async with test_db.session() as session:
            valid_state = await UserRepository(session).create_oauth_state(
                nonce="n1",
                pkce_verifier="v1",
                return_to="/assistant",
            )
        cb = client.get(
            f"/api/v1/auth/google/callback?state={valid_state}&code=valid-code",
            follow_redirects=False,
        )
        assert cb.status_code == 302
        assert cb.headers["location"] == "http://localhost:5173/assistant"
        assert test_settings.session_cookie_name in cb.cookies
        assert "httponly" in cb.headers["set-cookie"].lower()

        # Replaying the exact same state fails
        replay = client.get(f"/api/v1/auth/google/callback?state={valid_state}&code=valid-code")
        assert replay.status_code == 400
        assert replay.json()["error"]["code"] == "INVALID_STATE"

        # Expired state fails
        async with test_db.session() as session:
            expired_state = await UserRepository(session).create_oauth_state(
                nonce="n2",
                pkce_verifier="v2",
                return_to="/",
            )
            await session.execute(
                update(OAuthStateRecord)
                .where(OAuthStateRecord.state_hash == hash_secret_token(expired_state))
                .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
            )
            await session.commit()
        exp_resp = client.get(f"/api/v1/auth/google/callback?state={expired_state}&code=x")
        assert exp_resp.status_code == 400


async def test_unauthenticated_and_csrf_protection(
    anon_client: TestClient,
    api_client: TestClient,
    test_db: DatabaseManager,
    test_settings: Settings,
) -> None:
    # Anonymous user gets 401 on every protected route
    assert anon_client.get("/api/v1/documents").status_code == 401
    assert anon_client.post("/api/v1/documents").status_code == 401
    assert anon_client.get("/api/v1/conversations").status_code == 401
    assert anon_client.post("/api/v1/conversations", json={}).status_code == 401
    assert anon_client.post("/api/v1/query", json={"question": "hi"}).status_code == 401
    assert anon_client.post("/api/v1/query/stream", json={"question": "hi"}).status_code == 401

    # /auth/me returns anonymous without private info
    me_anon = anon_client.get("/api/v1/auth/me")
    assert me_anon.status_code == 200
    assert me_anon.json()["authenticated"] is False

    # /health redacts internal fields for anonymous callers
    h_anon = anon_client.get("/health").json()
    assert h_anon["vector_db"]["collection"] == "restricted"
    assert h_anon["models"]["chat"] == "restricted"

    # Bad CSRF token -> 403
    bad_csrf = api_client.post(
        "/api/v1/conversations",
        json={},
        headers={"X-CSRF-Token": "wrong-token"},
    )
    assert bad_csrf.status_code == 403
    assert bad_csrf.json()["error"]["code"] == "CSRF_INVALID"

    # Bad Origin -> 403
    bad_origin = api_client.post(
        "/api/v1/conversations",
        json={},
        headers={"Origin": "https://attacker.example.com"},
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["error"]["code"] == "INVALID_ORIGIN"

    # Expired session rejected
    raw_token = api_client.cookies.get(test_settings.session_cookie_name)
    assert raw_token is not None
    async with test_db.session() as session:
        await session.execute(
            update(UserSessionRecord)
            .where(UserSessionRecord.token_hash == hash_secret_token(raw_token))
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=5))
        )
        await session.commit()
    assert api_client.get("/api/v1/documents").status_code == 401


async def test_multi_tenant_isolation_user_a_vs_user_b(
    test_settings: Settings,
    rag_service: RAGService,
    test_db: DatabaseManager,
) -> None:
    app = create_app(
        settings=test_settings,
        rag_service=rag_service,
        db_manager=test_db,
    )
    client_a, user_a, _ = await make_test_user_client(
        settings=test_settings,
        db=test_db,
        app=app,
        google_sub="google-sub-user-a",
        email="alice@example.com",
        display_name="Alice",
    )
    client_b, user_b, _ = await make_test_user_client(
        settings=test_settings,
        db=test_db,
        app=app,
        google_sub="google-sub-user-b",
        email="bob@example.com",
        display_name="Bob",
    )

    shared_bytes = b"Identical confidential content uploaded independently by A and B."

    with client_a, client_b:
        # 1. Both upload identical file -> distinct user-scoped doc_ids!
        up_a = client_a.post(
            "/api/v1/documents",
            files={"file": ("shared.txt", shared_bytes, "text/plain")},
        )
        up_b = client_b.post(
            "/api/v1/documents",
            files={"file": ("shared.txt", shared_bytes, "text/plain")},
        )
        assert up_a.status_code == 201
        assert up_b.status_code == 201
        doc_a = up_a.json()["doc_id"]
        doc_b = up_b.json()["doc_id"]
        assert doc_a != doc_b

        # 2. Seed a legacy unowned document -> invisible to both A and B
        async with test_db.session() as session:
            await DocumentRepository(session).upsert_from_backfill(
                DocumentSummary(
                    doc_id="legacy-unowned-doc",
                    filename="legacy.txt",
                    file_type="txt",
                    content_hash="sha256:legacy",
                    source="legacy.txt",
                    chunk_count=1,
                    tags=[],
                    ingested_at=datetime.now(UTC),
                )
            )

        list_a = client_a.get("/api/v1/documents").json()
        list_b = client_b.get("/api/v1/documents").json()
        assert [d["doc_id"] for d in list_a["items"]] == [doc_a]
        assert [d["doc_id"] for d in list_b["items"]] == [doc_b]

        # 3. Cross-user GET and DELETE blocked (404, no existence leak)
        assert client_a.get(f"/api/v1/documents/{doc_b}").status_code == 404
        assert client_a.get("/api/v1/documents/legacy-unowned-doc").status_code == 404
        assert client_a.delete(f"/api/v1/documents/{doc_b}").status_code == 404

        # 4. Vector retrieval strictly returns only caller's own chunks
        q_a = client_a.post("/api/v1/query", json={"question": "confidential content"}).json()
        q_b = client_b.post("/api/v1/query", json={"question": "confidential content"}).json()
        assert all(s["doc_id"] == doc_a for s in q_a["sources"])
        assert all(s["doc_id"] == doc_b for s in q_b["sources"])

        # 5. Conversations strictly isolated
        conv_b = client_b.post("/api/v1/conversations", json={"title": "Bob Secret"}).json()["id"]
        assert client_a.get(f"/api/v1/conversations/{conv_b}").status_code == 404
        assert (
            client_a.post(
                "/api/v1/query",
                json={"question": "Inject into Bob?", "conversation_id": conv_b},
            ).status_code
            == 404
        )
        assert client_a.delete(f"/api/v1/conversations/{conv_b}").status_code == 404

        # 6. Missing user_id refuses unfiltered vector search
        with pytest.raises(VectorStoreError, match="without a verified owner user_id"):
            rag_service._store.similarity_search_with_score("test", user_id="", k=2)

        # 7. Logout revokes session and clears cookies with matching security attributes
        logout_resp = client_a.post("/api/v1/auth/logout")
        assert logout_resp.status_code == 200
        set_cookies = [v.lower() for v in logout_resp.headers.get_list("set-cookie")]
        session_clear = next(
            c for c in set_cookies if c.startswith(f"{test_settings.session_cookie_name.lower()}=")
        )
        csrf_clear = next(
            c for c in set_cookies if c.startswith(f"{test_settings.csrf_cookie_name.lower()}=")
        )
        assert "httponly" in session_clear
        assert f"samesite={test_settings.session_cookie_samesite.lower()}" in session_clear
        assert f"samesite={test_settings.session_cookie_samesite.lower()}" in csrf_clear
        assert client_a.get("/api/v1/documents").status_code == 401
        assert user_a.id != user_b.id
