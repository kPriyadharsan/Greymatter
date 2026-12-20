"""Comprehensive tests for Prompt 08: private library, versioning, isolation, and storage."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.documents import Document

from conftest import make_test_user_client
from greymatter.api.app import create_app
from greymatter.core.config import Settings
from greymatter.db import DatabaseManager
from greymatter.rag import RAGService
from greymatter.rag.milvus_store import MilvusStore
from greymatter.rag.quota import QuotaCoordinator
from tests_helpers import (
    TEST_EMBEDDING_DIM,
    DeterministicEmbeddings,
    FakeChatModel,
    FakeMilvusClient,
)


class CountingEmbeddings(DeterministicEmbeddings):
    def __init__(self, dim: int = TEST_EMBEDDING_DIM) -> None:
        super().__init__(dim)
        self.embed_doc_calls = 0
        self.fail_always = False

    def embed_documents(self, texts: list[str], batch_size: int | None = None) -> list[list[float]]:
        self.embed_doc_calls += 1
        if self.fail_always:
            raise RuntimeError("429 RESOURCE_EXHAUSTED daily quota per day")
        return super().embed_documents(texts)


class _StrictVersionAwareFakeMilvus(FakeMilvusClient):
    """Extends FakeMilvusClient with real `version_id in [...]` filter support."""

    def _matches(self, row: dict[str, Any], flt: str) -> bool:
        if not flt:
            return True
        if "version_id in [" in flt:
            import re

            m = re.search(r"version_id in \[([^\]]+)\]", flt)
            if m:
                allowed = {s.strip().strip('"') for s in m.group(1).split(",") if s.strip()}
                if row.get("version_id") not in allowed:
                    return False
                # Strip clause before delegating remaining checks
                rest = (flt[: m.start()] + flt[m.end() :]).replace(" and  and ", " and ").strip()
                rest = rest.removeprefix("and ").removesuffix(" and").strip()
                if not rest:
                    return True
                return super()._matches(row, rest)
        if 'version_id == "' in flt:
            import re

            m = re.search(r'version_id == "([^"]+)"', flt)
            if m:
                if row.get("version_id") != m.group(1):
                    return False
                rest = (flt[: m.start()] + flt[m.end() :]).replace(" and  and ", " and ").strip()
                rest = rest.removeprefix("and ").removesuffix(" and").strip()
                if not rest:
                    return True
                return super()._matches(row, rest)
        return super()._matches(row, flt)


@pytest.fixture
def library_env(test_settings: Settings, test_db: DatabaseManager) -> dict[str, Any]:
    client_db = _StrictVersionAwareFakeMilvus()
    embeddings = CountingEmbeddings(TEST_EMBEDDING_DIM)
    rag = RAGService(
        test_settings,
        milvus_client=client_db,
        embeddings=embeddings,
        chat_model=FakeChatModel(),
    )
    app = create_app(
        settings=test_settings,
        rag_service=rag,
        db_manager=test_db,
    )
    return {
        "app": app,
        "rag": rag,
        "milvus": client_db,
        "embeddings": embeddings,
        "settings": test_settings,
        "db": test_db,
    }


async def test_multi_user_isolation_metadata_versions_storage_and_query(
    library_env: dict[str, Any],
) -> None:
    app = library_env["app"]
    settings = library_env["settings"]
    db = library_env["db"]

    client_a, user_a, _ = await make_test_user_client(
        settings=settings,
        db=db,
        app=app,
        google_sub="sub-user-a",
        email="a@example.com",
        display_name="User A",
    )
    client_b, user_b, _ = await make_test_user_client(
        settings=settings,
        db=db,
        app=app,
        google_sub="sub-user-b",
        email="b@example.com",
        display_name="User B",
    )

    with client_a, client_b:
        # User A uploads a document (even if client attempts forged user_id form field)
        up = client_a.post(
            "/api/v1/documents",
            files={
                "file": (
                    "company_policy.md",
                    b"# Policy\nSecret alpha policy rule is 42.",
                    "text/markdown",
                )
            },
            data={
                "title": "Company Policy",
                "author": "Alice Admin",
                "category": "Documentation",
                "publication_year": "2025",
                "description": "Internal handbook",
                "tags": "policy,hr",
                "user_id": str(user_b.id),  # Forged field must be ignored!
            },
        )
        assert up.status_code == 201
        doc_a = up.json()
        doc_id = doc_a["doc_id"]
        assert doc_a["title"] == "Company Policy"
        assert doc_a["author"] == "Alice Admin"
        assert doc_a["category"] == "Documentation"
        assert doc_a["version_number"] == 1

        # User B cannot see, fetch, patch, list versions, update, delete, or query User A's doc
        assert client_b.get("/api/v1/documents").json()["total"] == 0
        assert client_b.get(f"/api/v1/documents/{doc_id}").status_code == 404
        assert (
            client_b.patch(f"/api/v1/documents/{doc_id}", json={"title": "Hacked"}).status_code
            == 404
        )
        assert client_b.get(f"/api/v1/documents/{doc_id}/versions").status_code == 404
        assert (
            client_b.post(
                f"/api/v1/documents/{doc_id}/versions",
                files={"file": ("hack.txt", b"hijack", "text/plain")},
            ).status_code
            == 404
        )
        assert client_b.delete(f"/api/v1/documents/{doc_id}").status_code == 404

        q_b = client_b.post("/api/v1/query", json={"question": "What is the alpha policy rule?"})
        assert q_b.status_code == 200
        assert q_b.json()["sources"] == []

        # User B's storage summary is strictly isolated (all zeros)
        stor_b = client_b.get("/api/v1/storage/summary").json()
        assert stor_b["documents_count"] == 0
        assert stor_b["active_chunks_count"] == 0
        assert stor_b["is_estimate"] is True

        # User A's storage summary reflects their document
        stor_a = client_a.get("/api/v1/storage/summary").json()
        assert stor_a["documents_count"] == 1
        assert stor_a["active_versions_count"] == 1
        assert stor_a["active_chunks_count"] == doc_a["chunk_count"]
        assert stor_a["estimated_text_bytes"] > 0
        assert (
            stor_a["estimated_embedding_bytes"]
            == doc_a["chunk_count"] * settings.gemini_embedding_dim * 4
        )

        # User A's query returns enriched citations with title & author
        q_a = client_a.post("/api/v1/query", json={"question": "What is the alpha policy rule?"})
        assert q_a.status_code == 200
        sources_a = q_a.json()["sources"]
        assert len(sources_a) >= 1
        assert sources_a[0]["title"] == "Company Policy"
        assert sources_a[0]["author"] == "Alice Admin"
        assert sources_a[0]["filename"] == "company_policy.md"

        # Sanity: user_a owns the doc
        assert user_a.id != user_b.id


async def test_version_update_staging_activation_and_failed_update_safety(
    library_env: dict[str, Any],
) -> None:
    app = library_env["app"]
    settings = library_env["settings"]
    db = library_env["db"]
    embeddings: CountingEmbeddings = library_env["embeddings"]
    milvus: _StrictVersionAwareFakeMilvus = library_env["milvus"]

    client, _, _ = await make_test_user_client(
        settings=settings,
        db=db,
        app=app,
        google_sub="sub-ver-user",
        email="ver@example.com",
        display_name="Version User",
    )

    with client:
        # Initial upload (v1)
        r1 = client.post(
            "/api/v1/documents",
            files={
                "file": (
                    "Policy_v1.txt",
                    b"Version one office hours are nine to five.",
                    "text/plain",
                )
            },
            data={"title": "Office Policy", "category": "Notes"},
        )
        assert r1.status_code == 201
        doc_id = r1.json()["doc_id"]
        v1_id = r1.json()["version_id"]
        assert r1.json()["version_number"] == 1

        # PATCH metadata only must NOT trigger embeddings
        calls_before_patch = embeddings.embed_doc_calls
        patched = client.patch(
            f"/api/v1/documents/{doc_id}",
            json={"author": "Ops Team", "description": "Updated metadata"},
        )
        assert patched.status_code == 200
        assert patched.json()["author"] == "Ops Team"
        assert patched.json()["title"] == "Office Policy"
        assert embeddings.embed_doc_calls == calls_before_patch

        # Failed v2 update (persistent 429 daily quota) preserves v1 & cleans staging vectors
        embeddings.fail_always = True
        r_fail = client.post(
            f"/api/v1/documents/{doc_id}/versions",
            files={
                "file": (
                    "Policy_broken.txt",
                    b"Broken version should never replace v1.",
                    "text/plain",
                )
            },
        )
        assert r_fail.status_code == 429
        embeddings.fail_always = False

        # Verify v1 is STILL active and searchable
        doc_after_fail = client.get(f"/api/v1/documents/{doc_id}").json()
        assert doc_after_fail["status"] == "indexed"
        assert doc_after_fail["active_version_id"] == v1_id
        assert doc_after_fail["title"] == "Office Policy"

        q_after_fail = client.post("/api/v1/query", json={"question": "office hours"})
        assert q_after_fail.status_code == 200
        assert "nine to five" in q_after_fail.json()["sources"][0]["snippet"].lower()

        # Successful update (v3 because v2 failed) preserves doc_id & replaces active version
        r_ok = client.post(
            f"/api/v1/documents/{doc_id}/versions",
            files={
                "file": (
                    "Policy_Final.txt",
                    b"Final edition office hours are ten to six.",
                    "text/plain",
                )
            },
        )
        assert r_ok.status_code == 201
        v3_id = r_ok.json()["version_id"]
        assert r_ok.json()["doc_id"] == doc_id  # Same doc_id!
        assert r_ok.json()["version_number"] == 3
        assert r_ok.json()["title"] == "Office Policy"  # Title NOT overwritten by filename!

        # Library still has exactly 1 document entry
        listed = client.get("/api/v1/documents").json()
        assert listed["total"] == 1

        # Version history shows v3 (indexed/active), v2 (failed), v1 (superseded)
        versions = client.get(f"/api/v1/documents/{doc_id}/versions").json()["items"]
        assert [v["version_number"] for v in versions] == [3, 2, 1]
        assert versions[0]["is_active"] is True
        assert versions[0]["status"] == "indexed"
        assert versions[0]["filename"] == "Policy_Final.txt"
        assert versions[1]["status"] == "failed"
        assert versions[2]["status"] == "superseded"
        assert versions[2]["is_active"] is False

        # Old v1 vectors were cleaned up after activation; only v3 remains in Milvus!
        stored_rows = milvus.query(
            collection_name=settings.milvus_collection_name,
            filter="",
            output_fields=["version_id"],
            limit=100,
        )
        assert {r["version_id"] for r in stored_rows} == {v3_id}

        # Search returns ONLY v3 content (never mixes v1 & v3)
        q_v3 = client.post("/api/v1/query", json={"question": "office hours"})
        assert q_v3.status_code == 200
        assert all(s["version_id"] == v3_id for s in q_v3.json()["sources"])
        assert "ten to six" in q_v3.json()["sources"][0]["snippet"].lower()

        # Storage summary counts 1 previous (superseded) and 1 failed version metadata record
        stor = client.get("/api/v1/storage/summary").json()
        assert stor["documents_count"] == 1
        assert stor["active_versions_count"] == 1
        assert stor["previous_versions_count"] == 1
        assert stor["failed_versions_count"] == 1

        # Conversation history survives document deletion
        conv = client.post("/api/v1/conversations", json={"title": "Policy chat"}).json()
        conv_id = conv["id"]
        assert (
            client.post(
                "/api/v1/query",
                json={"question": "office hours", "conversation_id": conv_id},
            ).status_code
            == 200
        )

        # Delete removes ALL versions' vectors & document metadata, keeps conversation
        del_resp = client.delete(f"/api/v1/documents/{doc_id}")
        assert del_resp.status_code == 200
        assert client.get(f"/api/v1/documents/{doc_id}").status_code == 404
        assert client.get(f"/api/v1/conversations/{conv_id}").status_code == 200
        assert (
            milvus.query(
                collection_name=settings.milvus_collection_name,
                filter="",
                output_fields=["id"],
                limit=100,
            )
            == []
        )


async def test_search_category_filter_and_sort(library_env: dict[str, Any]) -> None:
    app = library_env["app"]
    settings = library_env["settings"]
    db = library_env["db"]

    client, _, _ = await make_test_user_client(
        settings=settings,
        db=db,
        app=app,
        google_sub="sub-sort-user",
        email="sort@example.com",
        display_name="Sort User",
    )

    with client:
        client.post(
            "/api/v1/documents",
            files={"file": ("z.txt", b"Zeta notes content.", "text/plain")},
            data={"title": "Zebra Guide", "category": "Notes"},
        )
        client.post(
            "/api/v1/documents",
            files={"file": ("a.txt", b"Alpha book content.", "text/plain")},
            data={"title": "Alpha Book", "author": "Jane Doe", "category": "Book"},
        )

        by_title = client.get("/api/v1/documents", params={"sort": "title"}).json()["items"]
        assert [d["title"] for d in by_title] == ["Alpha Book", "Zebra Guide"]

        only_books = client.get("/api/v1/documents", params={"category": "Book"}).json()["items"]
        assert [d["title"] for d in only_books] == ["Alpha Book"]

        searched = client.get("/api/v1/documents", params={"search": "jane"}).json()["items"]
        assert [d["title"] for d in searched] == ["Alpha Book"]


def test_batched_active_version_filter_and_empty_fail_closed(test_settings: Settings) -> None:
    milvus = _StrictVersionAwareFakeMilvus()
    store = MilvusStore(
        test_settings,
        client=milvus,
        embeddings=DeterministicEmbeddings(TEST_EMBEDDING_DIM),
    )
    docs = [
        Document(
            page_content="Target chunk inside version 150.",
            metadata={
                "doc_id": "d150",
                "version_id": "v-150",
                "user_id": "user-x",
                "filename": "doc.txt",
                "file_type": "txt",
                "content_hash": "h",
                "source": "doc.txt",
                "chunk_index": 0,
            },
        ),
        Document(
            page_content="Inactive superseded chunk.",
            metadata={
                "doc_id": "d150",
                "version_id": "v-old",
                "user_id": "user-x",
                "filename": "doc.txt",
                "file_type": "txt",
                "content_hash": "h",
                "source": "doc.txt",
                "chunk_index": 1,
            },
        ),
    ]
    store.add_documents(docs, ["id-150", "id-old"])

    # Empty active_version_ids MUST fail closed and return []
    assert (
        store.similarity_search_with_score(
            "target",
            user_id="user-x",
            k=5,
            active_version_ids=[],
        )
        == []
    )

    # 151 active versions exercises multi-batch filter splitting (>100 IDs per Milvus query)
    many_versions = [f"v-{i}" for i in range(151)]
    hits = store.similarity_search_with_score(
        "target",
        user_id="user-x",
        k=5,
        active_version_ids=many_versions,
    )
    assert len(hits) == 1
    assert hits[0][0].metadata["version_id"] == "v-150"


async def test_quota_reserve_async_fails_closed_when_fallback_disabled(
    test_settings: Settings,
) -> None:
    class _BrokenDb:
        is_configured = True

        def session(self) -> Any:
            raise RuntimeError("Neon unreachable")

    from greymatter.rag.quota import embedding_quota_limits

    coordinator = QuotaCoordinator(test_settings, db_manager=_BrokenDb())
    res = await coordinator.reserve_async(
        embedding_quota_limits(test_settings),
        requests=1,
        estimated_tokens=100,
        allow_local_fallback=False,
    )
    assert res.allowed is False
    assert res.denied_code == "GEMINI_RATE_LIMITED"
