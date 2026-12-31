"""Redis-based leader lock so singleton background work (e.g. the ARI event
listener) runs on exactly one gateway replica."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections.abc import Callable, Coroutine
from typing import Any

from app.core.logging import get_logger
from app.core.redis import get_redis

logger = get_logger(__name__)

_RENEW = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('pexpire', KEYS[1], ARGV[2])
end
return 0
"""


async def run_as_leader(
    name: str,
    work: Callable[[], Coroutine[Any, Any, None]],
    *,
    ttl_ms: int = 15_000,
    stop: asyncio.Event | None = None,
) -> None:
    """Repeatedly try to acquire ``name``; run ``work`` while holding it."""
    redis = get_redis()
    key = f"fd:leader:{name}"
    token = uuid.uuid4().hex
    stop = stop or asyncio.Event()
    while not stop.is_set():
        try:
            acquired = await redis.set(key, token, nx=True, px=ttl_ms)
        except Exception as exc:
            logger.warning("leader_redis_error", name=name, error=str(exc))
            acquired = False
        if not acquired:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=ttl_ms / 3000)
            continue

        logger.info("leader_acquired", name=name)
        task = asyncio.create_task(work())
        try:
            while not task.done() and not stop.is_set():
                await asyncio.sleep(ttl_ms / 3000)
                renewed = await redis.eval(_RENEW, 1, key, token, ttl_ms)
                if not renewed:
                    logger.warning("leader_lost", name=name)
                    break
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
            with contextlib.suppress(Exception):
                if await redis.get(key) == token:
                    await redis.delete(key)
