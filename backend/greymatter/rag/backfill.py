"""Idempotent backfill reconstructing PostgreSQL document rows from Zilliz metadata."""

from __future__ import annotations

from dataclasses import dataclass

from greymatter.db.repositories import DocumentRepository
from greymatter.db.session import DatabaseManager
from greymatter.rag.milvus_store import MilvusStore


@dataclass(slots=True)
class BackfillReport:
    found_docs: int
    inserted: int
    skipped_existing: int
    unrecoverable_fields: tuple[str, ...] = ("file_size_bytes",)


async def backfill_milvus_to_postgres(
    store: MilvusStore,
    db: DatabaseManager,
    *,
    page_size: int = 500,
) -> BackfillReport:
    """Scan Zilliz metadata in pages and insert missing PostgreSQL document rows.

    Never modifies or deletes any vector chunks in Zilliz Cloud.
    """
    summaries = store.iter_all_documents(page_size=page_size)
    inserted = 0
    skipped = 0

    async with db.session() as session:
        repo = DocumentRepository(session)
        for summary in summaries:
            was_inserted = await repo.upsert_from_backfill(summary)
            if was_inserted:
                inserted += 1
            else:
                skipped += 1

    return BackfillReport(
        found_docs=len(summaries),
        inserted=inserted,
        skipped_existing=skipped,
    )
