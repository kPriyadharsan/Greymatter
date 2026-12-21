"""API tests for /api/v1/documents endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_upload_list_get_delete_lifecycle(api_client: TestClient) -> None:
    # Upload new document
    resp = api_client.post(
        "/api/v1/documents",
        files={"file": ("notes.md", b"# Architecture\nFastAPI calls RAGService.", "text/markdown")},
        data={"tags": "design,api"},
    )
    assert resp.status_code == 201
    doc = resp.json()
    assert doc["status"] == "indexed"
    assert doc["tags"] == ["api", "design"]
    doc_id = doc["doc_id"]

    # Duplicate upload returns 200 skipped
    dup = api_client.post(
        "/api/v1/documents",
        files={"file": ("notes.md", b"# Architecture\nFastAPI calls RAGService.", "text/markdown")},
    )
    assert dup.status_code == 200
    assert dup.json()["status"] == "skipped"
    assert dup.json()["doc_id"] == doc_id

    # List documents
    listed = api_client.get("/api/v1/documents", params={"tag": "design"})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    # Get document
    fetched = api_client.get(f"/api/v1/documents/{doc_id}")
    assert fetched.status_code == 200
    assert fetched.json()["filename"] == "notes.md"

    # Delete document
    deleted = api_client.delete(f"/api/v1/documents/{doc_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted_chunks"] == doc["chunk_count"]

    # Confirm 404 envelope
    missing = api_client.get(f"/api/v1/documents/{doc_id}")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


def test_upload_unsupported_type_returns_415(api_client: TestClient) -> None:
    resp = api_client.post(
        "/api/v1/documents",
        files={"file": ("bad.exe", b"binary", "application/octet-stream")},
    )
    assert resp.status_code == 415
    assert resp.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"


def test_upload_too_large_returns_413(api_client: TestClient) -> None:
    oversized = b"x" * (1024 * 1024 + 1)  # max_upload_mb=1 + 1 byte in test settings
    resp = api_client.post(
        "/api/v1/documents",
        files={"file": ("huge.txt", oversized, "text/plain")},
    )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_upload_exact_max_bytes_passes_size_guard(
    api_client: TestClient,
    rag_service,
    monkeypatch,
) -> None:
    """Exactly max_upload_bytes passes the HTTP 413 guard (no silent truncation)."""
    from datetime import UTC, datetime

    from greymatter.rag.models import IngestionResult

    seen_sizes: list[int] = []

    async def fake_ingest(data: bytes, **_kwargs: object) -> IngestionResult:
        seen_sizes.append(len(data))
        return IngestionResult(
            doc_id="exact-doc",
            version_id=str(_kwargs.get("version_id", "")),
            filename="exact.txt",
            file_type="txt",
            content_hash="sha256:exact",
            chunk_count=1,
            page_count=None,
            text_bytes=len(data),
            embedding_bytes=64,
            embedding_model="fake-embedding",
            tags=[],
            status="indexed",
            ingested_at=datetime.now(UTC),
        )

    monkeypatch.setattr(rag_service, "aingest_version_bytes", fake_ingest)
    exact = b"a" * (1024 * 1024)  # exactly 1 MB (max_upload_mb=1)
    resp = api_client.post(
        "/api/v1/documents",
        files={"file": ("exact.txt", exact, "text/plain")},
    )
    assert resp.status_code == 201
    assert seen_sizes == [1024 * 1024]
