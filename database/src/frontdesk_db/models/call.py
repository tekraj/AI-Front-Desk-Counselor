from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from frontdesk_db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum, utcnow
from frontdesk_db.enums import CallDirection, CallStatus, HandledBy, TranscriptSpeaker
from frontdesk_db.models.user import User


class Call(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A phone call tracked from Asterisk ARI events."""

    __tablename__ = "calls"
    __table_args__ = (Index("ix_calls_status_started", "status", "started_at"),)

    direction: Mapped[CallDirection] = mapped_column(
        str_enum(CallDirection, "call_direction"), nullable=False, index=True
    )
    status: Mapped[CallStatus] = mapped_column(
        str_enum(CallStatus, "call_status"), nullable=False, default=CallStatus.INITIATED
    )
    handled_by: Mapped[HandledBy] = mapped_column(
        str_enum(HandledBy, "call_handled_by"), nullable=False, default=HandledBy.HUMAN, index=True
    )
    caller_number: Mapped[str | None] = mapped_column(String(64), index=True)
    caller_name: Mapped[str | None] = mapped_column(String(200))
    callee_number: Mapped[str | None] = mapped_column(String(64), index=True)
    callee_name: Mapped[str | None] = mapped_column(String(200))
    operator_extension: Mapped[str | None] = mapped_column(String(32))
    trunk: Mapped[str | None] = mapped_column(String(64))

    initiated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    answered_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    channel_id: Mapped[str | None] = mapped_column(String(128), unique=True)
    peer_channel_id: Mapped[str | None] = mapped_column(String(128), index=True)
    channel_name: Mapped[str | None] = mapped_column(String(255))

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    hangup_cause: Mapped[str | None] = mapped_column(String(64))
    recording_path: Mapped[str | None] = mapped_column(String(1024))
    agent_state: Mapped[str | None] = mapped_column(String(64))
    notes: Mapped[str | None] = mapped_column(Text)
    call_metadata: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    initiated_by: Mapped[User | None] = relationship(foreign_keys=[initiated_by_id], lazy="joined")
    answered_by: Mapped[User | None] = relationship(foreign_keys=[answered_by_id], lazy="joined")


class CallTranscriptSegment(UUIDPrimaryKeyMixin, Base):
    """Live/final transcription segments (produced by the future voice gateway)."""

    __tablename__ = "call_transcript_segments"
    __table_args__ = (Index("ix_call_transcript_call_created", "call_id", "created_at"),)

    call_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("calls.id", ondelete="CASCADE"), nullable=False
    )
    speaker: Mapped[TranscriptSpeaker] = mapped_column(
        str_enum(TranscriptSpeaker, "transcript_speaker"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    is_final: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    language: Mapped[str | None] = mapped_column(String(8))
    start_ms: Mapped[int | None] = mapped_column(Integer)
    end_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
