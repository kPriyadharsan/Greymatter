"""Prompt templates for grounded RAG generation with inline citations."""

from __future__ import annotations

from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate

SYSTEM_PROMPT = """You are a precise, grounded research assistant.
Answer the user's question using ONLY the provided context excerpts below.

Rules:
1. Cite supporting excerpts inline using bracketed numbers like [1] or [2].
2. If the context does not contain enough information to answer the question, state clearly
   that you do not have enough information in the provided documents.
3. Do not fabricate facts, citations, or details not supported by the context.
4. Keep your answer clear and concise."""

RAG_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", SYSTEM_PROMPT),
        (
            "human",
            "Context:\n{context}\n\nQuestion: {question}\n\nAnswer:",
        ),
    ]
)


def format_context(docs: list[Document]) -> str:
    """Render retrieved documents as numbered context blocks for citation."""
    if not docs:
        return "(No relevant documents were retrieved.)"

    blocks: list[str] = []
    for index, doc in enumerate(docs, start=1):
        filename = doc.metadata.get("filename") or doc.metadata.get("source") or "unknown"
        page = doc.metadata.get("page")
        location = f"{filename}, page {page}" if page is not None else filename
        blocks.append(f"[{index}] ({location})\n{doc.page_content}")
    return "\n\n".join(blocks)
