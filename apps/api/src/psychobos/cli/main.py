"""Typer CLI wrapping RAGService and the FastAPI server."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer
import uvicorn

from psychobos.core.config import get_settings
from psychobos.db import DatabaseManager
from psychobos.rag import QueryFilters, RAGError, RAGService
from psychobos.rag.backfill import backfill_milvus_to_postgres

app = typer.Typer(
    name="psychobos",
    help="PSYCHOBOS RAG CLI (FastAPI -> RAG Package -> LangChain -> Zilliz Cloud + Gemini).",
    no_args_is_help=True,
)
docs_app = typer.Typer(help="Manage indexed documents.", no_args_is_help=True)
db_app = typer.Typer(help="Database maintenance commands.", no_args_is_help=True)
app.add_typer(docs_app, name="docs")
app.add_typer(db_app, name="db")


def _build_service() -> RAGService:
    return RAGService(get_settings())


@app.command()
def ingest(
    path: Path = typer.Argument(..., exists=True, help="File or directory (.pdf, .txt, .md)."),
    tag: list[str] = typer.Option(default=[], help="Optional tag (repeatable)."),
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
            if not results:
                typer.echo(f"No supported files found in {path}.")
                return
            for item in results:
                typer.echo(
                    f"[{item.status}] {item.filename} "
                    f"(doc_id={item.doc_id}, chunks={item.chunk_count})"
                )
        else:
            item = rag.ingest_file(path, tags=tag, overwrite=overwrite)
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
    top_k: int | None = typer.Option(None, "--top-k", help="Number of chunks to retrieve."),
    score_threshold: float | None = typer.Option(
        None,
        "--score-threshold",
        help="Minimum similarity score (0.0 - 1.0).",
    ),
    doc_id: list[str] = typer.Option([], "--doc-id", help="Filter by document ID."),
    tag: list[str] = typer.Option([], "--tag", help="Filter by tag."),
) -> None:
    """Run a grounded query against indexed documents."""
    filters = QueryFilters(
        doc_ids=doc_id or None,
        tags=tag or None,
    )
    rag = _build_service()
    try:
        result = rag.query(
            question,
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
    """List indexed documents."""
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
) -> None:
    """Delete a document and all of its vectors from Zilliz Cloud."""
    rag = _build_service()
    try:
        result = rag.delete_document(doc_id)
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
    """Idempotently backfill PostgreSQL document metadata from Zilliz Cloud."""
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


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8000, "--port"),
    reload: bool = typer.Option(False, "--reload"),
) -> None:
    """Start the FastAPI server with uvicorn."""
    uvicorn.run("psychobos.main:app", host=host, port=port, reload=reload)
