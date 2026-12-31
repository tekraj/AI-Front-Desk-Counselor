"""Fixed-window rate limiting backed by Redis."""

from __future__ import annotations

from app.core.exceptions import RateLimitedError
from app.core.redis import get_redis


async def enforce_rate_limit(bucket: str, limit: int, window_seconds: int) -> None:
    """Raise RateLimitedError if ``bucket`` exceeded ``limit`` hits in the window."""
    redis = get_redis()
    key = f"rl:{bucket}"
    async with redis.pipeline(transaction=True) as pipe:
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)
        count, _ = await pipe.execute()
    if int(count) > limit:
        ttl = await redis.ttl(key)
        raise RateLimitedError(
            "Too many requests, please slow down",
            headers={"Retry-After": str(max(ttl, 1))},
        )
