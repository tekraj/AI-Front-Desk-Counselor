"""Turns Asterisk ARI events into Call records and domain events.

Call identity: every tracked call has a *primary channel*:
  * inbound  -> the trunk/gateway channel that entered Stasis(frontdesk,inbound)
  * outbound -> the operator leg we originated (channel id ``fd-<uuid>``)
The remote/answering leg is stored as ``peer_channel_id`` from Dial events.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from frontdesk_db.enums import (
    ACTIVE_CALL_STATUSES,
    CallDirection,
    CallStatus,
    HandledBy,
)
from frontdesk_db.models import Call
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.integrations.asterisk.ari import AriClient, get_ari
from app.integrations.event_bus import EventBus, get_event_bus
from app.repositories.call import CallRepository
from app.repositories.device import SipDeviceRepository
from app.services.telephony.calls import call_event
from app.services.telephony.devices import DeviceService

logger = get_logger(__name__)

_PJSIP_NAME = re.compile(r"^PJSIP/(?P<ext>[^-]+)-")

DIAL_FAILURES = {
    "BUSY": CallStatus.BUSY,
    "NOANSWER": CallStatus.NO_ANSWER,
    "CHANUNAVAIL": CallStatus.FAILED,
    "CONGESTION": CallStatus.FAILED,
    "CANCEL": CallStatus.CANCELLED,
}
TERMINAL_KEEP = {CallStatus.REJECTED, CallStatus.CANCELLED}


def extension_from_channel(name: str | None) -> str | None:
    if not name:
        return None
    match = _PJSIP_NAME.match(name)
    return match.group("ext") if match else None


def _now() -> datetime:
    return datetime.now(UTC)


class CallEventProcessor:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        ari: AriClient | None = None,
        events: EventBus | None = None,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.ari = ari or get_ari()
        self.events = events or get_event_bus()
        self.settings = get_settings()

    async def on_connect(self) -> None:
        """Re-sync devices and reconcile calls that ended while disconnected."""
        async with self.sessionmaker() as session:
            await DeviceService(session, self.ari).sync_all()
            try:
                live = {c["id"] for c in await self.ari.list_channels()}
            except AppError:
                return
            repo = CallRepository(session)
            for call in await repo.list_active():
                if call.channel_id not in live:
                    self._finalize(call, cause="lost_while_disconnected")
                    await session.commit()
                    await self.events.publish("call.ended", call_event(call))

    async def handle(self, event: dict[str, Any]) -> None:
        handler = getattr(self, f"_on_{event.get('type', '')}", None)
        if handler is not None:
            await handler(event)

    # ----------------------------------------------------------------- events
    async def _on_StasisStart(self, event: dict[str, Any]) -> None:
        args = event.get("args") or []
        channel = event["channel"]
        if not args or args[0] != "inbound":
            return
        async with self.sessionmaker() as session:
            repo = CallRepository(session)
            if await repo.get_by_channel(channel["id"]):
                return
            caller = channel.get("caller") or {}
            dialed = (args[1] if len(args) > 1 else "") or channel.get("dialplan", {}).get("exten")
            route_ai = self.settings.telephony_inbound_route == "ai"
            call = Call(
                direction=CallDirection.INBOUND,
                status=CallStatus.RINGING,
                handled_by=HandledBy.AI if route_ai else HandledBy.HUMAN,
                caller_number=caller.get("number") or None,
                caller_name=caller.get("name") or None,
                callee_number=dialed if dialed not in (None, "", "s") else None,
                channel_id=channel["id"],
                channel_name=channel.get("name"),
                trunk=extension_from_channel(channel.get("name")),
            )
            await repo.add(call)
            await session.commit()
            await session.refresh(call)
            targets = await SipDeviceRepository(session).ring_targets()
            ring = "&".join(f"PJSIP/{d.extension}" for d in targets)
            await self.events.publish("call.created", call_event(call))

        try:
            await self.ari.set_variable(channel["id"], "FD_CALL_ID", str(call.id))
            await self.ari.set_variable(channel["id"], "FD_RING", ring)
            await self.ari.continue_in_dialplan(
                channel["id"], context="ai-agent" if route_ai else "ring-operators"
            )
        except AppError as exc:
            logger.error("inbound_routing_failed", call_id=str(call.id), error=exc.message)
            await self.ari.hangup(channel["id"])
        logger.info("inbound_call", call_id=str(call.id), caller=call.caller_number)

    async def _on_Dial(self, event: dict[str, Any]) -> None:
        caller = event.get("caller")
        peer = event.get("peer") or {}
        if not caller:
            return
        status = event.get("dialstatus", "")
        async with self.sessionmaker() as session:
            call = await CallRepository(session).get_by_channel(caller["id"])
            if call is None or call.channel_id != caller["id"]:
                return
            changed = False
            if status == "":
                if call.direction != CallDirection.INBOUND and not call.peer_channel_id:
                    call.peer_channel_id = peer.get("id")
                    call.status = CallStatus.RINGING
                    changed = True
            elif status == "ANSWER":
                call.status = CallStatus.IN_PROGRESS
                call.answered_at = _now()
                call.peer_channel_id = peer.get("id")
                if call.direction == CallDirection.INBOUND:
                    ext = extension_from_channel(peer.get("name"))
                    call.operator_extension = ext
                    if ext:
                        device = await SipDeviceRepository(session).get_by_extension(ext)
                        if device and device.user_id:
                            call.answered_by_id = device.user_id
                else:
                    call.answered_by_id = call.initiated_by_id
                changed = True
            elif status in DIAL_FAILURES and call.direction != CallDirection.INBOUND:
                call.call_metadata = {**call.call_metadata, "dial_result": status}
                changed = True
            if changed:
                await session.commit()
                await session.refresh(call)
                await self.events.publish("call.updated", call_event(call))

    async def _on_ChannelStateChange(self, event: dict[str, Any]) -> None:
        channel = event["channel"]
        if not channel["id"].startswith("fd-") or channel["id"].startswith("fd-mon-"):
            return
        async with self.sessionmaker() as session:
            call = await CallRepository(session).get_by_channel(channel["id"])
            if call is None or call.channel_id != channel["id"]:
                return
            changed = False
            if not call.channel_name:
                call.channel_name = channel.get("name")
                changed = True
            if channel.get("state") == "Ringing" and call.status == CallStatus.INITIATED:
                call.status = CallStatus.RINGING
                call.agent_state = "operator_ringing"
                changed = True
            elif channel.get("state") == "Up" and call.agent_state != "operator_connected":
                call.agent_state = "operator_connected"
                changed = True
            if changed:
                await session.commit()
                await session.refresh(call)
                await self.events.publish("call.updated", call_event(call))

    async def _on_ChannelVarset(self, event: dict[str, Any]) -> None:
        if event.get("variable") != "FD_RECORDING" or not event.get("channel"):
            return
        async with self.sessionmaker() as session:
            call = await CallRepository(session).get_by_channel(event["channel"]["id"])
            if call and event.get("value"):
                call.recording_path = event["value"]
                await session.commit()

    async def _on_ChannelDestroyed(self, event: dict[str, Any]) -> None:
        channel = event["channel"]
        async with self.sessionmaker() as session:
            call = await CallRepository(session).get_by_channel(channel["id"])
            if call is None or call.channel_id != channel["id"]:
                return
            if call.status not in ACTIVE_CALL_STATUSES and call.status not in TERMINAL_KEEP:
                return
            self._finalize(call, cause=event.get("cause_txt"))
            await session.commit()
            await session.refresh(call)
            await self.events.publish("call.ended", call_event(call))
            logger.info("call_ended", call_id=str(call.id), status=call.status.value)

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _finalize(call: Call, cause: str | None) -> None:
        now = _now()
        call.ended_at = call.ended_at or now
        call.hangup_cause = cause
        if call.answered_at:
            call.duration_seconds = max(0, int((call.ended_at - call.answered_at).total_seconds()))
        if call.status in TERMINAL_KEEP:
            return
        if call.status == CallStatus.IN_PROGRESS:
            call.status = CallStatus.COMPLETED
        elif call.direction == CallDirection.INBOUND:
            call.status = CallStatus.MISSED
        else:
            dial_result = call.call_metadata.get("dial_result")
            if dial_result in DIAL_FAILURES:
                call.status = DIAL_FAILURES[dial_result]
            elif call.agent_state == "operator_connected":
                call.status = CallStatus.CANCELLED
            else:
                call.status = CallStatus.NO_ANSWER
