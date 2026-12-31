"""Speech (TTS / STT) facade over the speech service with input validation."""

from __future__ import annotations

from typing import Any

from fastapi import UploadFile

from app.core.config import get_settings
from app.core.exceptions import PayloadTooLargeError, UnprocessableError, UnsupportedMediaTypeError
from app.integrations.speech_client import SpeechClient, get_speech_client
from app.schemas.misc import STTResponse, TTSRequest

AUDIO_TYPES = {
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/webm",
    "audio/ogg",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/x-m4a",
    "audio/flac",
    "video/webm",
    "application/octet-stream",
}


class SpeechService:
    def __init__(self, client: SpeechClient | None = None) -> None:
        self.client = client or get_speech_client()
        self.settings = get_settings()

    async def providers(self) -> dict[str, Any]:
        return await self.client.providers()

    async def synthesize(self, req: TTSRequest) -> tuple[bytes, str, dict[str, str]]:
        if len(req.text) > self.settings.max_tts_chars:
            raise UnprocessableError(
                f"Text is limited to {self.settings.max_tts_chars} characters", code="text_too_long"
            )
        return await self.client.synthesize(req.model_dump(exclude_none=True))

    async def transcribe_upload(
        self, file: UploadFile, language: str | None, provider: str | None
    ) -> STTResponse:
        content_type = (file.content_type or "application/octet-stream").split(";")[0].lower()
        if content_type not in AUDIO_TYPES:
            raise UnsupportedMediaTypeError(f"Unsupported audio type: {content_type}")
        limit = self.settings.max_stt_upload_mb * 1024 * 1024
        data = await file.read(limit + 1)
        if len(data) > limit:
            raise PayloadTooLargeError(f"Audio is limited to {self.settings.max_stt_upload_mb} MB")
        if not data:
            raise UnprocessableError("Audio file is empty")
        return await self.transcribe_bytes(
            data, file.filename or "audio", content_type, language, provider
        )

    async def transcribe_bytes(
        self,
        data: bytes,
        filename: str,
        content_type: str,
        language: str | None,
        provider: str | None,
    ) -> STTResponse:
        result = await self.client.transcribe(data, filename, content_type, language, provider)
        return STTResponse.model_validate(result)
