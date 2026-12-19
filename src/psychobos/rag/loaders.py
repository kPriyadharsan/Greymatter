"""Document loaders for PDF, TXT, and Markdown files."""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

from langchain_core.documents import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from psychobos.rag.exceptions import IngestionError, UnsupportedFileTypeError
from psychobos.rag.models import SUPPORTED_EXTENSIONS


def normalize_extension(filename: str) -> str:
    """Return lowercase file extension and validate support."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise UnsupportedFileTypeError(
            f"Unsupported file type '{ext or '<none>'}'. Allowed: {allowed}",
            details={"filename": filename, "allowed": sorted(SUPPORTED_EXTENSIONS)},
        )
    return ext


def compute_content_hash(data: bytes) -> str:
    """Compute SHA-256 hex digest of raw document bytes."""
    return hashlib.sha256(data).hexdigest()


def load_bytes(
    data: bytes,
    *,
    filename: str,
    source: str | None = None,
) -> tuple[list[Document], str, int | None]:
    """Load raw document bytes into LangChain Documents.

    Returns ``(documents, file_type, page_count)``.
    """
    ext = normalize_extension(filename)
    file_type = ext.lstrip(".")
    resolved_source = source or filename

    if not data:
        raise IngestionError(f"File '{filename}' is empty.")

    if ext == ".pdf":
        docs = _load_pdf(data, filename=filename, source=resolved_source)
        return docs, file_type, _pdf_page_count(data)

    docs = _load_text(
        data,
        filename=filename,
        source=resolved_source,
        file_type=file_type,
    )
    return docs, file_type, None


def load_path(path: Path) -> tuple[list[Document], bytes, str, int | None]:
    """Read a local file and load it into LangChain Documents.

    Returns ``(documents, raw_bytes, file_type, page_count)``.
    """
    if not path.is_file():
        raise IngestionError(f"File not found: {path}")
    data = path.read_bytes()
    docs, file_type, page_count = load_bytes(data, filename=path.name, source=str(path))
    return docs, data, file_type, page_count


def _pdf_page_count(data: bytes) -> int:
    reader = PdfReader(BytesIO(data))
    return len(reader.pages)


def _load_pdf(data: bytes, *, filename: str, source: str) -> list[Document]:
    try:
        reader = PdfReader(BytesIO(data))
    except PdfReadError as exc:
        raise IngestionError(f"Failed to read PDF '{filename}': {exc}") from exc

    docs: list[Document] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception as exc:
            raise IngestionError(
                f"Failed to extract text from '{filename}' page {idx}: {exc}"
            ) from exc
        if text:
            docs.append(
                Document(
                    page_content=text,
                    metadata={
                        "source": source,
                        "filename": filename,
                        "file_type": "pdf",
                        "page": idx,
                    },
                )
            )

    if not docs:
        raise IngestionError(f"No extractable text found in PDF '{filename}'.")
    return docs


def _load_text(data: bytes, *, filename: str, source: str, file_type: str) -> list[Document]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = data.decode("latin-1")
        except UnicodeDecodeError as exc:
            raise IngestionError(f"Unable to decode text file '{filename}': {exc}") from exc

    text = text.strip()
    if not text:
        raise IngestionError(f"No text content found in '{filename}'.")

    return [
        Document(
            page_content=text,
            metadata={
                "source": source,
                "filename": filename,
                "file_type": file_type,
                "page": None,
            },
        )
    ]
