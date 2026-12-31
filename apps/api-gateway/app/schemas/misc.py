from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from frontdesk_db.enums import HandledBy, TranscriptSpeaker
from pydantic import BaseModel, Field


# ----------------------------------------------------------------- realtime
class RealtimeTokenResponse(BaseModel):
    url: str
    token: str
    expires_in: int


class SubscriptionTokenRequest(BaseModel):
    channel: str = Field(..., min_length=3, max_length=255)


class SubscriptionTokenResponse(BaseModel):
    channel: str
    token: str
    expires_in: int


# -------------------------------------------------------------------- speech
class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    voice: str | None = Field(None, max_length=64)
    speed: float = Field(1.0, ge=0.5, le=2.0)
    language: str = Field("en", pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    provider: str | None = Field(None, max_length=32)


class STTSegment(BaseModel):
    start: float
    end: float
    text: str


class STTResponse(BaseModel):
    text: str
    language: str | None
    duration: float | None
    provider: str
    segments: list[STTSegment] = []


# ------------------------------------------------------------------ internal
class InternalTranscriptCreate(BaseModel):
    speaker: TranscriptSpeaker
    text: str = Field(..., min_length=1, max_length=10000)
    is_final: bool = True
    language: str | None = Field(None, max_length=8)
    start_ms: int | None = Field(None, ge=0)
    end_ms: int | None = Field(None, ge=0)


class InternalCallStatusUpdate(BaseModel):
    handled_by: HandledBy | None = None
    agent_state: str | None = Field(None, max_length=64)
    metadata: dict[str, Any] | None = None


class InternalChatMessage(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)
    sender_name: str | None = Field("AI Counselor", max_length=200)


class AgentStatusUpdate(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=100)
    status: Literal["online", "offline", "busy", "error"]
    detail: str | None = Field(None, max_length=1000)
    call_id: uuid.UUID | None = None
    chat_session_id: uuid.UUID | None = None


# ----------------------------------------------------------------- dashboard
class TimeSeriesPoint(BaseModel):
    date: str
    inbound: int = 0
    outbound: int = 0
    missed: int = 0


class ServiceHealth(BaseModel):
    name: str
    status: Literal["up", "down", "degraded", "disabled"]
    latency_ms: float | None = None
    detail: str | None = None


class DashboardSummary(BaseModel):
    users_total: int
    users_active: int
    users_by_role: dict[str, int]
    documents_total: int
    documents_size_bytes: int
    documents_recent: int
    calls_active: int
    calls_ringing: int
    calls_today: int
    calls_missed_today: int
    calls_series: list[TimeSeriesPoint]
    chats_waiting: int
    chats_active: int
    recent_calls: list[Any]
    generated_at: datetime


class HealthReport(BaseModel):
    status: Literal["ok", "degraded", "down"]
    version: str
    environment: str
    services: list[ServiceHealth]
