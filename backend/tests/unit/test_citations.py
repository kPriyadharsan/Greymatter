"""Unit tests for citation extraction, validation, and empty-retrieval grounding."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

from greymatter.core.config import Settings
from greymatter.rag import (
    RAGService,
    SourceCitation,
    extract_citation_indices,
    validate_citations,
)
from tests_helpers import DeterministicEmbeddings, FakeMilvusClient


def _sample_sources() -> list[SourceCitation]:
    return [
        SourceCitation(
            index=1,
            source_id="doc-a:0",
            doc_id="doc-a",
            filename="alpha.pdf",
            page=2,
            chunk_index=0,
            score=0.91,
            snippet="Alpha page 2 snippet.",
        ),
        SourceCitation(
            index=2,
            source_id="doc-b:3",
            doc_id="doc-b",
            filename="beta.md",
            page=None,
            chunk_index=3,
            score=0.77,
            snippet="Beta snippet.",
        ),
    ]


class _ScriptedChatModel(BaseChatModel):
    model: str = "scripted-model"
    reply: str
    call_count: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.call_count += 1
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.reply))])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        self.call_count += 1
        midpoint = max(1, len(self.reply) // 2)
        for piece in (self.reply[:midpoint], self.reply[midpoint:]):
            if piece:
                yield ChatGenerationChunk(message=AIMessageChunk(content=piece))


def test_extract_ignores_code_and_deduplicates() -> None:
    text = "See [2] and [1], repeat [2]. Ignore `items[0]` and ```\narr[99] = 1\n```."
    assert extract_citation_indices(text) == [2, 1]


def test_validate_valid_and_repeated_citations() -> None:
    sources = _sample_sources()
    annotated, validation = validate_citations("Fact A [2]. Fact B [1] and again [2].", sources)

    assert validation.citation_status == "cited"
    assert validation.cited_indices == [2, 1]
    assert validation.invalid_indices == []
    assert validation.warning is None
    assert [s.cited for s in annotated] == [True, True]
    assert validation.cited_sources[0].filename == "beta.md"
    assert validation.cited_sources[0].page is None
    assert validation.cited_sources[1].filename == "alpha.pdf"
    assert validation.cited_sources[1].page == 2


def test_validate_out_of_range_citations() -> None:
    sources = _sample_sources()
    annotated, validation = validate_citations("Claim [1] plus bogus [0] and [99].", sources)

    assert validation.citation_status == "invalid_citations"
    assert validation.cited_indices == [1]
    assert validation.invalid_indices == [0, 99]
    assert validation.warning is not None
    assert "[0]" in validation.warning and "[99]" in validation.warning
    assert [s.cited for s in annotated] == [True, False]


def test_validate_uncited_answer() -> None:
    sources = _sample_sources()
    annotated, validation = validate_citations("General answer with no references.", sources)

    assert validation.citation_status == "uncited"
    assert validation.cited_indices == []
    assert validation.invalid_indices == []
    assert validation.warning is not None
    assert all(not s.cited for s in annotated)


def test_validate_no_sources() -> None:
    annotated, validation = validate_citations("No relevant documents found.", [])
    assert annotated == []
    assert validation.citation_status == "no_sources"
    assert validation.warning is None

    _, bogus = validate_citations("Invented reference [1].", [])
    assert bogus.citation_status == "invalid_citations"
    assert bogus.invalid_indices == [1]


def test_empty_retrieval_skips_llm(test_settings: Settings) -> None:
    llm = _ScriptedChatModel(reply="Should never be called [1].")
    rag = RAGService(
        test_settings,
        milvus_client=FakeMilvusClient(),
        embeddings=DeterministicEmbeddings(test_settings.gemini_embedding_dim),
        chat_model=llm,
    )
    try:
        result = rag.query("Anything in empty store?", user_id="u-1")
        assert result.citation_status == "no_sources"
        assert result.sources == []
        assert result.cited_indices == []
        assert llm.call_count == 0

        events = list(rag.stream_query("Anything in empty store?", user_id="u-1"))
        assert events[0] == ("sources", [])
        assert events[-1][0] == "done"
        assert events[-1][1]["citation_status"] == "no_sources"
        assert llm.call_count == 0
    finally:
        rag.close()


def test_stream_done_validates_citations(test_settings: Settings) -> None:
    llm = _ScriptedChatModel(reply="Answer backed by [1] and hallucinated [9].")
    rag = RAGService(
        test_settings,
        milvus_client=FakeMilvusClient(),
        embeddings=DeterministicEmbeddings(test_settings.gemini_embedding_dim),
        chat_model=llm,
    )
    try:
        rag.ingest_bytes(b"Verified evidence text.", filename="proof.txt", user_id="u-1")
        events = list(rag.stream_query("What is the evidence?", user_id="u-1", top_k=2))
        sources_event = dict(events)["sources"]
        done_event = dict(events)["done"]

        assert len(sources_event) == 1
        assert sources_event[0]["source_id"]
        assert done_event["cited_indices"] == [1]
        assert done_event["invalid_citation_indices"] == [9]
        assert done_event["citation_status"] == "invalid_citations"
        assert done_event["citation_warning"] is not None
    finally:
        rag.close()
