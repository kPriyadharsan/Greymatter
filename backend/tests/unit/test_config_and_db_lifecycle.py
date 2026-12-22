"""Unit tests for root .env loading, precedence, URL normalization, and DB error handling."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.exc import OperationalError

from greymatter.core.config import Settings, normalize_postgres_url
from greymatter.db import DatabaseManager, classify_db_error


def test_env_loading_from_repo_root_and_backend_cwd(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deterministic absolute env_file paths resolve root .env from any working directory."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL_DIRECT", raising=False)
    monkeypatch.delenv("MILVUS_COLLECTION_NAME", raising=False)

    repo_root = Path(__file__).resolve().parents[3]
    backend_root = repo_root / "backend"
    env_files = Settings.model_config.get("env_file")
    assert isinstance(env_files, tuple)
    assert str(repo_root / ".env") in env_files
    assert str(backend_root / ".env") in env_files

    for cwd in (repo_root, backend_root):
        monkeypatch.chdir(cwd)
        s = Settings()
        # Only assert safe booleans and non-secret defaults — never log URLs/credentials.
        if (repo_root / ".env").exists():
            assert s.database_configured is True
            assert bool(s.database_url_direct) is True
        assert s.milvus_collection_name


def test_explicit_os_env_takes_precedence_over_dotenv(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=postgresql://dotenv_u:dotenv_p@dotenv.example/db\n"
        "DEFAULT_TOP_K=7\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DATABASE_URL", "postgresql://os_u:os_p@os.example/db")
    monkeypatch.setenv("DEFAULT_TOP_K", "9")

    s = Settings(_env_file=env_file)
    assert s.database_url == "postgresql://os_u:os_p@os.example/db"
    assert s.default_top_k == 9


def test_missing_optional_env_file_uses_defaults(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL_DIRECT", raising=False)

    s = Settings(_env_file=tmp_path / "does-not-exist.env")
    assert s.database_configured is False
    assert s.database_url_direct is None
    assert s.default_top_k == 5


def test_normalize_postgres_url_preserves_query_params_and_ssl() -> None:
    raw = "postgresql://u:p@ep-example-pooler.us-east-2.aws.neon.tech/db?channel_binding=require"
    normalized = normalize_postgres_url(raw)
    assert normalized.startswith("postgresql+psycopg://")
    assert "channel_binding=require" in normalized
    assert "sslmode=require" in normalized


def test_classify_db_error_handles_proactor_event_loop_and_redacts_secrets() -> None:
    loop_err = classify_db_error(
        Exception(
            "Psycopg cannot use the 'ProactorEventLoop' to run in async mode "
            "(postgresql://secret_u:secret_p@host/db)"
        )
    )
    assert loop_err.code == "DATABASE_EVENT_LOOP_UNSUPPORTED"
    assert "SelectorEventLoop" in loop_err.message
    assert "secret_u" not in loop_err.message
    assert "secret_p" not in loop_err.message

    op_err = classify_db_error(
        OperationalError("SELECT 1", {}, Exception("connection refused secret_host"))
    )
    assert op_err.code == "DATABASE_UNAVAILABLE"
    assert "secret_host" not in op_err.message


async def test_check_health_logs_only_sanitized_metadata(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class FailingSessionCtx:
        async def __aenter__(self) -> object:
            raise RuntimeError("boom secret_password_sentinel@secret_host")

        async def __aexit__(self, *_args: object) -> None:
            return None

    class FailingDB(DatabaseManager):
        def session(self) -> FailingSessionCtx:  # type: ignore[override]
            return FailingSessionCtx()

    settings = Settings(_env_file=None, database_url="postgresql://u:p@example.com/db")
    db = FailingDB(settings)
    with caplog.at_level("WARNING", logger="greymatter.db"):
        result = await db.check_health()

    assert result["ready"] is False
    assert result["migrations_ready"] is False
    assert "secret_password_sentinel" not in str(result)
    assert "secret_password_sentinel" not in caplog.text
    assert "RuntimeError" in caplog.text
    assert "DATABASE_UNAVAILABLE" in caplog.text


def test_cookie_security_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Enforce Secure cookies for SameSite=None and non-local HTTPS origins."""
    # Isolate from root .env values that pymilvus loads into os.environ on import.
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_REDIRECT_URI", raising=False)

    # Local HTTP development remains allowed.
    local = Settings(
        _env_file=None,
        auth_frontend_url="http://localhost:5173",
        session_cookie_secure=False,
        session_cookie_samesite="lax",
    )
    assert local.session_cookie_secure is False

    # SameSite=None without Secure must fail.
    with pytest.raises(ValueError, match="SESSION_COOKIE_SECURE must be true"):
        Settings(
            _env_file=None,
            session_cookie_samesite="none",
            session_cookie_secure=False,
        )

    # Non-local HTTPS frontend without Secure must fail.
    with pytest.raises(ValueError, match="SESSION_COOKIE_SECURE must be true"):
        Settings(
            _env_file=None,
            auth_frontend_url="https://grey-matter-web.vercel.app",
            session_cookie_secure=False,
        )

    # Valid production configuration succeeds.
    prod = Settings(
        _env_file=None,
        auth_frontend_url="https://grey-matter-web.vercel.app",
        session_cookie_secure=True,
        session_cookie_samesite="lax",
    )
    assert prod.session_cookie_secure is True


