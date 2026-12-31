"""Standalone realtime relay: ``uv run python -m app.workers.realtime_relay``.

Use when running the relay separately from the API (set
REALTIME_RELAY_ENABLED=false on the API containers)."""

from __future__ import annotations

import asyncio

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.redis import close_redis
from app.integrations.centrifugo import close_centrifugo
from app.realtime.relay import RealtimeRelay


async def main() -> None:
    s = get_settings()
    configure_logging(s.log_level, s.log_json)
    try:
        await RealtimeRelay().run()
    finally:
        await close_centrifugo()
        await close_redis()


if __name__ == "__main__":
    asyncio.run(main())
