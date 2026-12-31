"""Speech service tests with fake providers (no models are downloaded or loaded)."""

from __future__ import annotations

import io
import os
import wave
from typing import ClassVar

os.environ.setdefault("API_KEY", "speech-test-key")
os.environ.setdefault("PRELOAD_MODELS", "false")

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.audio import float_to_wav
from app.providers.base import (
    ProviderError,
    ProviderInfo,
    STTProvider,
    SynthesizedAudio,
    Transcription,
    TTSProvider,
)
from app.providers.external import DeepgramTTS
from app.providers.registry import Registry, get_registry

KEY = {"X-API-Key": "speech-test-key"}


class FakeTTS(TTSProvider):
    def __init__(self, name: str, languages: list[str], available: bool = True, local: bool = True):
        self.name, self.local, self._langs, self._available = name, local, languages, available

    def info(self) -> ProviderInfo:
        return ProviderInfo(self.name, "tts", self.local, self._available, self._langs, ["v1"])

    async def synthesize(
        self, text: str, *, voice: str | None, speed: float, language: str
    ) -> SynthesizedAudio:
        wav = float_to_wav(np.zeros(1600, dtype=np.float32), 16000)
        return SynthesizedAudio(wav, "audio/wav", 16000, self.name, voice or "v1")


class FakeSTT(STTProvider):
    name, local = "fake_stt", True

    def info(self) -> ProviderInfo:
        return ProviderInfo(self.name, "stt", True, True, ["en"])

    async def transcribe(
        self, audio: bytes, *, filename: str, content_type: str, language: str | None
    ) -> Transcription:
        return Transcription(
            text=f"heard {len(audio)} bytes", language=language, duration=1.0, provider=self.name
        )


@pytest.fixture
def registry(monkeypatch: pytest.MonkeyPatch) -> Registry:
    reg = Registry.__new__(Registry)
    reg.tts = {
        "kokoro": FakeTTS("kokoro", ["en-us", "en-gb"]),
        "edge": FakeTTS("edge", ["en", "ne"], local=False),
    }
    reg.stt = {"faster_whisper": FakeSTT()}
    monkeypatch.setattr("app.main.get_registry", lambda: reg)
    monkeypatch.setattr(
        "app.providers.registry.get_settings", lambda: _settings(tts="kokoro", stt="faster_whisper")
    )
    return reg


def _settings(tts: str, stt: str):  # type: ignore[no-untyped-def]
    from app.config import get_settings

    return get_settings().model_copy(update={"tts_provider": tts, "stt_provider": stt})


def test_language_routing_prefers_local_default(registry: Registry) -> None:
    assert registry.get_tts(None, "en").name == "kokoro"
    assert registry.get_tts(None, "en-US").name == "kokoro"


def test_language_routing_falls_back_for_nepali(registry: Registry) -> None:
    assert registry.get_tts(None, "ne").name == "edge"


def test_unsupported_language_and_unknown_provider(registry: Registry) -> None:
    with pytest.raises(ProviderError) as exc:
        registry.get_tts(None, "fr")
    assert exc.value.status_code == 422
    with pytest.raises(ProviderError) as exc:
        registry.get_tts("nope")
    assert exc.value.status_code == 422


def test_unconfigured_provider_is_503(registry: Registry) -> None:
    registry.tts["edge"] = FakeTTS("edge", ["ne"], available=False)
    with pytest.raises(ProviderError) as exc:
        registry.get_tts("edge")
    assert exc.value.status_code == 503
    with pytest.raises(ProviderError):
        registry.get_tts(None, "ne")  # no *available* provider supports it


def test_float_to_wav_is_valid_pcm16() -> None:
    data = float_to_wav(np.array([0.0, 0.5, -0.5, 1.5], dtype=np.float32), 24000)
    with wave.open(io.BytesIO(data)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (
            1,
            2,
            24000,
            4,
        )


def test_api_key_required(registry: Registry) -> None:
    with TestClient(__import__("app.main", fromlist=["app"]).app) as client:
        assert client.get("/health/live").status_code == 200  # probes stay open
        assert client.post("/v1/tts", json={"text": "hi"}).status_code == 401
        assert (
            client.post("/v1/tts", json={"text": "hi"}, headers={"X-API-Key": "wrong"}).status_code
            == 401
        )


def test_tts_and_stt_endpoints(registry: Registry) -> None:
    from app.main import app

    with TestClient(app) as client:
        r = client.post("/v1/tts", json={"text": "Namaste", "language": "ne"}, headers=KEY)
        assert r.status_code == 200
        assert r.headers["content-type"] == "audio/wav"
        assert r.headers["x-speech-provider"] == "edge"

        s = client.post(
            "/v1/stt",
            files={"file": ("a.wav", r.content, "audio/wav")},
            data={"language": "en"},
            headers=KEY,
        )
        assert s.status_code == 200, s.text
        assert s.json()["text"].startswith("heard ")

        bad = client.post("/v1/tts", json={"text": "x", "provider": "nope"}, headers=KEY)
        assert bad.status_code == 422


def test_registry_singleton() -> None:
    get_registry.cache_clear()
    assert get_registry() is get_registry()


def test_deepgram_tts_synthesize(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(tts="kokoro", stt="faster_whisper").model_copy(
        update={
            "deepgram_api_key": SecretStr("test-key"),
            "deepgram_tts_model": "aura-2-thalia-en",
        }
    )
    monkeypatch.setattr("app.providers.external.get_settings", lambda: settings)

    class FakeResponse:
        status_code = 200
        content = b"deepgram-audio"
        headers: ClassVar[dict[str, str]] = {"content-type": "audio/mpeg"}

        @property
        def text(self) -> str:
            return ""

    captured: dict[str, object] = {}

    class FakeClient:
        def __init__(self, **kwargs: object) -> None:
            captured["timeout"] = kwargs["timeout"]

        async def __aenter__(self) -> FakeClient:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, **kwargs: object) -> FakeResponse:
            captured["url"] = url
            captured["kwargs"] = kwargs
            return FakeResponse()

    monkeypatch.setattr("app.providers.external.httpx.AsyncClient", FakeClient)

    import asyncio

    result = asyncio.run(
        DeepgramTTS().synthesize("Namaste", voice=None, speed=1.0, language="en")
    )

    assert result.audio == b"deepgram-audio"
    assert result.content_type == "audio/mpeg"
    assert result.provider == "deepgram"
    assert result.voice == "aura-2-thalia-en"
    assert captured["url"] == "https://api.deepgram.com/v1/speak"
