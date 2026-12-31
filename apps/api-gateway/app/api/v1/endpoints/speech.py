from __future__ import annotations

import contextlib
from typing import Annotated, Any

import orjson
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import Response
from frontdesk_db.models import User

from app.api.deps import require, user_from_access_token
from app.core.database import get_sessionmaker
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.permissions import Permission, has_permission
from app.schemas.misc import STTResponse, TTSRequest
from app.services.speech import SpeechService
from app.services.stt_stream import StreamingTranscriber

router = APIRouter(prefix="/speech", tags=["speech"])
logger = get_logger(__name__)

Speaker = Annotated[User, Depends(require(Permission.SPEECH_USE))]

MAX_STREAM_BYTES = 16_000 * 2 * 60 * 10  # 10 minutes of audio per connection


@router.get("/providers", summary="Available STT/TTS providers, voices and languages")
async def providers(_: Speaker) -> dict[str, Any]:
    return await SpeechService().providers()


@router.post(
    "/tts",
    response_class=Response,
    summary="Synthesize speech (returns audio/wav)",
    responses={200: {"content": {"audio/wav": {}}}},
)
async def text_to_speech(body: TTSRequest, _: Speaker) -> Response:
    audio, content_type, meta = await SpeechService().synthesize(body)
    return Response(
        content=audio,
        media_type=content_type,
        headers={
            **meta,
            "Cache-Control": "no-store",
        },
    )


@router.post("/stt", response_model=STTResponse, summary="Transcribe an audio file")
async def speech_to_text(
    _: Speaker,
    file: Annotated[UploadFile, File()],
    language: Annotated[str | None, Form(pattern=r"^[a-z]{2}$")] = "en",
    provider: Annotated[str | None, Form(max_length=32)] = None,
) -> STTResponse:
    return await SpeechService().transcribe_upload(file, language, provider)


@router.websocket("/stt/stream")
async def speech_stream(
    websocket: WebSocket,
    token: Annotated[str, Query(description="JWT access token")],
    language: Annotated[str, Query(pattern=r"^[a-z]{2}$")] = "en",
    provider: Annotated[str | None, Query(max_length=32)] = None,
) -> None:
    """Live transcription. Browsers cannot set headers on WebSockets, so the
    access token is passed as a query parameter (short-lived, TLS in prod)."""
    async with get_sessionmaker()() as session:
        try:
            user = await user_from_access_token(session, token)
        except AppError:
            await websocket.close(code=4401, reason="unauthorized")
            return
    if not has_permission(user.role, Permission.SPEECH_USE):
        await websocket.close(code=4403, reason="forbidden")
        return

    await websocket.accept()
    transcriber = StreamingTranscriber(SpeechService(), language=language, provider=provider)
    received = 0
    await websocket.send_json({"type": "ready", "sample_rate": 16000, "format": "pcm_s16le"})
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            if message.get("bytes"):
                chunk = message["bytes"]
                received += len(chunk)
                if received > MAX_STREAM_BYTES:
                    await websocket.send_json({"type": "error", "message": "Stream limit reached"})
                    break
                try:
                    for result in await transcriber.feed(chunk):
                        await websocket.send_json(result)
                except AppError as exc:
                    await websocket.send_json({"type": "error", "message": exc.message})
            elif message.get("text"):
                with contextlib.suppress(ValueError):
                    if orjson.loads(message["text"]).get("type") == "stop":
                        final = await transcriber.flush()
                        if final:
                            await websocket.send_json(final)
                        await websocket.send_json({"type": "stopped"})
                        break
    except WebSocketDisconnect:
        pass
    except AppError as exc:
        with contextlib.suppress(Exception):
            await websocket.send_json({"type": "error", "message": exc.message})
    finally:
        with contextlib.suppress(Exception):
            await websocket.close()
    logger.info("stt_stream_closed", user_id=str(user.id), bytes=received)
