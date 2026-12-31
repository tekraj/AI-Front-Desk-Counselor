"""ARI event WebSocket listener with automatic reconnect.

Subscribes with ``subscribeAll=true`` so every channel's lifecycle is seen,
including calls placed through the dialplan (inbound ring groups) rather
than only Stasis-controlled channels.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlencode, urlparse, urlunparse

import orjson
import websockets

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

EventHandler = Callable[[dict[str, Any]], Awaitable[None]]
ConnectHandler = Callable[[], Awaitable[None]]


class AriEventListener:
    def __init__(
        self,
        handler: EventHandler,
        on_connect: ConnectHandler | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.handler = handler
        self.on_connect = on_connect
        self.connected = False
        self._stop = asyncio.Event()

    def _ws_url(self) -> str:
        parsed = urlparse(self.settings.ari_url.rstrip("/") + "/events")
        scheme = "wss" if parsed.scheme == "https" else "ws"
        query = urlencode(
            {
                "app": self.settings.ari_app,
                "subscribeAll": "true",
                "api_key": f"{self.settings.ari_username}:"
                f"{self.settings.ari_password.get_secret_value()}",
            }
        )
        return urlunparse((scheme, parsed.netloc, parsed.path, "", query, ""))

    async def run(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            try:
                async with websockets.connect(
                    self._ws_url(), ping_interval=20, ping_timeout=20, max_size=2**22
                ) as ws:
                    self.connected = True
                    backoff = 1.0
                    logger.info("ari_connected", app=self.settings.ari_app)
                    if self.on_connect:
                        try:
                            await self.on_connect()
                        except Exception:
                            logger.exception("ari_on_connect_failed")
                    async for raw in ws:
                        try:
                            event = orjson.loads(raw)
                            await self.handler(event)
                        except Exception:
                            logger.exception("ari_event_handler_failed")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("ari_connection_lost", error=str(exc), retry_in=backoff)
            finally:
                self.connected = False
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop.wait(), timeout=backoff)
            backoff = min(backoff * 2, 30.0)

    def stop(self) -> None:
        self._stop.set()
