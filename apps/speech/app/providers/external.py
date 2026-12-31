"""Optional external providers. Disabled unless configured; never required.

* deepgram  (STT)  - DEEPGRAM_API_KEY
* deepgram  (TTS)  - DEEPGRAM_API_KEY
* groq      (STT)  - GROQ_API_KEY (OpenAI-compatible Whisper endpoint)
* edge      (TTS)  - Microsoft Edge online voices (no key; includes Nepali
                     ne-NP voices). Requires internet; not for offline sites.
"""

from __future__ import annotations

import httpx

from app.config import get_settings
from app.providers.base import (
    ProviderError,
    ProviderInfo,
    Segment,
    STTProvider,
    SynthesizedAudio,
    Transcription,
    TTSProvider,
)


class DeepgramSTT(STTProvider):
    name = "deepgram"
    local = False

    def __init__(self) -> None:
        self.settings = get_settings()

    def info(self) -> ProviderInfo:
        configured = bool(self.settings.deepgram_api_key.get_secret_value())
        return ProviderInfo(
            name=self.name,
            kind="stt",
            local=False,
            available=configured,
            languages=["en", "hi", "auto"],
            detail=f"model={self.settings.deepgram_model}"
            if configured
            else "DEEPGRAM_API_KEY not set",
        )

    async def transcribe(
        self, audio: bytes, *, filename: str, content_type: str, language: str | None
    ) -> Transcription:
        key = self.settings.deepgram_api_key.get_secret_value()
        if not key:
            raise ProviderError("Deepgram is not configured", status_code=503)
        params = {"model": self.settings.deepgram_model, "smart_format": "true"}
        if language and language != "auto":
            params["language"] = language
        else:
            params["detect_language"] = "true"
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                "https://api.deepgram.com/v1/listen",
                params=params,
                content=audio,
                headers={"Authorization": f"Token {key}", "Content-Type": content_type},
            )
        if resp.status_code >= 400:
            raise ProviderError(f"Deepgram error {resp.status_code}: {resp.text[:200]}")
        body = resp.json()
        channel = body["results"]["channels"][0]
        alt = channel["alternatives"][0]
        return Transcription(
            text=alt.get("transcript", ""),
            language=channel.get("detected_language") or language,
            duration=body.get("metadata", {}).get("duration"),
            provider=self.name,
        )


DEEPGRAM_TTS_VOICES = [
    "aura-2-thalia-en",
    "aura-2-andromeda-en",
    "aura-2-apollo-en",
    "aura-2-arcas-en",
    "aura-2-aries-en",
    "aura-2-athena-en",
    "aura-2-atlas-en",
    "aura-2-aurora-en",
    "aura-2-callista-en",
    "aura-2-ceres-en",
    "aura-2-diana-en",
    "aura-2-draco-en",
    "aura-2-electra-en",
    "aura-2-harmonia-en",
    "aura-2-helios-en",
    "aura-2-hermes-en",
    "aura-2-hyperion-en",
    "aura-2-iris-en",
    "aura-2-juno-en",
    "aura-2-jupiter-en",
    "aura-2-luna-en",
    "aura-2-mars-en",
    "aura-2-minerva-en",
    "aura-2-neptune-en",
    "aura-2-odysseus-en",
    "aura-2-orion-en",
    "aura-2-phoebe-en",
    "aura-2-pluto-en",
    "aura-2-saturn-en",
    "aura-2-sirius-en",
    "aura-2-vesta-en",
]


