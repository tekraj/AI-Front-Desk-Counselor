from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from frontdesk_db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum, utcnow
from frontdesk_db.enums import ChatSenderType, ChatStatus, HandledBy
from frontdesk_db.models.user import User


class ChatSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A conversation started from a college website widget."""

    __tablename__ = "chat_sessions"

    visitor_name: Mapped[str | None] = mapped_column(String(200))
    visitor_email: Mapped[str | None] = mapped_column(String(320))
    visitor_phone: Mapped[str | None] = mapped_column(String(32))
    visitor_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_site: Mapped[str | None] = mapped_column(String(255), index=True)
    source_url: Mapped[str | None] = mapped_column(String(2048))
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    status: Mapped[ChatStatus] = mapped_column(
        str_enum(ChatStatus, "chat_status"), default=ChatStatus.WAITING, nullable=False, index=True
    )
    handled_by: Mapped[HandledBy] = mapped_column(
        str_enum(HandledBy, "chat_handled_by"), default=HandledBy.HUMAN, nullable=False
    )
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    last_message_preview: Mapped[str | None] = mapped_column(String(200))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    client_metadata: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    assigned_to: Mapped[User | None] = relationship(lazy="joined")


class ChatMessage(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "chat_messages"
    __table_args__ = (Index("ix_chat_messages_session_created", "session_id", "created_at"),)

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False
    )
    sender_type: Mapped[ChatSenderType] = mapped_column(
        str_enum(ChatSenderType, "chat_sender_type"), nullable=False
    )
    sender_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    sender_name: Mapped[str | None] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
