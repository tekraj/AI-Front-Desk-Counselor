from __future__ import annotations

import uuid
from datetime import datetime

from frontdesk_db.enums import (
    CallDirection,
    CallStatus,
    DeviceType,
    HandledBy,
    TranscriptSpeaker,
)
from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel
from app.schemas.user import UserSummary


class CallRead(ORMModel):
    id: uuid.UUID
    direction: CallDirection
    status: CallStatus
    handled_by: HandledBy
    caller_number: str | None
    caller_name: str | None
    callee_number: str | None
    callee_name: str | None
    operator_extension: str | None
    trunk: str | None
    initiated_by: UserSummary | None
    answered_by: UserSummary | None
    started_at: datetime
    answered_at: datetime | None
    ended_at: datetime | None
    duration_seconds: int | None
    hangup_cause: str | None
    has_recording: bool = False
    agent_state: str | None
    notes: str | None
    created_at: datetime


class TranscriptSegmentRead(ORMModel):
    id: uuid.UUID
    call_id: uuid.UUID
    speaker: TranscriptSpeaker
    text: str
    is_final: bool
    language: str | None
    start_ms: int | None
    end_ms: int | None
    created_at: datetime


class CallDetail(CallRead):
    transcript: list[TranscriptSegmentRead] = []


class OutboundCallRequest(BaseModel):
    destination: str = Field(..., min_length=2, max_length=32)
    device_id: uuid.UUID | None = Field(
        None, description="Your device to ring first; defaults to your browser softphone"
    )
    trunk_device_id: uuid.UUID | None = Field(
        None, description="Gateway/trunk to use; defaults to the default outbound gateway"
    )

    @field_validator("destination")
    @classmethod
    def _normalise(cls, v: str) -> str:
        cleaned = "".join(ch for ch in v if ch.isdigit() or ch == "+")
        if cleaned.count("+") > 1 or ("+" in cleaned and not cleaned.startswith("+")):
            raise ValueError("Invalid phone number")
        if len(cleaned.lstrip("+")) < 2:
            raise ValueError("Invalid phone number")
        return cleaned


class CallNotesUpdate(BaseModel):
    notes: str | None = Field(None, max_length=5000)


class CallStats(BaseModel):
    active: int
    ringing: int
    today_total: int
    today_inbound: int
    today_outbound: int
    today_missed: int
    avg_duration_seconds: float | None


# -------------------------------------------------------------------- devices
class SipDeviceRead(ORMModel):
    id: uuid.UUID
    extension: str
    name: str
    device_type: DeviceType
    user: UserSummary | None
    is_active: bool
    is_default_outbound: bool
    ring_on_inbound: bool
    description: str | None
    last_synced_at: datetime | None
    sync_error: str | None
    created_at: datetime
    registration: str | None = None  # live state from Asterisk


class SipDeviceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    device_type: DeviceType
    user_id: uuid.UUID | None = None
    extension: str | None = Field(None, pattern=r"^[A-Za-z0-9_-]{2,32}$")
    is_default_outbound: bool = False
    ring_on_inbound: bool = True
    description: str | None = Field(None, max_length=2000)


class SipDeviceUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    user_id: uuid.UUID | None = None
    is_active: bool | None = None
    is_default_outbound: bool | None = None
    ring_on_inbound: bool | None = None
    description: str | None = Field(None, max_length=2000)


class SipCredentials(BaseModel):
    device_id: uuid.UUID
    extension: str
    username: str
    password: str
    domain: str
    sip_uri: str
    ws_url: str | None
    transport_hint: str
    display_name: str
    ice_servers: list[str]


class TelephonyStatus(BaseModel):
    enabled: bool
    ari_connected: bool
    asterisk_version: str | None
    registered_devices: int
    total_devices: int
    gateways: list[SipDeviceRead]
    default_outbound_gateway: str | None
