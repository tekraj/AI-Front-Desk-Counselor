"""Near-real-time transcription over a WebSocket.

Protocol (client -> server):
  * binary frames: raw PCM, signed 16-bit little-endian, mono, 16 kHz
  * text frame ``{"type": "stop"}`` to flush and end
Server -> client JSON: ``{"type": "partial"|"final"|"error"|"ready", ...}``

The current utterance is re-transcribed every ``partial_interval`` seconds of
new audio; it is finalised after trailing silence or ``max_utterance``
seconds. Works with any STT provider (batch API) behind the speech service,
so the same pipeline can later be fed with live call audio.
"""

from __future__ import annotations

import array
import io
import math
import wave
from dataclasses import dataclass, field

from app.services.speech import SpeechService

SAMPLE_RATE = 16_000
BYTES_PER_SECOND = SAMPLE_RATE * 2


def pcm_to_wav(pcm: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return buf.getvalue()


def rms(pcm: bytes) -> float:
    if len(pcm) < 2:
        return 0.0
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


@dataclass
class StreamingTranscriber:
    speech: SpeechService
    language: str | None = "en"
    provider: str | None = None
    partial_interval: float = 2.0
    max_utterance: float = 15.0
    silence_seconds: float = 0.9
    silence_rms: float = 350.0
    _buffer: bytearray = field(default_factory=bytearray)
    _since_partial: int = 0
    _last_partial: str = ""

    async def feed(self, chunk: bytes) -> list[dict[str, object]]:
        self._buffer.extend(chunk)
        self._since_partial += len(chunk)
        out: list[dict[str, object]] = []
        duration = len(self._buffer) / BYTES_PER_SECOND
        tail = bytes(self._buffer[-int(self.silence_seconds * BYTES_PER_SECOND) :])
        trailing_silence = duration > 1.0 and rms(tail) < self.silence_rms
        if duration >= self.max_utterance or (trailing_silence and self._last_partial):
            final = await self.flush()
            if final:
                out.append(final)
        elif self._since_partial >= self.partial_interval * BYTES_PER_SECOND:
            self._since_partial = 0
            if rms(bytes(self._buffer)) >= self.silence_rms / 2:
                text = await self._transcribe(bytes(self._buffer))
                if text and text != self._last_partial:
                    self._last_partial = text
                    out.append({"type": "partial", "text": text})
        return out

    async def flush(self) -> dict[str, object] | None:
        audio = bytes(self._buffer)
        self._buffer.clear()
        self._since_partial = 0
        self._last_partial = ""
        if len(audio) < BYTES_PER_SECOND // 4 or rms(audio) < self.silence_rms / 2:
            return None
        text = await self._transcribe(audio)
        if not text:
            return None
        return {"type": "final", "text": text, "duration": round(len(audio) / BYTES_PER_SECOND, 2)}

    async def _transcribe(self, pcm: bytes) -> str:
        result = await self.speech.transcribe_bytes(
            pcm_to_wav(pcm), "stream.wav", "audio/wav", self.language, self.provider
        )
        return result.text.strip()
