"""Maps domain events to the Centrifugo channels that should receive them.

Kept apart from business services: services emit domain events only, and
fan-out policy is decided here.
"""

from __future__ import annotations

from collections.abc import Callable

from app.integrations.event_bus import DomainEvent
from app.realtime import channels as ch

Router = Callable[[DomainEvent], list[str]]


def _chat_session(_: DomainEvent) -> list[str]:
    # Staff-only: the payload includes the assignee. Visitors receive
    # ``chat.session.status`` on their session channel instead.
    return [ch.CHAT_INBOX, ch.DASHBOARD]


def _chat_session_status(e: DomainEvent) -> list[str]:
    return [ch.chat_session(e.data["session_id"])]


def _chat_message(e: DomainEvent) -> list[str]:
    return [ch.chat_session(e.data["session_id"]), ch.CHAT_INBOX]


def _call(e: DomainEvent) -> list[str]:
    targets = [ch.CALLS, ch.DASHBOARD, ch.call_monitor(e.data["id"])]
    for key in ("initiated_by_id", "answered_by_id"):
        if e.data.get(key):
            targets.append(ch.user_channel(e.data[key]))
    return targets


def _transcript(e: DomainEvent) -> list[str]:
    return [ch.call_monitor(e.data["call_id"])]


def _dashboard(_: DomainEvent) -> list[str]:
    return [ch.DASHBOARD]


def _agent(e: DomainEvent) -> list[str]:
    targets = [ch.AGENTS, ch.DASHBOARD]
    if e.data.get("call_id"):
        targets.append(ch.call_monitor(e.data["call_id"]))
    return targets


def _user_notification(e: DomainEvent) -> list[str]:
    return [ch.user_channel(e.data["user_id"])]


ROUTES: dict[str, Router] = {
    "chat.session.created": _chat_session,
    "chat.session.updated": _chat_session,
    "chat.session.status": _chat_session_status,
    "chat.message.created": _chat_message,
    "call.created": _call,
    "call.updated": _call,
    "call.ended": _call,
    "call.transcript": _transcript,
    "document.created": _dashboard,
    "document.deleted": _dashboard,
    "user.created": _dashboard,
    "user.updated": _dashboard,
    "agent.status": _agent,
    "notification.user": _user_notification,
}


def channels_for(event: DomainEvent) -> list[str]:
    router = ROUTES.get(event.type)
    if router is None:
        return []
    # preserve order, drop duplicates
    return list(dict.fromkeys(router(event)))
