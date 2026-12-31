"""Redis Streams -> Centrifugo relay.

Uses a consumer group so several gateway replicas share the work and every
event is delivered at least once. Unacknowledged events (e.g. Centrifugo was
down) are reclaimed and retried.

Runs embedded in the gateway (REALTIME_RELAY_ENABLED=true) or standalone:
    uv run python -m app.workers.realtime_relay
"""

from __future__ import annotations

import asyncio
import os
import socket
from typing import cast

from redis.asyncio import Redis
from redis.exceptions import ResponseError

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.redis import get_redis
from app.integrations.centrifugo import CentrifugoClient, get_centrifugo
from app.integrations.event_bus import DomainEvent
from app.realtime.routing import channels_for

logger = get_logger(__name__)


class RealtimeRelay:
    def __init__(
        self, redis: Redis | None = None, centrifugo: CentrifugoClient | None = None
    ) -> None:
        settings = get_settings()
        self.redis = redis or get_redis()
        self.centrifugo = centrifugo or get_centrifugo()
        self.stream = settings.event_stream_key
        self.group = settings.realtime_relay_group
        self.consumer = f"{socket.gethostname()}-{os.getpid()}"
        self._stop = asyncio.Event()

    async def ensure_group(self) -> None:
        try:
            await self.redis.xgroup_create(self.stream, self.group, id="$", mkstream=True)
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def handle(self, message_id: str, fields: dict[str, str]) -> None:
        try:
            event = DomainEvent.from_fields(fields)
        except (KeyError, ValueError):
            logger.warning("relay_bad_event", message_id=message_id)
            await self.redis.xack(self.stream, self.group, message_id)
            return
        targets = channels_for(event)
        if targets:
            await self.centrifugo.broadcast(targets, event.as_message())
        await self.redis.xack(self.stream, self.group, message_id)

    async def _reclaim(self) -> None:
        _, messages, *_ = await self.redis.xautoclaim(
            self.stream, self.group, self.consumer, min_idle_time=30_000, count=100
        )
        for message_id, fields in messages:
            if fields:
                await self.handle(message_id, fields)

    async def run(self) -> None:
        await self.ensure_group()
        logger.info("realtime_relay_started", consumer=self.consumer)
        last_reclaim = 0.0
        loop = asyncio.get_running_loop()
        while not self._stop.is_set():
            try:
                if loop.time() - last_reclaim > 30:
                    await self._reclaim()
                    last_reclaim = loop.time()
                response = cast(
                    "list[tuple[str, list[tuple[str, dict[str, str]]]]] | None",
                    await self.redis.xreadgroup(
                        self.group, self.consumer, {self.stream: ">"}, count=100, block=5000
                    ),
                )
                for _stream, messages in response or []:
                    for message_id, fields in messages:
                        await self.handle(message_id, fields)
            except asyncio.CancelledError:
                raise
            except ResponseError as exc:
                if "NOGROUP" in str(exc):
                    await self.ensure_group()
                    continue
                logger.warning("realtime_relay_error", error=str(exc))
                await asyncio.sleep(2)
            except Exception as exc:
                logger.warning("realtime_relay_error", error=str(exc))
                await asyncio.sleep(2)

    def stop(self) -> None:
        self._stop.set()
