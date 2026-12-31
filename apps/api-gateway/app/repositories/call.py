from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from frontdesk_db.enums import (
    ACTIVE_CALL_STATUSES,
    CallDirection,
    CallStatus,
    HandledBy,
)
from frontdesk_db.models import Call, CallTranscriptSegment
from sqlalchemy import func, or_, select

from app.repositories.base import BaseRepository


class CallRepository(BaseRepository[Call]):
    model = Call

    async def get_by_channel(self, channel_id: str) -> Call | None:
        stmt = select(Call).where(
            or_(Call.channel_id == channel_id, Call.peer_channel_id == channel_id)
        )
        return (await self.session.execute(stmt.limit(1))).unique().scalar_one_or_none()

    async def search(
        self,
        *,
        direction: CallDirection | None,
        status: CallStatus | None,
        handled_by: HandledBy | None,
        search: str | None,
        user_id: uuid.UUID | None,
        date_from: datetime | None,
        date_to: datetime | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[Call], int]:
        stmt = select(Call)
        if direction:
            stmt = stmt.where(Call.direction == direction)
        if status:
            stmt = stmt.where(Call.status == status)
        if handled_by:
            stmt = stmt.where(Call.handled_by == handled_by)
        if user_id:
            stmt = stmt.where(or_(Call.initiated_by_id == user_id, Call.answered_by_id == user_id))
        if search:
            like = f"%{search.lower()}%"
            stmt = stmt.where(
                or_(
                    Call.caller_number.like(like),
                    Call.callee_number.like(like),
                    func.lower(func.coalesce(Call.caller_name, "")).like(like),
                )
            )
        if date_from:
            stmt = stmt.where(Call.started_at >= date_from)
        if date_to:
            stmt = stmt.where(Call.started_at <= date_to)
        stmt = stmt.order_by(Call.started_at.desc())
        return await self.paginate(stmt, offset=offset, limit=limit)

    async def list_active(self, handled_by: HandledBy | None = None) -> list[Call]:
        stmt = select(Call).where(Call.status.in_(ACTIVE_CALL_STATUSES))
        if handled_by:
            stmt = stmt.where(Call.handled_by == handled_by)
        stmt = stmt.order_by(Call.started_at.desc())
        return list((await self.session.execute(stmt)).unique().scalars())

    async def list_recent(self, limit: int = 10) -> list[Call]:
        stmt = select(Call).order_by(Call.started_at.desc()).limit(limit)
        return list((await self.session.execute(stmt)).unique().scalars())

    async def list_since(self, since: datetime) -> list[tuple[datetime, str, str]]:
        stmt = select(Call.started_at, Call.direction, Call.status).where(Call.started_at >= since)
        return [(a, str(b), str(c)) for a, b, c in (await self.session.execute(stmt)).all()]

    async def count_by_status(self, statuses: Sequence[CallStatus]) -> int:
        stmt = select(func.count()).select_from(Call).where(Call.status.in_(statuses))
        return int((await self.session.execute(stmt)).scalar_one())

    async def avg_duration_since(self, since: datetime) -> float | None:
        stmt = select(func.avg(Call.duration_seconds)).where(
            Call.started_at >= since, Call.duration_seconds.is_not(None)
        )
        value = (await self.session.execute(stmt)).scalar_one()
        return float(value) if value is not None else None


class TranscriptRepository(BaseRepository[CallTranscriptSegment]):
    model = CallTranscriptSegment

    async def list_for_call(
        self, call_id: uuid.UUID, limit: int = 500
    ) -> list[CallTranscriptSegment]:
        stmt = (
            select(CallTranscriptSegment)
            .where(
                CallTranscriptSegment.call_id == call_id, CallTranscriptSegment.is_final.is_(True)
            )
            .order_by(CallTranscriptSegment.created_at.asc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars())
