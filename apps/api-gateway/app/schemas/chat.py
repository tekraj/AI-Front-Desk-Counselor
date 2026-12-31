from __future__ import annotations

import uuid
from datetime import datetime

from frontdesk_db.enums import ChatSenderType, ChatStatus, HandledBy
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import ORMModel
from app.schemas.user import UserSummary

MAX_MESSAGE_LENGTH = 4000


def _clean_content(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("Message must not be empty")
    return v


class ChatMessageRead(ORMModel):
    id: uuid.UUID
    session_id: uuid.UUID
    sender_type: ChatSenderType
    sender_user_id: uuid.UUID | None
    sender_name: str | None
    content: str
    created_at: datetime


class ChatSessionRead(ORMModel):
    id: uuid.UUID
    visitor_name: str | None
    visitor_email: str | None
    visitor_phone: str | None
    source_site: str | None
    source_url: str | None
    language: str
    status: ChatStatus
    handled_by: HandledBy
    assigned_to: UserSummary | None
    last_message_at: datetime
    last_message_preview: str | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ChatMessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LENGTH)

    _clean = field_validator("content")(_clean_content)


class ChatAssign(BaseModel):
    user_id: uuid.UUID | None = Field(
        None, description="Assignee; omit to assign the session to yourself"
    )


class ChatStats(BaseModel):
    waiting: int
    active: int
    closed_today: int
    mine: int


# ---------------------------------------------------------------- public widget
class PublicChatStart(BaseModel):
    visitor_name: str | None = Field(None, max_length=200)
    visitor_email: EmailStr | None = None
    visitor_phone: str | None = Field(None, pattern=r"^\+?[0-9 ()-]{6,20}$")
    site: str | None = Field(None, max_length=255, description="Site key / hostname")
    page_url: str | None = Field(None, max_length=2048)
    language: str = Field("en", pattern=r"^[a-z]{2}$")
    initial_message: str | None = Field(None, max_length=MAX_MESSAGE_LENGTH)


class RealtimeCredentials(BaseModel):
    url: str
    token: str
    channel: str
    subscription_token: str
    expires_in: int


class PublicChatStarted(BaseModel):
    session_id: uuid.UUID
    visitor_token: str
    status: ChatStatus
    realtime: RealtimeCredentials | None


class PublicChatMessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LENGTH)

    _clean = field_validator("content")(_clean_content)
