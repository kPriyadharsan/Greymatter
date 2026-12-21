"""Unit tests for document loaders."""

from __future__ import annotations

import pytest

from greymatter.rag.exceptions import IngestionError, UnsupportedFileTypeError
from greymatter.rag.loaders import load_bytes, sanitize_filename


def test_load_markdown_and_text() -> None:
    docs, file_type, page_count = load_bytes(b"# Hello\n\nWorld", filename="notes.md")
    assert file_type == "md"
    assert page_count is None
    assert len(docs) == 1
    assert "Hello" in docs[0].page_content

    txt_docs, txt_type, _ = load_bytes(b"Plain text content", filename="sample.TXT")
    assert txt_type == "txt"
    assert txt_docs[0].page_content == "Plain text content"


def test_sanitize_filename_strips_paths() -> None:
    assert sanitize_filename("../../etc/passwd.txt") == "passwd.txt"
    assert sanitize_filename(r"C:\secret\notes.md") == "notes.md"
    assert sanitize_filename("   ") == "upload"


def test_load_unsupported_extension() -> None:
    with pytest.raises(UnsupportedFileTypeError):
        load_bytes(b"data", filename="report.docx")


def test_load_empty_file_fails() -> None:
    with pytest.raises(IngestionError):
        load_bytes(b"", filename="empty.txt")
    with pytest.raises(IngestionError):
        load_bytes(b"   \n\t ", filename="whitespace.md")


def test_load_invalid_pdf_fails() -> None:
    with pytest.raises(IngestionError, match="missing %PDF- header"):
        load_bytes(b"not a real pdf", filename="broken.pdf")
    with pytest.raises(IngestionError):
        load_bytes(b"%PDF-1.4 truncated garbage", filename="corrupt.pdf")
