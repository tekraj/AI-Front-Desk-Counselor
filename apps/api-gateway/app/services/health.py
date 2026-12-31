"""Dependency health checks (DB, Redis, Centrifugo, PBX, speech)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable

from sqlalchemy import text

from app import __version__
from app.core.config import get_settings
from app.core.database import get_engine
from app.core.redis import get_redis
from app.integrations.asterisk.ari import get_ari
from app.integrations.centrifugo import get_centrifugo
from app.integrations.speech_client import get_speech_client
from app.schemas.misc import HealthReport, ServiceHealth


async def _timed(
    name: str, check: Callable[[], Awaitable[object]], critical: bool = True
) -> ServiceHealth:
    start = time.perf_counter()
    try:
        result = await asyncio.wait_for(check(), timeout=3.0)
        latency = round((time.perf_counter() - start) * 1000, 1)
        if result is False:
            return ServiceHealth(name=name, status="down", latency_ms=latency)
        detail = result if isinstance(result, str) else None
        return ServiceHealth(name=name, status="up", latency_ms=latency, detail=detail)
    except Exception as exc:
        return ServiceHealth(
            name=name,
            status="down" if critical else "degraded",
            detail=str(exc)[:200] or type(exc).__name__,
        )


async def check_database() -> bool:
    async with get_engine().connect() as conn:
        await conn.execute(text("SELECT 1"))
    return True


async def check_redis() -> bool:
    return bool(await get_redis().ping())


async def check_speech() -> str:
    data = await get_speech_client().health()
    return ", ".join(f"{k}={v}" for k, v in (data.get("providers") or {}).items()) or "ok"


async def readiness() -> list[ServiceHealth]:
    return list(
        await asyncio.gather(_timed("database", check_database), _timed("redis", check_redis))
    )


async def full_report() -> HealthReport:
    settings = get_settings()
    checks = [
        _timed("database", check_database),
        _timed("redis", check_redis),
        _timed("centrifugo", get_centrifugo().ping),
        _timed("speech", check_speech, critical=False),
    ]
    if settings.telephony_enabled:
        checks.append(_timed("pbx", get_ari().ping))
    services = list(await asyncio.gather(*checks))
    if not settings.telephony_enabled:
        services.append(ServiceHealth(name="pbx", status="disabled"))
    critical_down = any(s.status == "down" and s.name in {"database", "redis"} for s in services)
    any_down = any(s.status in {"down", "degraded"} for s in services)
    return HealthReport(
        status="down" if critical_down else "degraded" if any_down else "ok",
        version=__version__,
        environment=settings.environment,
        services=services,
    )
