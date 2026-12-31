"""Enumerations persisted in the database (stored as VARCHAR + CHECK)."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    """User roles. The role -> permission mapping is business policy and lives
    in the API gateway (app/core/permissions.py), not in this package."""

    ADMIN = "admin"
    SUPERVISOR = "supervisor"
    OPERATOR = "operator"
    VIEWER = "viewer"


class UserStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class DocumentStatus(StrEnum):
    UPLOADING = "uploading"
    UPLOADED = "uploaded"
    FAILED = "failed"


class ChatStatus(StrEnum):
    WAITING = "waiting"
    ACTIVE = "active"
    CLOSED = "closed"


class ChatSenderType(StrEnum):
    VISITOR = "visitor"
    STAFF = "staff"
    AGENT = "agent"
    SYSTEM = "system"


class HandledBy(StrEnum):
    HUMAN = "human"
    AI = "ai"


class CallDirection(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"
    INTERNAL = "internal"


class CallStatus(StrEnum):
    INITIATED = "initiated"
    RINGING = "ringing"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    MISSED = "missed"
    REJECTED = "rejected"
    BUSY = "busy"
    NO_ANSWER = "no_answer"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_active(self) -> bool:
        return self in ACTIVE_CALL_STATUSES


ACTIVE_CALL_STATUSES = frozenset({CallStatus.INITIATED, CallStatus.RINGING, CallStatus.IN_PROGRESS})


class TranscriptSpeaker(StrEnum):
    CALLER = "caller"
    CALLEE = "callee"
    OPERATOR = "operator"
    AGENT = "agent"
    SYSTEM = "system"


class DeviceType(StrEnum):
    WEBRTC = "webrtc"  # browser softphone (portal)
    SOFTPHONE = "softphone"  # desktop SIP client
    MOBILE = "mobile"  # SIP app on a mobile phone (Linphone, Zoiper, ...)
    GATEWAY = "gateway"  # GSM-to-SIP gateway / Android SIM bridge / SIP trunk device
