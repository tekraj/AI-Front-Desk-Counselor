"""Centrifugo server API client and token issuing.

Clients never publish directly: all publications go through the gateway
(server-side ``broadcast``). Every subscription requires a gateway-issued
subscription token, so channel access follows RBAC.
"""

from __future__ import annotations

import time
from typing import Any

import httpx
import jwt

from app.core.config import Settings, get_settings
from app.core.exceptions import UpstreamError
from app.core.logging import get_logger

logger = get_logger(__name__)


class CentrifugoClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = httpx.AsyncClient(
            base_url=self.settings.centrifugo_api_url.rstrip("/"),
            headers={"X-API-Key": self.settings.centrifugo_api_key.get_secret_value()},
            timeout=httpx.Timeout(5.0),
        )

    async def _call(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            resp = await self._client.post(f"/{method}", json=payload)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise UpstreamError(f"Centrifugo {method} failed: {exc}") from exc
        body = resp.json()
        if body.get("error"):
            raise UpstreamError(f"Centrifugo {method} error: {body['error']}")
        return body.get("result", {})

    async def publish(self, channel: str, data: dict[str, Any]) -> None:
        await self._call("publish", {"channel": channel, "data": data})

    async def broadcast(self, channels: list[str], data: dict[str, Any]) -> None:
        if channels:
            await self._call("broadcast", {"channels": channels, "data": data})

    async def presence_stats(self, channel: str) -> dict[str, Any]:
        return await self._call("presence_stats", {"channel": channel})

    async def disconnect_user(self, user_id: str) -> None:
        await self._call("disconnect", {"user": user_id})

    async def ping(self) -> bool:
        try:
            await self._call("info", {})
            return True
        except UpstreamError:
            return False

    async def close(self) -> None:
        await self._client.aclose()

    # ------------------------------------------------------------------ tokens
    def _sign(self, claims: dict[str, Any]) -> str:
        return jwt.encode(
            claims, self.settings.centrifugo_token_hmac_secret.get_secret_value(), "HS256"
        )

    def connection_token(self, user_id: str, info: dict[str, Any] | None = None) -> str:
        now = int(time.time())
        claims: dict[str, Any] = {
            "sub": user_id,
            "iat": now,
            "exp": now + self.settings.realtime_token_ttl_seconds,
        }
        if info:
            claims["info"] = info
        return self._sign(claims)

    def subscription_token(self, user_id: str, channel: str) -> str:
        now = int(time.time())
        return self._sign(
            {
                "sub": user_id,
                "channel": channel,
                "iat": now,
                "exp": now + self.settings.realtime_token_ttl_seconds,
            }
        )


_client: CentrifugoClient | None = None


def get_centrifugo() -> CentrifugoClient:
    global _client
    if _client is None:
        _client = CentrifugoClient()
    return _client


async def close_centrifugo() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
