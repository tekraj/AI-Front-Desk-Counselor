"""Local TTS with Kokoro-82M (ONNX, int8). ~90 MB model, real-time on CPU.

Kokoro covers English voices; Nepali is expected to come from another
provider (e.g. ``edge`` today, a local Nepali model later) selected by
language without changing the API.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading

import structlog

from app.audio import float_to_wav
from app.config import get_settings
from app.downloads import ensure_file
from app.providers.base import ProviderError, ProviderInfo, SynthesizedAudio, TTSProvider

logger = structlog.get_logger(__name__)

ENGLISH_VOICES = [
    "af_heart",
    "af_bella",
    "af_nicole",
    "af_sarah",
    "af_sky",
    "am_adam",
    "am_michael",
    "bf_emma",
    "bf_isabella",
    "bm_george",
    "bm_lewis",
]
LANG_CODES = {"en": "en-us", "en-US": "en-us", "en-GB": "en-gb"}


class KokoroTTS(TTSProvider):
    name = "kokoro"
    local = True

    def __init__(self) -> None:
        self.settings = get_settings()
        self._engine = None
        self._lock = threading.Lock()
        self._voices: list[str] = ENGLISH_VOICES

    def info(self) -> ProviderInfo:
        return ProviderInfo(
            name=self.name,
            kind="tts",
            local=True,
            available=True,
            languages=["en", "en-US", "en-GB"],
            voices=self._voices,
            detail="Kokoro-82M int8 (ONNX)",
            loaded=self._engine is not None,
        )

    def _load(self):  # type: ignore[no-untyped-def]
        with self._lock:
            if self._engine is None:
                from kokoro_onnx import Kokoro

                base = self.settings.models_dir / "kokoro"
                model = ensure_file(self.settings.kokoro_model_url, base / "kokoro-v1.0.int8.onnx")
                voices = ensure_file(self.settings.kokoro_voices_url, base / "voices-v1.0.bin")
                logger.info("kokoro_loading")
                self._engine = Kokoro(str(model), str(voices))
                with contextlib.suppress(Exception):  # older kokoro-onnx lacks get_voices()
                    self._voices = sorted(self._engine.get_voices())
                logger.info("kokoro_loaded", voices=len(self._voices))
        return self._engine

    async def warmup(self) -> None:
        await asyncio.to_thread(self._load)

    def _run(self, text: str, voice: str, speed: float, language: str) -> SynthesizedAudio:
        engine = self._load()
        if voice not in self._voices:
            raise ProviderError(f"Unknown voice '{voice}'", status_code=422)
        lang = LANG_CODES.get(language)
        if lang is None:
            raise ProviderError(f"Kokoro does not support language '{language}'", status_code=422)
        samples, sample_rate = engine.create(text, voice=voice, speed=speed, lang=lang)
        return SynthesizedAudio(
            audio=float_to_wav(samples, sample_rate),
            content_type="audio/wav",
            sample_rate=sample_rate,
            provider=self.name,
            voice=voice,
        )

    async def synthesize(
        self, text: str, *, voice: str | None, speed: float, language: str
    ) -> SynthesizedAudio:
        return await asyncio.to_thread(
            self._run, text, voice or self.settings.kokoro_voice, speed, language
        )
