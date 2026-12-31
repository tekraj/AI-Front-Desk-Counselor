"""Speech service settings (environment variables)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    log_level: str = "INFO"
    api_key: SecretStr = SecretStr("")  # optional shared secret required from the gateway
    models_dir: Path = Path("./models-cache")
    preload_models: bool = False
    max_concurrency: int = 2  # concurrent CPU inferences

    # Speech-to-text
    stt_provider: str = "faster_whisper"
    whisper_model: str = "base.en"  # tiny.en | base.en | small.en | (multilingual: base, small)
    whisper_compute_type: str = "int8"
    whisper_cpu_threads: int = 2
    whisper_beam_size: int = 1
    whisper_vad_filter: bool = True
    max_audio_seconds: int = 600

    # Text-to-speech
    tts_provider: str = "kokoro"
    kokoro_voice: str = "af_heart"
    kokoro_model_url: str = (
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
        "model-files-v1.0/kokoro-v1.0.int8.onnx"
    )
    kokoro_voices_url: str = (
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
        "model-files-v1.0/voices-v1.0.bin"
    )
    max_tts_chars: int = 2000

    # Optional external providers (disabled unless a key is configured)
    deepgram_api_key: SecretStr = SecretStr("")
    deepgram_model: str = "nova-3"
    deepgram_tts_model: str = "aura-2-thalia-en"
    groq_api_key: SecretStr = SecretStr("")
    groq_stt_model: str = "whisper-large-v3-turbo"
    edge_tts_enabled: bool = True
    edge_tts_voice: str = "en-US-AriaNeural"


@lru_cache
def get_settings() -> Settings:
    return Settings()
