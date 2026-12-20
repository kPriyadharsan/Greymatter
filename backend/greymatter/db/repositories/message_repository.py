"""Repository for persistent conversation messages and validated citations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from greymatter.db.models.message import MessageRecord


def _utcnow() -> datetime:
    return datetime.now(UTC)


class MessageRepository:
    """Async repository for the `messages` table."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_message(
        self,
        *,
        conversation_id: uuid.UUID,
        role: str,
        content: str,
        status: str = "complete",
        citations: list[dict[str, Any]] | None = None,
        model: str | None = None,
        citation_status: str | None = None,
        citation_warning: str | None = None,
        latency_ms: int | None = None,
    ) -> MessageRecord:
        max_seq = await self._session.scalar(
            select(func.max(MessageRecord.sequence)).where(
                MessageRecord.conversation_id == conversation_id
            )
        )
        next_seq = int(max_seq or 0) + 1
        record = MessageRecord(
            id=uuid.uuid4(),
            conversation_id=conversation_id,
            sequence=next_seq,
            role=role,
            content=content,
            status=status,
            citations=list(citations or []),
            model=model,
            citation_status=citation_status,
            citation_warning=citation_warning,
            latency_ms=latency_ms,
            created_at=_utcnow(),
        )
        self._session.add(record)
        await self._session.commit()
        await self._session.refresh(record)
        return record

    async def list_by_conversation(self, conversation_id: uuid.UUID) -> list[MessageRecord]:
        stmt = (
            select(MessageRecord)
            .where(MessageRecord.conversation_id == conversation_id)
            .order_by(MessageRecord.sequence.asc())
        )
        return list((await self._session.execute(stmt)).scalars().all())
