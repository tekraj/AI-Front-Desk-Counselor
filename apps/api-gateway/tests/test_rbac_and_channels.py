"""Unit tests: role permissions, realtime channel authorisation and fan-out routing."""

from __future__ import annotations

import uuid

from frontdesk_db.enums import Role

from app.core.permissions import Permission, has_permission, permissions_for
from app.integrations.event_bus import DomainEvent
from app.realtime import channels as ch
from app.realtime.routing import channels_for


def test_admin_has_every_permission() -> None:
    assert permissions_for(Role.ADMIN) == frozenset(Permission)


def test_viewer_is_read_only() -> None:
    perms = permissions_for(Role.VIEWER)
    assert Permission.DASHBOARD_READ in perms
    for p in (
        Permission.USERS_WRITE,
        Permission.DOCUMENTS_WRITE,
        Permission.DOCUMENTS_DELETE,
        Permission.CALLS_MAKE,
        Permission.CALLS_MONITOR,
        Permission.DEVICES_MANAGE,
    ):
        assert p not in perms


def test_operator_can_call_but_not_administer() -> None:
    assert has_permission(Role.OPERATOR, Permission.CALLS_MAKE)
    assert has_permission(Role.OPERATOR, Permission.CHAT_RESPOND)
    assert not has_permission(Role.OPERATOR, Permission.USERS_WRITE)
    assert not has_permission(Role.OPERATOR, Permission.DEVICES_MANAGE)


def test_monitoring_restricted_to_supervisors() -> None:
    assert has_permission(Role.SUPERVISOR, Permission.CALLS_MONITOR)
    assert not has_permission(Role.OPERATOR, Permission.CALLS_MONITOR)


def test_channel_permissions() -> None:
    me, other = str(uuid.uuid4()), str(uuid.uuid4())
    call_id = uuid.uuid4()
    assert ch.required_permission(ch.user_channel(me), me) is None
    assert ch.required_permission(ch.user_channel(other), me) is False
    assert ch.required_permission(ch.call_monitor(call_id), me) == Permission.CALLS_MONITOR
    assert ch.required_permission(ch.CHAT_INBOX, me) == Permission.CHAT_READ
    assert ch.required_permission("chat:session_not-a-uuid", me) is False
    assert ch.required_permission("secret:anything", me) is False


def test_call_events_fan_out() -> None:
    call_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    event = DomainEvent(type="call.updated", data={"id": call_id, "answered_by_id": user_id})
    assert channels_for(event) == [
        ch.CALLS,
        ch.DASHBOARD,
        ch.call_monitor(call_id),
        ch.user_channel(user_id),
    ]


def test_full_chat_session_payload_never_reaches_visitor_channel() -> None:
    """The session payload names the assigned staff member; visitors only get status."""
    sid = str(uuid.uuid4())
    full = DomainEvent(type="chat.session.updated", data={"id": sid, "session_id": sid})
    assert ch.chat_session(sid) not in channels_for(full)
    status = DomainEvent(type="chat.session.status", data={"session_id": sid, "status": "closed"})
    assert channels_for(status) == [ch.chat_session(sid)]


def test_transcripts_only_go_to_monitor_channel() -> None:
    call_id = str(uuid.uuid4())
    event = DomainEvent(type="call.transcript", data={"call_id": call_id})
    assert channels_for(event) == [ch.call_monitor(call_id)]


def test_unknown_events_are_not_broadcast() -> None:
    assert channels_for(DomainEvent(type="something.else", data={})) == []
