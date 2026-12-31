"""Speech service HTTP API (internal; called by the API gateway only)."""

from __future__ import annotations

import asyncio
import hmac
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import structlog
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.config import get_settings
from app.providers.base import ProviderError
from app.providers.registry import get_registry

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.JSONRenderer(),
    ],
    logger_factory=structlog.PrintLoggerFactory(sys.stdout),
)
logging.basicConfig(level=get_settings().log_level.upper(), stream=sys.stdout)
logger = structlog.get_logger("speech")

_semaphore: asyncio.Semaphore | None = None


def semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(get_settings().max_concurrency)
    return _semaphore


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    settings.models_dir.mkdir(parents=True, exist_ok=True)
    if settings.preload_models:
        registry = get_registry()
        for provider in (
            registry.stt.get(settings.stt_provider),
            registry.tts.get(settings.tts_provider),
        ):
            if provider:
                try:
                    await provider.warmup()
                except Exception:
                    logger.exception("warmup_failed", provider=provider.name)
    logger.info("speech_service_started", stt=settings.stt_provider, tts=settings.tts_provider)
    yield


app = FastAPI(title="FrontDesk Speech Service", version="0.1.0", lifespan=lifespan)


@app.exception_handler(ProviderError)
async def _provider_error(_: Request, exc: ProviderError) -> JSONResponse:
    return JSONResponse({"detail": exc.message}, status_code=exc.status_code)


async def verify_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    expected = get_settings().api_key.get_secret_value()
    if expected and not (x_api_key and hmac.compare_digest(x_api_key, expected)):
        raise HTTPException(status_code=401, detail="Invalid API key")


class TTSBody(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    voice: str | None = None
    speed: float = Field(1.0, ge=0.5, le=2.0)
    language: str = "en"
    provider: str | None = None


@app.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
async def ready() -> dict[str, object]:
    registry = get_registry()
    s = get_settings()
    return {
        "status": "ok",
        "providers": {
            f"stt:{s.stt_provider}": "loaded"
            if registry.stt[s.stt_provider].info().loaded
            else "lazy",
            f"tts:{s.tts_provider}": "loaded"
            if registry.tts[s.tts_provider].info().loaded
            else "lazy",
        },
    }


@app.get("/v1/providers", dependencies=[Depends(verify_key)])
async def providers() -> dict[str, object]:
    registry = get_registry()
    s = get_settings()
    return {
        "default_stt": s.stt_provider,
        "default_tts": s.tts_provider,
        "default_voice": s.kokoro_voice,
        "stt": [vars_(p.info()) for p in registry.stt.values()],
        "tts": [vars_(p.info()) for p in registry.tts.values()],
    }


def vars_(info: object) -> dict[str, object]:
    return {k: getattr(info, k) for k in info.__slots__}  # type: ignore[attr-defined]


@app.post("/v1/tts", dependencies=[Depends(verify_key)])
async def tts(body: TTSBody) -> Response:
    if len(body.text) > get_settings().max_tts_chars:
        raise HTTPException(status_code=422, detail="Text too long")
    provider = get_registry().get_tts(body.provider, body.language)
    async with semaphore():
        result = await provider.synthesize(
            body.text, voice=body.voice, speed=body.speed, language=body.language
        )
    logger.info("tts_done", provider=result.provider, chars=len(body.text), bytes=len(result.audio))
    return Response(
        content=result.audio,
        media_type=result.content_type,
        headers={"X-Speech-Provider": result.provider, "X-Speech-Voice": result.voice},
    )


@app.post("/v1/stt", dependencies=[Depends(verify_key)])
async def stt(
    file: Annotated[UploadFile, File()],
    language: Annotated[str | None, Form()] = None,
    provider: Annotated[str | None, Form()] = None,
) -> dict[str, object]:
    audio = await file.read()
    if not audio:
        raise HTTPException(status_code=422, detail="Empty audio")
    engine = get_registry().get_stt(provider)
    async with semaphore():
        result = await engine.transcribe(
            audio,
            filename=file.filename or "audio",
            content_type=file.content_type or "application/octet-stream",
            language=language,
        )
    logger.info(
        "stt_done", provider=result.provider, duration=result.duration, chars=len(result.text)
    )
    return {
        "text": result.text,
        "language": result.language,
        "duration": result.duration,
        "provider": result.provider,
        "segments": [{"start": s.start, "end": s.end, "text": s.text} for s in result.segments],
    }
