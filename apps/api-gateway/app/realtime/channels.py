"""Centrifugo channel naming and channel-level authorization.

Every channel lives in a namespace configured in
infrastructure/centrifugo/config.json. Subscriptions always need a
gateway-issued subscription token, so this module is the single place that
decides who may listen to what.
"""

from __future__ import annotations

import re
import uuid
from typing import Literal

from app.core.permissions import Permission

DASHBOARD = "dashboard:events"
CHAT_INBOX = "chat:inbox"
CALLS = "calls:events"
AGENTS = "agents:status"


def chat_session(session_id: uuid.UUID | str) -> str:
    return f"chat:session_{session_id}"


def call_monitor(call_id: uuid.UUID | str) -> str:
    return f"monitor:call_{call_id}"


def user_channel(user_id: uuid.UUID | str) -> str:
    return f"user:{user_id}"


_UUID = r"[0-9a-fA-F-]{32,36}"
_RULES: list[tuple[re.Pattern[str], Permission | None]] = [
    (re.compile(rf"^{re.escape(DASHBOARD)}$"), Permission.DASHBOARD_READ),
    (re.compile(rf"^{re.escape(CHAT_INBOX)}$"), Permission.CHAT_READ),
    (re.compile(rf"^chat:session_{_UUID}$"), Permission.CHAT_READ),
    (re.compile(rf"^{re.escape(CALLS)}$"), Permission.CALLS_READ),
    (re.compile(rf"^monitor:call_{_UUID}$"), Permission.CALLS_MONITOR),
    (re.compile(rf"^{re.escape(AGENTS)}$"), Permission.DASHBOARD_READ),
]


def required_permission(channel: str, user_id: str) -> Permission | Literal[False] | None:
    """Return the permission required for ``channel``.

    ``None``  -> allowed without extra permission (own personal channel)
    ``False`` -> channel is unknown or forbidden
    """
    if channel == user_channel(user_id):
        return None
    for pattern, permission in _RULES:
        if pattern.match(channel):
            return permission
    return False
