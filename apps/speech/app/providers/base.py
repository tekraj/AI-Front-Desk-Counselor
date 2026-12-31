"""Provider abstraction.

Every STT/TTS engine implements one of these interfaces and registers in
``app.providers.registry``. The HTTP API and the API gateway only see
provider *names*, so engines can be swapped (or Nepali-capable ones added)
without touching the frontend or business logic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class ProviderError(Exception):
    """Raised for provider failures that should surface as HTTP errors."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(slots=True)
class Segment:
    start: float
    end: float
    text: str


@dataclass(slots=True)
class Transcription:
    text: str
    language: str | None
    duration: float | None
    provider: str
    segments: list[Segment] = field(default_factory=list)


@dataclass(slots=True)
class SynthesizedAudio:
    audio: bytes
    content_type: str
    sample_rate: int
    provider: str
    voice: str


@dataclass(slots=True)
class ProviderInfo:
    name: str
    kind: str  # "stt" | "tts"
    local: bool
    available: bool
    languages: list[str]
    voices: list[str] = field(default_factory=list)
    detail: str | None = None
    loaded: bool = False


class STTProvider(ABC):
    name: str
    local: bool

    @abstractmethod
    def info(self) -> ProviderInfo: ...

    @abstractmethod
    async def transcribe(
        self, audio: bytes, *, filename: str, content_type: str, language: str | None
    ) -> Transcription: ...

    async def warmup(self) -> None:  # noqa: B027 - optional hook
        """Load models eagerly (optional)."""


class TTSProvider(ABC):
    name: str
    local: bool

    @abstractmethod
    def info(self) -> ProviderInfo: ...

    @abstractmethod
    async def synthesize(
        self, text: str, *, voice: str | None, speed: float, language: str
    ) -> SynthesizedAudio: ...

    async def warmup(self) -> None:  # noqa: B027 - optional hook
        """Load models eagerly (optional)."""
