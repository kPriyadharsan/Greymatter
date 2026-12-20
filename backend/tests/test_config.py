"""Tests for expanded Settings schema, optional integration handling, and CORS parsing."""

from __future__ import annotations

from app.core.config import Settings


def test_optional_integrations_do_not_block_startup_and_default_unconfigured() -> None:
    s = Settings(
        _env_file=None,
        google_api_key="",
        zilliz_cloud_uri="",
        zilliz_cloud_token="",
        default_score_threshold="",
        database_url="",
        database_url_direct="",
        google_oauth_client_id="",
        google_oauth_client_secret="",
        r2_account_id="",
        r2_access_key_id="",
        r2_secret_access_key="",
        r2_s3_endpoint_url="",
    )
    assert s.default_score_threshold is None
    assert s.is_gemini_configured is False
    assert s.is_zilliz_configured is False
    assert s.is_database_configured is False
    assert s.is_oauth_configured is False
    assert s.is_r2_configured is False


def test_cors_supports_comma_separated_and_json_array_and_strips_wildcard_in_prod() -> None:
    csv_settings = Settings(
        _env_file=None,
        app_env="development",
        cors_origins="http://localhost:5173, http://127.0.0.1:5173/",
    )
    assert csv_settings.parsed_cors_origins == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    json_settings = Settings(
        _env_file=None,
        app_env="production",
        cors_origins='["*", "https://grey-matter.example.com/"]',
    )
    assert json_settings.parsed_cors_origins == ["https://grey-matter.example.com"]


def test_secrets_are_hidden_from_repr() -> None:
    s = Settings(
        _env_file=None,
        google_api_key="dummy-test-value-not-real",
        zilliz_cloud_token="dummy-zilliz-not-real",
        database_url="postgresql://user:pass@host/db?sslmode=require",
        google_oauth_client_secret="dummy-oauth-not-real",
        r2_secret_access_key="dummy-r2-not-real",
    )
    rendered = repr(s)
    for sentinel in (
        "dummy-test-value-not-real",
        "dummy-zilliz-not-real",
        "user:pass",
        "dummy-oauth-not-real",
        "dummy-r2-not-real",
    ):
        assert sentinel not in rendered
