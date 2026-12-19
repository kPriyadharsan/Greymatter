"""Reusable deterministic test doubles shared across unit & API tests."""

from __future__ import annotations

import hashlib
import json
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


class _FakeSchema:
    def __init__(self) -> None:
        self.fields: list[dict[str, Any]] = []

    def add_field(self, field_name: str, datatype: Any, **kwargs: Any) -> None:
        params: dict[str, Any] = {}
        if "dim" in kwargs:
            params["dim"] = kwargs["dim"]
        self.fields.append({"name": field_name, "type": datatype, "params": params})


class _FakeIndexParams:
    def __init__(self) -> None:
        self.indexes: list[dict[str, Any]] = []

    def add_index(self, **kwargs: Any) -> None:
        self.indexes.append(kwargs)


class FakeMilvusClient:
    """In-memory fake matching the pymilvus.MilvusClient API used by MilvusStore."""

    def __init__(self) -> None:
        self.collections: dict[str, dict[str, Any]] = {}
        self.rows: dict[str, dict[str, dict[str, Any]]] = {}
        self.closed = False

    def has_collection(self, collection_name: str) -> bool:
        return collection_name in self.collections

    def create_schema(
        self,
        auto_id: bool = False,
        enable_dynamic_field: bool = True,
    ) -> _FakeSchema:
        return _FakeSchema()

    def prepare_index_params(self) -> _FakeIndexParams:
        return _FakeIndexParams()

    def create_collection(
        self,
        collection_name: str,
        schema: _FakeSchema,
        index_params: _FakeIndexParams,
    ) -> None:
        self.collections[collection_name] = {
            "fields": schema.fields,
            "indexes": index_params.indexes,
        }
        self.rows[collection_name] = {}

    def describe_collection(self, collection_name: str) -> dict[str, Any]:
        return self.collections[collection_name]

    def upsert(self, collection_name: str, data: list[dict[str, Any]]) -> None:
        bucket = self.rows[collection_name]
        for row in data:
            bucket[row["id"]] = dict(row)

    def get_collection_stats(self, collection_name: str) -> dict[str, int]:
        return {"row_count": len(self.rows.get(collection_name, {}))}

    def _matches(self, row: dict[str, Any], expr: str) -> bool:
        if not expr:
            return True
        if 'user_id == "' in expr:
            target_uid = expr.split('user_id == "', 1)[1].split('"', 1)[0]
            if row.get("user_id") != target_uid:
                return False
        if 'doc_id == "' in expr:
            target = expr.split('doc_id == "', 1)[1].split('"', 1)[0]
            if row.get("doc_id") != target:
                return False
        if "doc_id in [" in expr:
            raw_list = expr.split("doc_id in [", 1)[1].split("]", 1)[0]
            wanted_ids = set(json.loads(f"[{raw_list}]"))
            if row.get("doc_id") not in wanted_ids:
                return False
        if "json_contains_any(tags," in expr:
            raw = expr.split("json_contains_any(tags,", 1)[1].split(")", 1)[0].strip()
            wanted = set(json.loads(raw))
            if not (wanted & set(row.get("tags") or [])):
                return False
        return True

    def query(
        self,
        collection_name: str,
        filter: str = "",
        output_fields: list[str] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        matched = [
            row
            for row in self.rows.get(collection_name, {}).values()
            if self._matches(row, filter)
        ]
        return matched[:limit]

    def search(
        self,
        collection_name: str,
        data: list[list[float]],
        limit: int = 5,
        output_fields: list[str] | None = None,
        filter: str = "",
    ) -> list[list[dict[str, Any]]]:
        qvec = data[0]
        scored: list[dict[str, Any]] = []
        for row in self.rows.get(collection_name, {}).values():
            if not self._matches(row, filter):
                continue
            rvec = row["vector"]
            dot = sum(a * b for a, b in zip(qvec, rvec, strict=True))
            denom = math.sqrt(sum(a * a for a in qvec)) * math.sqrt(sum(b * b for b in rvec))
            cosine = dot / denom if denom > 0 else 0.0
            scored.append({"id": row["id"], "distance": cosine, "entity": row})
        scored.sort(key=lambda h: h["distance"], reverse=True)
        return [scored[:limit]]

    def delete(
        self,
        collection_name: str,
        ids: list[str] | None = None,
        filter: str = "",
    ) -> None:
        bucket = self.rows.get(collection_name, {})
        if ids is not None:
            for pid in ids:
                bucket.pop(pid, None)
            return
        to_delete = [pid for pid, row in bucket.items() if self._matches(row, filter)]
        for pid in to_delete:
            bucket.pop(pid, None)

    def close(self) -> None:
        self.closed = True