class DeepgramTTS(TTSProvider):
    name = "deepgram"
    local = False

    def __init__(self) -> None:
        self.settings = get_settings()

    def info(self) -> ProviderInfo:
        configured = bool(self.settings.deepgram_api_key.get_secret_value())
        return ProviderInfo(
            name=self.name,
            kind="tts",
            local=False,
            available=configured,
            languages=["en"],
            voices=DEEPGRAM_TTS_VOICES,
            detail=f"model={self.settings.deepgram_tts_model}"
            if configured
            else "DEEPGRAM_API_KEY not set",
        )

    async def synthesize(
        self, text: str, *, voice: str | None, speed: float, language: str
    ) -> SynthesizedAudio:
        key = self.settings.deepgram_api_key.get_secret_value()
        if not key:
            raise ProviderError("Deepgram is not configured", status_code=503)
        model = voice or self.settings.deepgram_tts_model
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                "https://api.deepgram.com/v1/speak",
                params={"model": model},
                json={"text": text},
                headers={
                    "Authorization": f"Token {key}",
                    "Content-Type": "application/json",
                },
            )
        if resp.status_code >= 400:
            raise ProviderError(f"Deepgram error {resp.status_code}: {resp.text[:200]}")
        return SynthesizedAudio(
            audio=resp.content,
            content_type=resp.headers.get("content-type", "audio/mpeg").split(";")[0],
            sample_rate=24000,
            provider=self.name,
            voice=model,
        )


class GroqSTT(STTProvider):
    name = "groq"
    local = False

    def __init__(self) -> None:
        self.settings = get_settings()

    def info(self) -> ProviderInfo:
        configured = bool(self.settings.groq_api_key.get_secret_value())
        return ProviderInfo(
            name=self.name,
            kind="stt",
            local=False,
            available=configured,
            languages=["en", "ne", "hi", "auto"],
            detail=f"model={self.settings.groq_stt_model}"
            if configured
            else "GROQ_API_KEY not set",
        )

    async def transcribe(
        self, audio: bytes, *, filename: str, content_type: str, language: str | None
    ) -> Transcription:
        key = self.settings.groq_api_key.get_secret_value()
        if not key:
            raise ProviderError("Groq is not configured", status_code=503)
        data = {"model": self.settings.groq_stt_model, "response_format": "verbose_json"}
        if language and language != "auto":
            data["language"] = language
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                data=data,
                files={"file": (filename, audio, content_type)},
            )
        if resp.status_code >= 400:
            raise ProviderError(f"Groq error {resp.status_code}: {resp.text[:200]}")
        body = resp.json()
        return Transcription(
            text=body.get("text", "").strip(),
            language=body.get("language"),
            duration=body.get("duration"),
            provider=self.name,
            segments=[
                Segment(start=s["start"], end=s["end"], text=s["text"].strip())
                for s in body.get("segments", [])
            ],
        )


EDGE_VOICES = {
    "en": ["en-US-AriaNeural", "en-US-GuyNeural", "en-GB-SoniaNeural", "en-IN-NeerjaNeural"],
    "ne": ["ne-NP-HemkalaNeural", "ne-NP-SagarNeural"],
}


class EdgeTTS(TTSProvider):
    name = "edge"
    local = False

    def __init__(self) -> None:
        self.settings = get_settings()

    def info(self) -> ProviderInfo:
        return ProviderInfo(
            name=self.name,
            kind="tts",
            local=False,
            available=self.settings.edge_tts_enabled,
            languages=sorted(EDGE_VOICES),
            voices=[v for vs in EDGE_VOICES.values() for v in vs],
            detail="Online Microsoft Edge voices (internet required)",
        )

    async def synthesize(
        self, text: str, *, voice: str | None, speed: float, language: str
    ) -> SynthesizedAudio:
        if not self.settings.edge_tts_enabled:
            raise ProviderError("Edge TTS is disabled", status_code=503)
        import edge_tts

        lang = language.split("-")[0]
        voice = voice or (EDGE_VOICES.get(lang) or [self.settings.edge_tts_voice])[0]
        rate = f"{round((speed - 1) * 100):+d}%"
        try:
            communicate = edge_tts.Communicate(text, voice, rate=rate)
            chunks = [c["data"] async for c in communicate.stream() if c["type"] == "audio"]
        except Exception as exc:
            raise ProviderError(f"Edge TTS failed: {exc}") from exc
        return SynthesizedAudio(
            audio=b"".join(chunks),
            content_type="audio/mpeg",
            sample_rate=24000,
            provider=self.name,
            voice=voice,
        )
