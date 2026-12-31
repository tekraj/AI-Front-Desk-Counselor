"""FastAPI application factory for the FrontDesk API Gateway."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import dispose_engine, get_sessionmaker
from app.core.exceptions import register_exception_handlers
from app.core.leader import run_as_leader
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.core.redis import close_redis
from app.integrations.asterisk.ari import close_ari
from app.integrations.asterisk.events import AriEventListener
from app.integrations.centrifugo import close_centrifugo
from app.integrations.speech_client import close_speech_client
from app.realtime.relay import RealtimeRelay
from app.services.telephony.ari_events import CallEventProcessor
from app.services.users import UserService

logger = get_logger(__name__)


async def _bootstrap_admin() -> None:
    s = get_settings()
    if not (s.first_admin_email and s.first_admin_password):
        return
    try:
        async with get_sessionmaker()() as session:
            created = await UserService(session).ensure_bootstrap_admin(
                s.first_admin_email, s.first_admin_password.get_secret_value(), s.first_admin_name
            )
            if created:
                logger.info("bootstrap_admin_created", email=s.first_admin_email)
    except Exception:
        logger.exception("bootstrap_admin_failed")


async def _ari_worker() -> None:
    processor = CallEventProcessor(get_sessionmaker())
    listener = AriEventListener(processor.handle, on_connect=processor.on_connect)
    try:
        await listener.run()
    finally:
        listener.stop()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    logger.info("startup", version=__version__, environment=settings.environment)

    await _bootstrap_admin()

    tasks: list[asyncio.Task[None]] = []
    stop = asyncio.Event()
    if settings.realtime_relay_enabled and settings.environment != "test":
        relay = RealtimeRelay()
        tasks.append(asyncio.create_task(relay.run(), name="realtime-relay"))
    if settings.telephony_enabled and settings.environment != "test":
        tasks.append(
            asyncio.create_task(
                run_as_leader("ari-listener", _ari_worker, stop=stop), name="ari-listener"
            )
        )
    try:
        yield
    finally:
        stop.set()
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        await close_ari()
        await close_centrifugo()
        await close_speech_client()
        await close_redis()
        await dispose_engine()
        logger.info("shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Single entry point for the FrontDesk platform: authentication & RBAC, "
            "users, documents, live chat, telephony, speech and real-time coordination."
        ),
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(
            set(settings.cors_origins) | set(settings.public_chat_allowed_origins)
        ),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Visitor-Token"],
        expose_headers=[
            "X-Request-ID",
            "Retry-After",
            "Content-Disposition",
            "X-Speech-Provider",
            "X-Speech-Voice",
        ],
        max_age=600,
    )
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
