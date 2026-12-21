"""Repository for persistent conversations with mandatory owner scoping."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from greymatter.db.models.conversation import ConversationRecord

DEFAULT_TITLE = "New conversation"


def _utcnow() -> datetime:
    return datetime.now(UTC)


def derive_title_from_question(question: str, max_len: int = 72) -> str:
    """Create a deterministic conversation title without calling an LLM."""
    cleaned = " ".join(question.strip().split())
    if not cleaned:
        return DEFAULT_TITLE
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


class ConversationRepository:
    """Async repository for the `conversations` table scoped strictly by ``user_id``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        title: str | None = None,
    ) -> ConversationRecord:
        now = _utcnow()
        record = ConversationRecord(
            id=uuid.uuid4(),
            user_id=user_id,
            title=(title.strip() if title and title.strip() else DEFAULT_TITLE)[:200],
            created_at=now,
            updated_at=now,
        )
        self._session.add(record)
        await self._session.commit()
        await self._session.refresh(record)
        return record

    async def get(
        self,
        conversation_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
    ) -> ConversationRecord | None:
        stmt = select(ConversationRecord).where(
            ConversationRecord.id == conversation_id,
            ConversationRecord.user_id == user_id,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_conversations(
        self,
        *,
        user_id: uuid.UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ConversationRecord], int]:
        total = int(
            await self._session.scalar(
                select(func.count())
                .select_from(ConversationRecord)
                .where(ConversationRecord.user_id == user_id)
            )
            or 0
        )
        stmt = (
            select(ConversationRecord)
            .where(ConversationRecord.user_id == user_id)
            .order_by(ConversationRecord.updated_at.desc())
            .offset(offset)
            .limit(limit)
        )
        items = list((await self._session.execute(stmt)).scalars().all())
        return items, total

    async def touch(
        self,
        conversation_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        title_candidate: str | None = None,
    ) -> None:
        record = await self.get(conversation_id, user_id=user_id)
        if record is None:
            return
        if title_candidate and record.title == DEFAULT_TITLE:
            record.title = derive_title_from_question(title_candidate)
        record.updated_at = _utcnow()
        await self._session.commit()

    async def rename(
        self,
        conversation_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        title: str,
    ) -> ConversationRecord | None:
        record = await self.get(conversation_id, user_id=user_id)
        if record is None:
            return None
        cleaned = " ".join(title.strip().split())
        if not cleaned:
            raise ValueError("Conversation title must not be empty.")
        record.title = cleaned[:200]
        record.updated_at = _utcnow()
        await self._session.commit()
        await self._session.refresh(record)
        return record

    async def delete(self, conversation_id: uuid.UUID, *, user_id: uuid.UUID) -> bool:
        record = await self.get(conversation_id, user_id=user_id)
        if record is None:
            return False
        await self._session.delete(record)
        await self._session.commit()
        return True

    async def count_legacy_unowned(self) -> int:
        return int(
            await self._session.scalar(
                select(func.count())
                .select_from(ConversationRecord)
                .where(ConversationRecord.user_id.is_(None))
            )
            or 0
        )

    async def claim_legacy_conversations(self, user_id: uuid.UUID) -> int:
        stmt = select(ConversationRecord).where(ConversationRecord.user_id.is_(None))
        rows = (await self._session.execute(stmt)).scalars().all()
        now = _utcnow()
        for conv in rows:
            conv.user_id = user_id
            conv.updated_at = now
        if rows:
            await self._session.commit()
        return len(rows)
