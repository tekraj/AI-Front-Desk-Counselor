"""Asterisk REST Interface (ARI) client: call control and push configuration."""

from __future__ import annotations

import contextlib
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError, ServiceUnavailableError, UpstreamError
from app.core.logging import get_logger

logger = get_logger(__name__)


class AriClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = httpx.AsyncClient(
            base_url=self.settings.ari_url.rstrip("/"),
            auth=(self.settings.ari_username, self.settings.ari_password.get_secret_value()),
            timeout=httpx.Timeout(10.0, connect=3.0),
        )

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            resp = await self._client.request(method, path, **kwargs)
        except httpx.TransportError as exc:
            raise ServiceUnavailableError("PBX (Asterisk ARI) is not reachable") from exc
        if resp.status_code == 404:
            raise NotFoundError("PBX resource not found", code="pbx_not_found")
        if resp.status_code >= 400:
            raise UpstreamError(
                f"PBX request failed ({resp.status_code}): {resp.text[:300]}", code="pbx_error"
            )
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    # ----------------------------------------------------------------- system
    async def ping(self) -> bool:
        try:
            await self._request("GET", "/asterisk/ping")
            return True
        except (ServiceUnavailableError, UpstreamError, NotFoundError):
            return False

    async def info(self) -> dict[str, Any]:
        return await self._request("GET", "/asterisk/info", params={"only": "system"})

    # ------------------------------------------------------ push configuration
    async def put_config(self, object_type: str, object_id: str, fields: dict[str, str]) -> None:
        body = {"fields": [{"attribute": k, "value": v} for k, v in fields.items()]}
        await self._request(
            "PUT",
            f"/asterisk/config/dynamic/res_pjsip/{object_type}/{quote(object_id, safe='')}",
            json=body,
        )

    async def delete_config(self, object_type: str, object_id: str) -> None:
        with contextlib.suppress(NotFoundError):  # already absent
            await self._request(
                "DELETE",
                f"/asterisk/config/dynamic/res_pjsip/{object_type}/{quote(object_id, safe='')}",
            )

    async def list_endpoints(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/endpoints/PJSIP")

    async def get_endpoint(self, resource: str) -> dict[str, Any]:
        return await self._request("GET", f"/endpoints/PJSIP/{quote(resource, safe='')}")

    # ------------------------------------------------------------ call control
    async def originate(
        self,
        *,
        endpoint: str,
        context: str,
        extension: str,
        channel_id: str,
        caller_id: str | None = None,
        variables: dict[str, str] | None = None,
        ring_timeout: int = 30,
        other_channel_id: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "endpoint": endpoint,
            "context": context,
            "extension": extension,
            "priority": 1,
            "channelId": channel_id,
            "timeout": ring_timeout,  # seconds to ring the endpoint
        }
        if caller_id:
            params["callerId"] = caller_id
        if other_channel_id:
            params["otherChannelId"] = other_channel_id
        return await self._request(
            "POST", "/channels", params=params, json={"variables": variables or {}}
        )

    async def hangup(self, channel_id: str, reason: str = "normal") -> None:
        with contextlib.suppress(NotFoundError):  # already gone
            await self._request(
                "DELETE", f"/channels/{quote(channel_id, safe='')}", params={"reason": reason}
            )

    async def continue_in_dialplan(
        self, channel_id: str, *, context: str, extension: str = "s", priority: int = 1
    ) -> None:
        await self._request(
            "POST",
            f"/channels/{quote(channel_id, safe='')}/continue",
            params={"context": context, "extension": extension, "priority": priority},
        )

    async def set_variable(self, channel_id: str, variable: str, value: str) -> None:
        await self._request(
            "POST",
            f"/channels/{quote(channel_id, safe='')}/variable",
            params={"variable": variable, "value": value},
        )

    async def list_channels(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/channels")

    async def get_channel(self, channel_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/channels/{quote(channel_id, safe='')}")

    async def ring(self, channel_id: str) -> None:
        await self._request("POST", f"/channels/{quote(channel_id, safe='')}/ring")

    async def close(self) -> None:
        await self._client.aclose()


_client: AriClient | None = None


def get_ari() -> AriClient:
    global _client
    if _client is None:
        _client = AriClient()
    return _client


def set_ari(client: AriClient | None) -> None:
    global _client
    _client = client


async def close_ari() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
