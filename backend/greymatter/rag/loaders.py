"""Document loaders for PDF, TXT, and Markdown files."""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

from langchain_core.documents import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from greymatter.rag.exceptions import IngestionError, UnsupportedFileTypeError
from greymatter.rag.models import SUPPORTED_EXTENSIONS


def sanitize_filename(filename: str) -> str:
    """Strip any directory components so untrusted upload names cannot inject paths."""
    cleaned = filename.replace("\\", "/").strip()
    name = Path(cleaned).name
    return name or "upload"


def normalize_extension(filename: str) -> str:
    """Return lowercase file extension and validate support."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise UnsupportedFileTypeError(
            f"Unsupported file type '{ext or '<none>'}'. Allowed: {allowed}",
            details={"filename": safe_name, "allowed": sorted(SUPPORTED_EXTENSIONS)},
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
    safe_name = sanitize_filename(filename)
    ext = normalize_extension(safe_name)
    file_type = ext.lstrip(".")
    resolved_source = source or safe_name

    if not data:
        raise IngestionError(f"File '{safe_name}' is empty.")

    if ext == ".pdf":
        return _load_pdf(data, filename=safe_name, source=resolved_source)

    docs = _load_text(
        data,
        filename=safe_name,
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


def _load_pdf(
    data: bytes,
    *,
    filename: str,
    source: str,
) -> tuple[list[Document], str, int]:
    if not data.lstrip().startswith(b"%PDF-"):
        raise IngestionError(f"File '{filename}' is not a valid PDF (missing %PDF- header).")

    try:
        reader = PdfReader(BytesIO(data))
    except PdfReadError as exc:
        raise IngestionError(f"Failed to read PDF '{filename}': {exc}") from exc

    if reader.is_encrypted:
        raise IngestionError(
            f"PDF '{filename}' is encrypted. Upload an unlocked PDF to index it."
        )

    page_count = len(reader.pages)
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
    return docs, "pdf", page_count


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