def test_gemini_and_milvus_errors_redact_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Synthetic secrets in provider SDK exceptions must never leak into errors or logs."""
    from unittest.mock import MagicMock

    from greymatter.rag.exceptions import GenerationError, VectorStoreError
    from greymatter.rag.milvus_store import MilvusStore
    from greymatter.rag.service import RAGService
    from tests_helpers import TEST_EMBEDDING_DIM, DeterministicEmbeddings

    sentinel = "SUPER_SECRET_TOKEN_XYZ_987"
    settings = Settings(
        _env_file=None,
        zilliz_cloud_uri="https://unit-test.serverless.zillizcloud.com",
        zilliz_cloud_token=sentinel,
        milvus_collection_name="test_docs",
        google_api_key=sentinel,
        gemini_chat_model="fake-model",
        gemini_embedding_dim=TEST_EMBEDDING_DIM,
    )

    failing_client = MagicMock()
    failing_client.has_collection.side_effect = RuntimeError(f"gRPC failed: {sentinel}")
    failing_client.search.side_effect = RuntimeError(f"Search token={sentinel}")
    failing_client.upsert.side_effect = RuntimeError(f"Upsert token={sentinel}")
    store = MilvusStore(
        settings,
        client=failing_client,
        embeddings=DeterministicEmbeddings(dim=TEST_EMBEDDING_DIM),
    )

    with caplog.at_level("WARNING"):
        with pytest.raises(VectorStoreError) as exc_info:
            store.count_points()
        assert sentinel not in exc_info.value.message

        with pytest.raises(VectorStoreError) as exc_info2:
            store.similarity_search_with_score("q", user_id="u1", k=2)
        assert sentinel not in exc_info2.value.message

    # Gemini invoke & stream redaction
    class FailingLLM:
        model = "fake-model"

        def invoke(self, _msgs: object) -> object:
            raise RuntimeError(f"Google SDK leaked {sentinel}")

        def stream(self, _msgs: object) -> object:
            raise RuntimeError(f"Google stream leaked {sentinel}")

    ok_store = MagicMock()
    from langchain_core.documents import Document

    ok_store.similarity_search_with_score.return_value = [
        (Document(page_content="ctx", metadata={"doc_id": "d1", "filename": "a.txt"}), 0.9)
    ]
    rag = RAGService(settings, store=ok_store, chat_model=FailingLLM())  # type: ignore[arg-type]

    with caplog.at_level("WARNING"):
        with pytest.raises(GenerationError) as gen_exc:
            rag.query("question", user_id="u1")
        assert sentinel not in gen_exc.value.message

        events = list(rag.stream_query("question", user_id="u1"))
        err_events = [data for name, data in events if name == "error"]
        assert len(err_events) == 1
        assert err_events[0]["code"] == "GENERATION_ERROR"
        assert sentinel not in str(err_events[0])

    assert sentinel not in caplog.text
