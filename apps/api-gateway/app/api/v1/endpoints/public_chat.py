"""Public (unauthenticated) endpoints for the website chat widget.

Visitors authenticate follow-up requests with the opaque ``X-Visitor-Token``
returned when the session starts. Requests are rate limited per IP and the
Origin header is checked against PUBLIC_CHAT_ALLOWED_ORIGINS.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Request, status

from app.api.deps import DbSession, client_ip
from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, ServiceUnavailableError
from app.core.rate_limit import enforce_rate_limit
from app.schemas.chat import (
    ChatMessageRead,
    PublicChatMessageCreate,
    PublicChatStart,
    PublicChatStarted,
    RealtimeCredentials,
)
from app.services.chat import ChatService
from app.services.realtime import RealtimeService

router = APIRouter(prefix="/public/chat", tags=["public-chat"])

VisitorToken = Annotated[str | None, Header(alias="X-Visitor-Token")]


async def _guard(request: Request) -> str | None:
    settings = get_settings()
    if not settings.public_chat_enabled:
        raise ServiceUnavailableError("Live chat is currently disabled", code="chat_disabled")
    origin = request.headers.get("origin")
    allowed = settings.public_chat_allowed_origins
    if origin and "*" not in allowed and origin not in allowed:
        raise ForbiddenError("This website is not allowed to use the chat", code="origin_forbidden")
    ip = client_ip(request) or "unknown"
    await enforce_rate_limit(f"public_chat:{ip}", settings.public_chat_rate_limit_per_minute, 60)
    return origin


def _realtime(session_id: uuid.UUID) -> RealtimeCredentials | None:
    if not get_settings().centrifugo_token_hmac_secret.get_secret_value():
        return None
    return RealtimeService().visitor_credentials(str(session_id))


@router.post("/sessions", response_model=PublicChatStarted, status_code=status.HTTP_201_CREATED)
async def start_session(
    body: PublicChatStart, request: Request, session: DbSession
) -> PublicChatStarted:
    origin = await _guard(request)
    chat, token = await ChatService(session).start_public_session(
        body, origin=origin, ip=client_ip(request), user_agent=request.headers.get("user-agent")
    )
    return PublicChatStarted(
        session_id=chat.id, visitor_token=token, status=chat.status, realtime=_realtime(chat.id)
    )


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageRead])
async def visitor_messages(
    session_id: uuid.UUID,
    request: Request,
    session: DbSession,
    x_visitor_token: VisitorToken = None,
) -> list[ChatMessageRead]:
    await _guard(request)
    service = ChatService(session)
    chat = await service.get_for_visitor(session_id, x_visitor_token)
    return [ChatMessageRead.model_validate(m) for m in await service.history(chat.id, limit=200)]


@router.post(
    "/sessions/{session_id}/messages",
    response_model=ChatMessageRead,
    status_code=status.HTTP_201_CREATED,
)
async def visitor_send(
    session_id: uuid.UUID,
    body: PublicChatMessageCreate,
    request: Request,
    session: DbSession,
    x_visitor_token: VisitorToken = None,
) -> ChatMessageRead:
    await _guard(request)
    service = ChatService(session)
    chat = await service.get_for_visitor(session_id, x_visitor_token)
    return ChatMessageRead.model_validate(await service.visitor_message(chat, body.content))


@router.post("/sessions/{session_id}/realtime-token", response_model=RealtimeCredentials)
async def visitor_realtime_token(
    session_id: uuid.UUID,
    request: Request,
    session: DbSession,
    x_visitor_token: VisitorToken = None,
) -> RealtimeCredentials:
    await _guard(request)
    chat = await ChatService(session).get_for_visitor(session_id, x_visitor_token)
    creds = _realtime(chat.id)
    if creds is None:
        raise ServiceUnavailableError("Realtime is not configured")
    return creds


@router.post("/sessions/{session_id}/close", status_code=status.HTTP_204_NO_CONTENT)
async def visitor_close(
    session_id: uuid.UUID,
    request: Request,
    session: DbSession,
    x_visitor_token: VisitorToken = None,
) -> None:
    await _guard(request)
    service = ChatService(session)
    chat = await service.get_for_visitor(session_id, x_visitor_token)
    await service.visitor_close(chat)
