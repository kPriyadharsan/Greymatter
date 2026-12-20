"""Citation extraction and validation against retrieved RAG source chunks."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from greymatter.rag.models import SourceCitation

CitationStatus = Literal["cited", "uncited", "no_sources", "invalid_citations"]

_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
_CITATION_TOKEN_RE = re.compile(r"(?<!\[)\[(\d+)\](?!\])")


class CitationValidation(BaseModel):
    """Validated mapping between numeric citations in an answer and retrieved sources."""

    cited_indices: list[int] = Field(default_factory=list)
    invalid_indices: list[int] = Field(default_factory=list)
    cited_sources: list[SourceCitation] = Field(default_factory=list)
    citation_status: CitationStatus
    warning: str | None = None


def extract_citation_indices(answer: str) -> list[int]:
    """Return unique numeric citation indices in order of first appearance.

    Code blocks and inline code spans are stripped before matching so literal
    bracketed array indices like ``items[0]`` inside code are not treated as citations.
    """
    if not answer:
        return []

    cleaned = _FENCED_CODE_RE.sub("", answer)
    cleaned = _INLINE_CODE_RE.sub("", cleaned)

    seen: set[int] = set()
    ordered: list[int] = []
    for match in _CITATION_TOKEN_RE.finditer(cleaned):
        index = int(match.group(1))
        if index not in seen:
            seen.add(index)
            ordered.append(index)
    return ordered


def validate_citations(
    answer: str,
    sources: list[SourceCitation],
) -> tuple[list[SourceCitation], CitationValidation]:
    """Validate every numeric citation emitted in ``answer`` against ``sources``.

    Returns ``(annotated_sources, validation)`` where each source has ``cited``
    set strictly according to whether its index appeared validly in ``answer``.
    """
    by_index = {source.index: source for source in sources}
    extracted = extract_citation_indices(answer)

    valid_indices: list[int] = []
    invalid_indices: list[int] = []
    for index in extracted:
        if index in by_index:
            valid_indices.append(index)
        else:
            invalid_indices.append(index)

    valid_set = set(valid_indices)
    annotated = [
        source.model_copy(update={"cited": source.index in valid_set}) for source in sources
    ]
    cited_sources = [by_index[i].model_copy(update={"cited": True}) for i in valid_indices]

    if not sources:
        if invalid_indices:
            invalid_fmt = ", ".join(f"[{i}]" for i in invalid_indices)
            return annotated, CitationValidation(
                cited_indices=[],
                invalid_indices=invalid_indices,
                cited_sources=[],
                citation_status="invalid_citations",
                warning=f"Answer referenced non-existent source(s): {invalid_fmt}.",
            )
        return annotated, CitationValidation(
            cited_indices=[],
            invalid_indices=[],
            cited_sources=[],
            citation_status="no_sources",
            warning=None,
        )

    if invalid_indices:
        invalid_fmt = ", ".join(f"[{i}]" for i in invalid_indices)
        return annotated, CitationValidation(
            cited_indices=valid_indices,
            invalid_indices=invalid_indices,
            cited_sources=cited_sources,
            citation_status="invalid_citations",
            warning=(
                f"Answer referenced out-of-range citation(s): {invalid_fmt}. "
                "Those references were not verified and cannot be linked."
            ),
        )

    if not valid_indices:
        return annotated, CitationValidation(
            cited_indices=[],
            invalid_indices=[],
            cited_sources=[],
            citation_status="uncited",
            warning=(
                "Answer did not include inline citations to the retrieved sources. "
                "Verify claims carefully against the retrieved excerpts."
            ),
        )

    return annotated, CitationValidation(
        cited_indices=valid_indices,
        invalid_indices=[],
        cited_sources=cited_sources,
        citation_status="cited",
        warning=None,
    )
