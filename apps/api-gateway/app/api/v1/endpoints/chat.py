from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from frontdesk_db.enums import ChatStatus
from frontdesk_db.models import User

from app.api.deps import DbSession, require
from app.core.permissions import Permission
from app.schemas.chat import (
    ChatAssign,
    ChatMessageCreate,
    ChatMessageRead,
    ChatSessionRead,
    ChatStats,
)
from app.schemas.common import Page
from app.services.chat import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])

Reader = Annotated[User, Depends(require(Permission.CHAT_READ))]
Responder = Annotated[User, Depends(require(Permission.CHAT_RESPOND))]


@router.get("/stats", response_model=ChatStats)
async def chat_stats(session: DbSession, user: Reader) -> ChatStats:
    return await ChatService(session).stats(user)


@router.get("/sessions", response_model=Page[ChatSessionRead])
async def list_sessions(
    session: DbSession,
    user: Reader,
    status_: Annotated[ChatStatus | None, Query(alias="status")] = None,
    mine: bool = False,
    unassigned: bool = False,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 30,
) -> Page[ChatSessionRead]:
    items, total = await ChatService(session).list(
        status=status_,
        mine_user=user if mine else None,
        unassigned=unassigned,
        search=search,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Page.build([ChatSessionRead.model_validate(c) for c in items], total, page, page_size)


@router.get("/sessions/{session_id}", response_model=ChatSessionRead)
async def get_session(session_id: uuid.UUID, session: DbSession, _: Reader) -> ChatSessionRead:
    return ChatSessionRead.model_validate(await ChatService(session).get(session_id))


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageRead])
async def list_messages(
    session_id: uuid.UUID,
    session: DbSession,
    _: Reader,
    before: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ChatMessageRead]:
    service = ChatService(session)
    await service.get(session_id)
    messages = await service.history(session_id, before=before, limit=limit)
    return [ChatMessageRead.model_validate(m) for m in messages]


@router.post(
    "/sessions/{session_id}/messages",
    response_model=ChatMessageRead,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    session_id: uuid.UUID, body: ChatMessageCreate, session: DbSession, user: Responder
) -> ChatMessageRead:
    message = await ChatService(session).staff_message(session_id, user, body.content)
    return ChatMessageRead.model_validate(message)


@router.post("/sessions/{session_id}/assign", response_model=ChatSessionRead)
async def assign_session(
    session_id: uuid.UUID, body: ChatAssign, session: DbSession, user: Responder
) -> ChatSessionRead:
    chat = await ChatService(session).assign(session_id, user, body.user_id)
    return ChatSessionRead.model_validate(chat)


@router.post("/sessions/{session_id}/close", response_model=ChatSessionRead)
async def close_session(
    session_id: uuid.UUID, session: DbSession, user: Responder
) -> ChatSessionRead:
    return ChatSessionRead.model_validate(await ChatService(session).close(session_id, user))
