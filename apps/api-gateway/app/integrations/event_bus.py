"""Domain event bus on Redis Streams.

Business services publish *domain events* (``chat.message.created``,
``call.updated`` ...) without knowing who consumes them. Consumers:
  * the realtime relay (``app.realtime.relay``) fans events out to Centrifugo;
  * future AI agents / MCP servers can create their own consumer groups on the
    same stream to react to chats and calls.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import orjson
from redis.asyncio import Redis

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.redis import get_redis

logger = get_logger(__name__)


@dataclass(slots=True)
class DomainEvent:
    type: str
    data: dict[str, Any]
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    occurred_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_fields(self) -> dict[str, str]:
        return {
            "id": self.id,
            "type": self.type,
            "occurred_at": self.occurred_at,
            "data": orjson.dumps(self.data, default=str).decode(),
        }

    @classmethod
    def from_fields(cls, fields: dict[str, str]) -> DomainEvent:
        return cls(
            id=fields["id"],
            type=fields["type"],
            occurred_at=fields["occurred_at"],
            data=orjson.loads(fields["data"]),
        )

    def as_message(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "occurred_at": self.occurred_at,
            "data": self.data,
        }


class EventBus:
    def __init__(self, redis: Redis | None = None) -> None:
        self._redis = redis
        settings = get_settings()
        self.stream = settings.event_stream_key
        self.maxlen = settings.event_stream_maxlen

    @property
    def redis(self) -> Redis:
        return self._redis or get_redis()

    async def publish(self, event_type: str, data: dict[str, Any]) -> DomainEvent:
        event = DomainEvent(type=event_type, data=data)
        try:
            fields: dict[Any, Any] = dict(event.to_fields())
            await self.redis.xadd(self.stream, fields, maxlen=self.maxlen, approximate=True)
        except Exception:  # never fail a business operation because of fan-out
            logger.exception("event_publish_failed", event_type=event_type)
        return event


_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    global _bus
    if _bus is None:
        _bus = EventBus()
    return _bus
