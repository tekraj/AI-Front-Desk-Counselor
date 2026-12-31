"""Internal API for trusted services (future AI agents, voice gateway, MCP
servers). Authenticated with ``X-Service-Key`` (SERVICE_API_KEYS). Never
exposed to browsers; the reverse proxy does not route /api/v1/internal."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.api.deps import DbSession, require_service_key
from app.integrations.event_bus import get_event_bus
from app.schemas.call import CallRead, TranscriptSegmentRead
from app.schemas.chat import ChatMessageRead
from app.schemas.common import MessageResponse
from app.schemas.misc import (
    AgentStatusUpdate,
    InternalCallStatusUpdate,
    InternalChatMessage,
    InternalTranscriptCreate,
)
from app.services.chat import ChatService
from app.services.telephony.calls import CallService, to_read

router = APIRouter(
    prefix="/internal", tags=["internal"], dependencies=[Depends(require_service_key)]
)


@router.get("/calls/active", response_model=list[CallRead])
async def active_calls(session: DbSession) -> list[CallRead]:
    return [to_read(c) for c in await CallService(session).active()]


@router.post(
    "/calls/{call_id}/transcripts",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=TranscriptSegmentRead | None,
)
async def push_transcript(
    call_id: uuid.UUID, body: InternalTranscriptCreate, session: DbSession
) -> TranscriptSegmentRead | None:
    segment = await CallService(session).add_transcript(call_id, body)
    return TranscriptSegmentRead.model_validate(segment) if segment else None


@router.post("/calls/{call_id}/status", response_model=CallRead)
async def update_call_status(
    call_id: uuid.UUID, body: InternalCallStatusUpdate, session: DbSession
) -> CallRead:
    return to_read(await CallService(session).update_internal_status(call_id, body))


@router.post(
    "/chat/sessions/{session_id}/messages",
    response_model=ChatMessageRead,
    status_code=status.HTTP_201_CREATED,
)
async def agent_chat_message(
    session_id: uuid.UUID, body: InternalChatMessage, session: DbSession
) -> ChatMessageRead:
    message = await ChatService(session).agent_message(session_id, body.content, body.sender_name)
    return ChatMessageRead.model_validate(message)


@router.post("/agents/status", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED)
async def agent_status(body: AgentStatusUpdate) -> MessageResponse:
    await get_event_bus().publish("agent.status", body.model_dump(mode="json"))
    return MessageResponse(message="accepted")
