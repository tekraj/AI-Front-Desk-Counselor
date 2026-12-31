"""HTTP client for the speech service (apps/speech).

The speech service owns provider selection (local faster-whisper / Kokoro, or
optional Deepgram / Groq / Edge). The gateway only forwards authorized
requests, so swapping models never touches the frontend or business logic.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError, UpstreamError


class SpeechClient:
    def __init__(self) -> None:
        s = get_settings()
        headers = {}
        if s.speech_service_api_key.get_secret_value():
            headers["X-API-Key"] = s.speech_service_api_key.get_secret_value()
        self._client = httpx.AsyncClient(
            base_url=s.speech_service_url.rstrip("/"),
            headers=headers,
            timeout=httpx.Timeout(s.speech_timeout_seconds, connect=5.0),
        )

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            resp = await self._client.request(method, url, **kwargs)
        except httpx.ConnectError as exc:
            raise ServiceUnavailableError("Speech service is not reachable") from exc
        except httpx.TimeoutException as exc:
            raise ServiceUnavailableError("Speech service timed out") from exc
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail") or resp.text
            except ValueError:
                detail = resp.text
            if 400 <= resp.status_code < 500:
                raise UpstreamError(str(detail), code="speech_request_rejected")
            raise UpstreamError(f"Speech service error: {detail}")
        return resp

    async def providers(self) -> dict[str, Any]:
        return (await self._request("GET", "/v1/providers")).json()

    async def synthesize(self, payload: dict[str, Any]) -> tuple[bytes, str, dict[str, str]]:
        resp = await self._request("POST", "/v1/tts", json=payload)
        meta = {k: v for k, v in resp.headers.items() if k.lower().startswith("x-speech-")}
        return resp.content, resp.headers.get("content-type", "audio/wav"), meta

    async def transcribe(
        self,
        audio: bytes,
        filename: str,
        content_type: str,
        language: str | None,
        provider: str | None,
    ) -> dict[str, Any]:
        data: dict[str, str] = {}
        if language:
            data["language"] = language
        if provider:
            data["provider"] = provider
        resp = await self._request(
            "POST", "/v1/stt", files={"file": (filename, audio, content_type)}, data=data
        )
        return resp.json()

    async def health(self) -> dict[str, Any]:
        return (await self._request("GET", "/health/ready")).json()

    async def close(self) -> None:
        await self._client.aclose()


_client: SpeechClient | None = None


def get_speech_client() -> SpeechClient:
    global _client
    if _client is None:
        _client = SpeechClient()
    return _client


async def close_speech_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
