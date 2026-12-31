"""Local STT with faster-whisper (CTranslate2, int8 on CPU).

English-only ``*.en`` models are the default (smaller, faster, more accurate
for English). Switching WHISPER_MODEL to a multilingual model (``base``,
``small``) enables other languages and automatic detection later.
"""

from __future__ import annotations

import asyncio
import io
import threading

import structlog

from app.config import get_settings
from app.providers.base import ProviderError, ProviderInfo, Segment, STTProvider, Transcription

logger = structlog.get_logger(__name__)


class FasterWhisperSTT(STTProvider):
    name = "faster_whisper"
    local = True

    def __init__(self) -> None:
        self.settings = get_settings()
        self._model = None
        self._lock = threading.Lock()

    @property
    def multilingual(self) -> bool:
        return not self.settings.whisper_model.endswith(".en")

    def info(self) -> ProviderInfo:
        return ProviderInfo(
            name=self.name,
            kind="stt",
            local=True,
            available=True,
            languages=["en"] if not self.multilingual else ["en", "ne", "hi", "auto"],
            detail=(
                f"model={self.settings.whisper_model} compute={self.settings.whisper_compute_type}"
            ),
            loaded=self._model is not None,
        )

    def _load(self):  # type: ignore[no-untyped-def]
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                logger.info("whisper_loading", model=self.settings.whisper_model)
                self._model = WhisperModel(
                    self.settings.whisper_model,
                    device="cpu",
                    compute_type=self.settings.whisper_compute_type,
                    cpu_threads=self.settings.whisper_cpu_threads,
                    download_root=str(self.settings.models_dir / "whisper"),
                )
                logger.info("whisper_loaded")
        return self._model

    async def warmup(self) -> None:
        await asyncio.to_thread(self._load)

    def _run(self, audio: bytes, language: str | None) -> Transcription:
        model = self._load()
        lang = None if (language in (None, "auto")) else language
        if not self.multilingual:
            lang = "en"
        try:
            segments_iter, info = model.transcribe(
                io.BytesIO(audio),
                language=lang,
                beam_size=self.settings.whisper_beam_size,
                vad_filter=self.settings.whisper_vad_filter,
                condition_on_previous_text=False,
            )
            if info.duration and info.duration > self.settings.max_audio_seconds:
                raise ProviderError("Audio is too long", status_code=413)
            segments = [
                Segment(start=s.start, end=s.end, text=s.text.strip()) for s in segments_iter
            ]
        except ProviderError:
            raise
        except Exception as exc:  # undecodable audio, etc.
            raise ProviderError(f"Could not transcribe audio: {exc}", status_code=422) from exc
        return Transcription(
            text=" ".join(s.text for s in segments if s.text).strip(),
            language=info.language,
            duration=round(info.duration, 2) if info.duration else None,
            provider=self.name,
            segments=segments,
        )

    async def transcribe(
        self, audio: bytes, *, filename: str, content_type: str, language: str | None
    ) -> Transcription:
        return await asyncio.to_thread(self._run, audio, language)
