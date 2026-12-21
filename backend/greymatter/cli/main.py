"""Typer CLI wrapping RAGService, database maintenance, and legacy ownership claim."""

from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

import typer
import uvicorn

from greymatter.core.config import get_settings
from greymatter.db import DatabaseManager
from greymatter.db.repositories import (
    ConversationRepository,
    DocumentRepository,
    UserRepository,
)
from greymatter.rag import QueryFilters, RAGError, RAGService
from greymatter.rag.backfill import backfill_milvus_to_postgres

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

app = typer.Typer(
    name="greymatter",
    help="Grey Matter RAG CLI (FastAPI -> RAG Package -> LangChain -> Zilliz Cloud + Gemini).",
    no_args_is_help=True,
)
docs_app = typer.Typer(help="Manage indexed documents.", no_args_is_help=True)
db_app = typer.Typer(help="Database maintenance commands.", no_args_is_help=True)
auth_app = typer.Typer(
    help="Authentication & ownership maintenance commands.",
    no_args_is_help=True,
)
app.add_typer(docs_app, name="docs")
app.add_typer(db_app, name="db")
app.add_typer(auth_app, name="auth")


def _build_service() -> RAGService:
    return RAGService(get_settings())


@app.command()
def ingest(
    path: Path = typer.Argument(..., exists=True, help="File or directory (.pdf, .txt, .md)."),
    user_id: str | None = typer.Option(None, "--user-id", help="Owner user UUID for new chunks."),
    tag: list[str] = typer.Option([], help="Optional tag (repeatable)."),
    overwrite: bool = typer.Option(False, "--overwrite", help="Re-index if already present."),
    recursive: bool = typer.Option(
        True,
        "--recursive/--no-recursive",
        help="Recursively scan directories.",
    ),
) -> None:
    """Ingest a file or directory of documents into Zilliz Cloud."""
    rag = _build_service()
    try:
        if path.is_dir():
            results = rag.ingest_directory(
                path,
                tags=tag,
                overwrite=overwrite,
                recursive=recursive,
            )
            for item in results:
                typer.echo(
                    f"[{item.status}] {item.filename} "
                    f"(doc_id={item.doc_id}, chunks={item.chunk_count})"
                )
        else:
            item = rag.ingest_file(path, user_id=user_id, tags=tag, overwrite=overwrite)
            typer.echo(
                f"[{item.status}] {item.filename} "
                f"(doc_id={item.doc_id}, chunks={item.chunk_count})"
            )
    except RAGError as exc:
        typer.secho(f"Error [{exc.code}]: {exc.message}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    finally:
        rag.close()


@app.command()
def query(
    question: str = typer.Argument(..., help="Question to answer using indexed documents."),
    user_id: str = typer.Option(..., "--user-id", help="Owner user UUID for scoped retrieval."),
    top_k: int | None = typer.Option(None, "--top-k", help="Number of chunks to retrieve."),
    score_threshold: float | None = typer.Option(
        None,
        "--score-threshold",
        help="Minimum similarity score (0.0 - 1.0).",
    ),
    doc_id: list[str] = typer.Option([], "--doc-id", help="Filter by document ID."),
    tag: list[str] = typer.Option([], "--tag", help="Filter by tag."),
) -> None:
    """Run a grounded, user-scoped query against indexed documents."""
    filters = QueryFilters(
        doc_ids=doc_id or None,
        tags=tag or None,
    )
    rag = _build_service()
    try:
        result = rag.query(
            question,
            user_id=user_id,
            top_k=top_k,
            score_threshold=score_threshold,
            filters=filters if (doc_id or tag) else None,
        )
        typer.echo(result.answer)
        if result.sources:
            typer.echo("\nSources:")
            for src in result.sources:
                page = f" p.{src.page}" if src.page is not None else ""
                typer.echo(f"  [{src.index}] {src.filename}{page} (score={src.score:.4f})")
        typer.echo(f"\nModel: {result.model} | Latency: {result.latency_ms}ms")
    except RAGError as exc:
        typer.secho(f"Error [{exc.code}]: {exc.message}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    finally:
        rag.close()


@docs_app.command("list")
def list_docs(
    limit: int = typer.Option(20, "--limit", min=1, max=200),
    offset: int = typer.Option(0, "--offset", min=0),
    tag: str | None = typer.Option(None, "--tag"),
) -> None:
    """List indexed documents directly from Zilliz Cloud (admin inspection)."""
    rag = _build_service()
    try:
        result = rag.list_documents(limit=limit, offset=offset, tag=tag)
        if not result.items:
            typer.echo("No documents indexed.")
            return
        typer.echo(f"Showing {len(result.items)} of {result.total} documents:")
        for doc in result.items:
            tags = f" tags={','.join(doc.tags)}" if doc.tags else ""
            typer.echo(
                f"  - {doc.doc_id} | {doc.filename} ({doc.file_type}, "
                f"{doc.chunk_count} chunks){tags}"
            )
    except RAGError as exc:
        typer.secho(f"Error [{exc.code}]: {exc.message}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    finally:
        rag.close()


@docs_app.command("delete")
def delete_doc(
    doc_id: str = typer.Argument(..., help="Document ID to delete."),
    user_id: str | None = typer.Option(None, "--user-id", help="Optional owner filter."),
) -> None:
    """Delete a document and all of its vectors from Zilliz Cloud."""
    rag = _build_service()
    try:
        result = rag.delete_document(doc_id, user_id=user_id)
        typer.echo(f"Deleted {result.doc_id} ({result.deleted_chunks} chunks removed).")
    except RAGError as exc:
        typer.secho(f"Error [{exc.code}]: {exc.message}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    finally:
        rag.close()


@db_app.command("backfill")
def backfill_db(
    page_size: int = typer.Option(500, "--page-size", min=1, max=2000),
) -> None:
    """Idempotently backfill unowned PostgreSQL document metadata from Zilliz Cloud."""
    settings = get_settings()
    rag = RAGService(settings)
    db = DatabaseManager(settings)

    async def _run() -> None:
        try:
            report = await backfill_milvus_to_postgres(rag._store, db, page_size=page_size)
            typer.echo(
                f"Backfill complete: found={report.found_docs}, "
                f"inserted={report.inserted}, skipped_existing={report.skipped_existing}"
            )
            if report.unrecoverable_fields:
                typer.echo(
                    "Unrecoverable fields (defaulted): "
                    + ", ".join(report.unrecoverable_fields)
                )
        finally:
            await db.close()
            rag.close()

    try:
        asyncio.run(_run())
    except RAGError as exc:
        typer.secho(f"Error [{exc.code}]: {exc.message}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc


@auth_app.command("claim-legacy")
def claim_legacy(
    user_id: str = typer.Option(..., "--user-id", help="Existing Grey Matter user UUID."),
    dry_run: bool = typer.Option(
        True,
        "--dry-run/--apply",
        help="Preview affected NULL-owned rows (default) or apply ownership assignment.",
    ),
    confirm: bool = typer.Option(
        False,
        "--yes",
        help="Confirm explicit ownership claim when using --apply.",
    ),
) -> None:
    """Preview or explicitly claim NULL-owned legacy docs, conversations, and vectors."""
    try:
        target_uuid = uuid.UUID(user_id)
    except ValueError as exc:
        typer.secho("Invalid --user-id UUID.", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    if not dry_run and not confirm:
        typer.secho(
            "Refusing to apply without --yes confirmation. Run with --dry-run first.",
            fg=typer.colors.YELLOW,
            err=True,
        )
        raise typer.Exit(code=1)

    settings = get_settings()
    rag = RAGService(settings)
    db = DatabaseManager(settings)

    async def _run() -> None:
        try:
            async with db.session() as session:
                user = await UserRepository(session).get_user_by_id(target_uuid)
                if user is None:
                    typer.secho(f"User '{target_uuid}' not found.", fg=typer.colors.RED, err=True)
                    raise typer.Exit(code=1)

                doc_repo = DocumentRepository(session)
                conv_repo = ConversationRepository(session)
                legacy_docs = await doc_repo.list_legacy_unowned()
                legacy_doc_ids = [d.doc_id for d in legacy_docs]
                legacy_convs = await conv_repo.count_legacy_unowned()

                vector_count = rag._store.count_and_claim_legacy_vectors(
                    legacy_doc_ids,
                    user_id=str(target_uuid),
                    dry_run=dry_run,
                )

                if dry_run:
                    typer.echo(
                        f"[DRY RUN] Would assign to {user.email} ({target_uuid}): "
                        f"documents={len(legacy_doc_ids)}, "
                        f"conversations={legacy_convs}, "
                        f"vectors={vector_count}"
                    )
                    return

                claimed_docs = await doc_repo.claim_legacy_documents(target_uuid)
                claimed_convs = await conv_repo.claim_legacy_conversations(target_uuid)
                typer.echo(
                    f"[APPLIED] Assigned to {user.email} ({target_uuid}): "
                    f"documents={len(claimed_docs)}, "
                    f"conversations={claimed_convs}, "
                    f"vectors={vector_count}"
                )
        finally:
            await db.close()
            rag.close()

    asyncio.run(_run())


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8000, "--port"),
    reload: bool = typer.Option(False, "--reload"),
) -> None:
    """Start the FastAPI server with uvicorn (uses SelectorEventLoop on Windows)."""
    loop_option = "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto"
    uvicorn.run(
        "greymatter.main:app",
        host=host,
        port=port,
        reload=reload,
        loop=loop_option,  # type: ignore[arg-type]
    )
