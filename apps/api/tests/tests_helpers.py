"""Reusable deterministic test doubles shared across unit & API tests."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterator
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

TEST_EMBEDDING_DIM = 16


class DeterministicEmbeddings(Embeddings):
    """Hash-based normalized vector embeddings for offline tests."""

    def __init__(self, dim: int = TEST_EMBEDDING_DIM) -> None:
        self.dim = dim

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = [t.lower().strip(".,!?;:") for t in text.split() if t.strip()]
        if not tokens:
            vec[0] = 1.0
            return vec
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = digest[0] % self.dim
            sign = 1.0 if digest[1] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm > 0 else [1.0] + [0.0] * (self.dim - 1)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class FakeChatModel(BaseChatModel):
    """Deterministic chat model supporting both invoke() and stream()."""

    model: str = "fake-gemini-model"
    canned_answer: str = "Grounded answer citing source [1]."

    @property
    def _llm_type(self) -> str:
        return "fake-chat"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        msg = AIMessage(
            content=self.canned_answer,
            usage_metadata={"input_tokens": 42, "output_tokens": 8, "total_tokens": 50},
        )
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        words = self.canned_answer.split(" ")
        for i, word in enumerate(words):
            piece = word if i == 0 else f" {word}"
            is_last = i == len(words) - 1
            chunk = AIMessageChunk(
                content=piece,
                usage_metadata=(
                    {"input_tokens": 42, "output_tokens": 8, "total_tokens": 50}
                    if is_last
                    else None
                ),
            )
            yield ChatGenerationChunk(message=chunk)
