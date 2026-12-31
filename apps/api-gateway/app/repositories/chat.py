from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from frontdesk_db.enums import ChatStatus
from frontdesk_db.models import ChatMessage, ChatSession
from sqlalchemy import func, or_, select

from app.repositories.base import BaseRepository


class ChatSessionRepository(BaseRepository[ChatSession]):
    model = ChatSession

    async def search(
        self,
        *,
        status: ChatStatus | None,
        assigned_to_id: uuid.UUID | None,
        unassigned: bool,
        search: str | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[ChatSession], int]:
        stmt = select(ChatSession)
        if status:
            stmt = stmt.where(ChatSession.status == status)
        if assigned_to_id:
            stmt = stmt.where(ChatSession.assigned_to_id == assigned_to_id)
        if unassigned:
            stmt = stmt.where(ChatSession.assigned_to_id.is_(None))
        if search:
            like = f"%{search.lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(func.coalesce(ChatSession.visitor_name, "")).like(like),
                    func.lower(func.coalesce(ChatSession.visitor_email, "")).like(like),
                    func.lower(func.coalesce(ChatSession.last_message_preview, "")).like(like),
                )
            )
        stmt = stmt.order_by(ChatSession.last_message_at.desc())
        return await self.paginate(stmt, offset=offset, limit=limit)

    async def count_by_status(self) -> dict[str, int]:
        rows = await self.session.execute(
            select(ChatSession.status, func.count()).group_by(ChatSession.status)
        )
        return {str(getattr(s, "value", s)): int(c) for s, c in rows.all()}

    async def count_closed_since(self, since: datetime) -> int:
        stmt = (
            select(func.count())
            .select_from(ChatSession)
            .where(ChatSession.status == ChatStatus.CLOSED, ChatSession.closed_at >= since)
        )
        return int((await self.session.execute(stmt)).scalar_one())

    async def count_assigned(self, user_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(ChatSession)
            .where(ChatSession.assigned_to_id == user_id, ChatSession.status == ChatStatus.ACTIVE)
        )
        return int((await self.session.execute(stmt)).scalar_one())


class ChatMessageRepository(BaseRepository[ChatMessage]):
    model = ChatMessage

    async def list_for_session(
        self, session_id: uuid.UUID, *, before: datetime | None, limit: int
    ) -> list[ChatMessage]:
        stmt = select(ChatMessage).where(ChatMessage.session_id == session_id)
        if before:
            stmt = stmt.where(ChatMessage.created_at < before)
        stmt = stmt.order_by(ChatMessage.created_at.desc()).limit(limit)
        rows = list((await self.session.execute(stmt)).scalars())
        rows.reverse()
        return rows
