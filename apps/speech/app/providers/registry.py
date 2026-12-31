"""Provider registry and selection."""

from __future__ import annotations

from functools import lru_cache

from app.config import get_settings
from app.providers.base import ProviderError, STTProvider, TTSProvider
from app.providers.external import DeepgramSTT, DeepgramTTS, EdgeTTS, GroqSTT
from app.providers.faster_whisper_stt import FasterWhisperSTT
from app.providers.kokoro_tts import KokoroTTS


class Registry:
    def __init__(self) -> None:
        self.stt: dict[str, STTProvider] = {
            p.name: p for p in (FasterWhisperSTT(), DeepgramSTT(), GroqSTT())
        }
        self.tts: dict[str, TTSProvider] = {
            p.name: p for p in (KokoroTTS(), EdgeTTS(), DeepgramTTS())
        }

    def get_stt(self, name: str | None) -> STTProvider:
        name = name or get_settings().stt_provider
        provider = self.stt.get(name)
        if provider is None:
            raise ProviderError(f"Unknown STT provider '{name}'", status_code=422)
        if not provider.info().available:
            raise ProviderError(f"STT provider '{name}' is not configured", status_code=503)
        return provider

    def get_tts(self, name: str | None, language: str = "en") -> TTSProvider:
        settings = get_settings()
        if name is None:
            # Language-based routing: default local provider when it supports
            # the language, else the first available provider that does.
            default = self.tts.get(settings.tts_provider)
            lang = language.split("-")[0]
            if default and any(lang == lg.split("-")[0] for lg in default.info().languages):
                return default
            for provider in self.tts.values():
                info = provider.info()
                if info.available and any(lang == lg.split("-")[0] for lg in info.languages):
                    return provider
            raise ProviderError(f"No TTS provider supports language '{language}'", status_code=422)
        provider = self.tts.get(name)
        if provider is None:
            raise ProviderError(f"Unknown TTS provider '{name}'", status_code=422)
        if not provider.info().available:
            raise ProviderError(f"TTS provider '{name}' is not configured", status_code=503)
        return provider


@lru_cache
def get_registry() -> Registry:
    return Registry()
