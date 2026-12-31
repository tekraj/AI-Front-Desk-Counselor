"""Aggregated operational metrics for the dashboard."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta

from frontdesk_db.enums import CallDirection, CallStatus, UserStatus
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.call import CallRepository
from app.repositories.chat import ChatSessionRepository
from app.repositories.document import DocumentRepository
from app.repositories.user import UserRepository
from app.schemas.misc import DashboardSummary, TimeSeriesPoint
from app.services.telephony.calls import to_read


class DashboardService:
    def __init__(self, session: AsyncSession) -> None:
        self.users = UserRepository(session)
        self.documents = DocumentRepository(session)
        self.calls = CallRepository(session)
        self.chats = ChatSessionRepository(session)

    async def summary(self, days: int = 7) -> DashboardSummary:
        now = datetime.now(UTC)
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start = today - timedelta(days=days - 1)

        doc_total, doc_size, _, _ = await self.documents.stats()
        series: dict[str, TimeSeriesPoint] = {}
        for i in range(days):
            day = (start + timedelta(days=i)).date().isoformat()
            series[day] = TimeSeriesPoint(date=day)
        today_total = today_missed = 0
        counts: dict[str, int] = defaultdict(int)
        for started_at, direction, status in await self.calls.list_since(start):
            if started_at.tzinfo is None:
                started_at = started_at.replace(tzinfo=UTC)
            day = started_at.date().isoformat()
            point = series.get(day)
            if point is None:
                continue
            if status == CallStatus.MISSED:
                point.missed += 1
            if direction == CallDirection.INBOUND:
                point.inbound += 1
            elif direction == CallDirection.OUTBOUND:
                point.outbound += 1
            if started_at >= today:
                today_total += 1
                today_missed += status == CallStatus.MISSED
            counts[status] += 1

        chat_counts = await self.chats.count_by_status()
        return DashboardSummary(
            users_total=await self.users.count(),
            users_active=await self.users.count(UserStatus.ACTIVE),
            users_by_role=await self.users.count_by_role(),
            documents_total=doc_total,
            documents_size_bytes=doc_size,
            documents_recent=await self.documents.count_since(now - timedelta(days=7)),
            calls_active=await self.calls.count_by_status([CallStatus.IN_PROGRESS]),
            calls_ringing=await self.calls.count_by_status(
                [CallStatus.RINGING, CallStatus.INITIATED]
            ),
            calls_today=today_total,
            calls_missed_today=today_missed,
            calls_series=list(series.values()),
            chats_waiting=chat_counts.get("waiting", 0),
            chats_active=chat_counts.get("active", 0),
            recent_calls=[
                to_read(c).model_dump(mode="json") for c in await self.calls.list_recent(8)
            ],
            generated_at=now,
        )
