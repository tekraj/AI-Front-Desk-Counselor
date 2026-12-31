"""Call control (click-to-call, hangup, reject, supervisor listen-in) and
call history. Media flows through Asterisk; this service only orchestrates.
"""

from __future__ import annotations

import builtins
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

from frontdesk_db.enums import (
    ACTIVE_CALL_STATUSES,
    CallDirection,
    CallStatus,
    DeviceType,
    HandledBy,
)
from frontdesk_db.models import Call, CallTranscriptSegment, SipDevice, User
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    UnprocessableError,
)
from app.core.logging import get_logger
from app.core.permissions import Permission, has_permission
from app.core.rate_limit import enforce_rate_limit
from app.integrations.asterisk.ari import AriClient, get_ari
from app.integrations.event_bus import EventBus, get_event_bus
from app.repositories.call import CallRepository, TranscriptRepository
from app.repositories.device import SipDeviceRepository
from app.schemas.call import CallRead, CallStats, OutboundCallRequest, TranscriptSegmentRead
from app.schemas.misc import InternalCallStatusUpdate, InternalTranscriptCreate
from app.services.telephony.devices import DeviceService
from app.services.telephony.policy import check_destination

logger = get_logger(__name__)


def call_event(call: Call) -> dict[str, object]:
    data = CallRead.model_validate(call).model_dump(mode="json")
    data["has_recording"] = bool(call.recording_path)
    data["initiated_by_id"] = str(call.initiated_by_id) if call.initiated_by_id else None
    data["answered_by_id"] = str(call.answered_by_id) if call.answered_by_id else None
    return data


def to_read(call: Call) -> CallRead:
    item = CallRead.model_validate(call)
    item.has_recording = bool(call.recording_path)
    return item


class CallService:
    def __init__(
        self,
        session: AsyncSession,
        ari: AriClient | None = None,
        events: EventBus | None = None,
    ) -> None:
        self.session = session
        self.calls = CallRepository(session)
        self.transcripts = TranscriptRepository(session)
        self.devices = SipDeviceRepository(session)
        self.ari = ari or get_ari()
        self.events = events or get_event_bus()
        self.settings = get_settings()

    def _require_enabled(self) -> None:
        if not self.settings.telephony_enabled:
            raise ServiceUnavailableError("Telephony is disabled", code="telephony_disabled")

    # ---------------------------------------------------------------- queries
    async def get(self, call_id: uuid.UUID) -> Call:
        call = await self.calls.get(call_id)
        if call is None:
            raise NotFoundError("Call not found")
        return call

    async def list(self, **filters: object) -> tuple[Sequence[Call], int]:
        return await self.calls.search(**filters)  # type: ignore[arg-type]

    async def active(self, handled_by: HandledBy | None = None) -> builtins.list[Call]:
        return await self.calls.list_active(handled_by)

    async def transcript(self, call_id: uuid.UUID) -> builtins.list[CallTranscriptSegment]:
        return await self.transcripts.list_for_call(call_id)

    async def stats(self) -> CallStats:
        today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        rows = await self.calls.list_since(today)
        return CallStats(
            active=await self.calls.count_by_status([CallStatus.IN_PROGRESS]),
            ringing=await self.calls.count_by_status([CallStatus.RINGING, CallStatus.INITIATED]),
            today_total=len(rows),
            today_inbound=sum(1 for _, d, _ in rows if d == CallDirection.INBOUND),
            today_outbound=sum(1 for _, d, _ in rows if d == CallDirection.OUTBOUND),
            today_missed=sum(1 for _, _, s in rows if s == CallStatus.MISSED),
            avg_duration_seconds=await self.calls.avg_duration_since(today - timedelta(days=30)),
        )

    def recording_file(self, call: Call) -> Path:
        if not call.recording_path:
            raise NotFoundError("No recording for this call")
        root = self.settings.recordings_dir.resolve()
        path = (root / call.recording_path).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise NotFoundError("Recording file is not available")
        return path

    # ---------------------------------------------------------------- control
    async def place_outbound(self, user: User, req: OutboundCallRequest) -> Call:
        self._require_enabled()
        await enforce_rate_limit(
            f"outbound:{user.id}", self.settings.outbound_calls_per_user_per_minute, 60
        )
        device = await self._caller_device(user, req.device_id)
        await self._ensure_online(device)
        internal_target = await self.devices.get_by_extension(req.destination)
        destination = check_destination(req.destination, internal=internal_target is not None)

        trunk_name: str | None = None
        if internal_target is None:
            trunk_name = await self._outbound_trunk(req.trunk_device_id)

        channel_id = f"fd-{uuid.uuid4().hex}"
        call = Call(
            direction=CallDirection.INTERNAL if internal_target else CallDirection.OUTBOUND,
            status=CallStatus.INITIATED,
            handled_by=HandledBy.HUMAN,
            caller_number=device.extension,
            caller_name=user.full_name,
            callee_number=destination,
            callee_name=internal_target.name if internal_target else None,
            operator_extension=device.extension,
            trunk=trunk_name,
            initiated_by_id=user.id,
            channel_id=channel_id,
        )
        await self.calls.add(call)
        await self.session.commit()
        await self.session.refresh(call)
        await self.events.publish("call.created", call_event(call))

        try:
            await self.ari.originate(
                endpoint=f"PJSIP/{device.extension}",
                context="outbound-gated",
                extension=destination,
                channel_id=channel_id,
                caller_id=f'"{destination}" <{destination}>',
                ring_timeout=self.settings.telephony_originate_timeout,
                variables={
                    "FD_CALL_ID": str(call.id),
                    "FD_TRUNK": trunk_name or "",
                },
            )
        except AppError as exc:
            call.status = CallStatus.FAILED
            call.ended_at = datetime.now(UTC)
            call.hangup_cause = "originate_failed"
            await self.session.commit()
            await self.events.publish("call.ended", call_event(call))
            logger.warning("originate_failed", call_id=str(call.id), error=exc.message)
            raise
        logger.info(
            "outbound_call_placed",
            call_id=str(call.id),
            user_id=str(user.id),
            extension=device.extension,
            trunk=call.trunk,
        )
        return call

    async def hangup(self, call_id: uuid.UUID, actor: User) -> Call:
        self._require_enabled()
        call = await self.get(call_id)
        self._ensure_participant_or_controller(call, actor)
        if call.status not in ACTIVE_CALL_STATUSES:
            raise ConflictError("Call is not active", code="call_not_active")
        for channel in (call.channel_id, call.peer_channel_id):
            if channel:
                await self.ari.hangup(channel)
        logger.info("call_hangup_requested", call_id=str(call.id), by=str(actor.id))
        return call

    async def reject(self, call_id: uuid.UUID, actor: User) -> Call:
        self._require_enabled()
        call = await self.get(call_id)
        if call.direction != CallDirection.INBOUND or call.status != CallStatus.RINGING:
            raise ConflictError(
                "Only ringing inbound calls can be rejected", code="call_not_ringing"
            )
        call.status = CallStatus.REJECTED
        call.call_metadata = {**call.call_metadata, "rejected_by": str(actor.id)}
        await self.session.commit()
        if call.channel_id:
            await self.ari.hangup(call.channel_id, reason="busy")
        logger.info("call_rejected", call_id=str(call.id), by=str(actor.id))
        await self.events.publish("call.updated", call_event(call))
        return call

    async def monitor(
        self, call_id: uuid.UUID, actor: User, device_id: uuid.UUID | None = None
    ) -> dict[str, str]:
        """Ring the supervisor's device and connect it to a listen-only spy (ChanSpy)."""
        self._require_enabled()
        call = await self.get(call_id)
        if call.status != CallStatus.IN_PROGRESS or not call.channel_name:
            raise ConflictError("Only connected calls can be monitored", code="call_not_connected")
        device = await self._caller_device(actor, device_id)
        await self._ensure_online(device)
        monitor_channel = f"fd-mon-{uuid.uuid4().hex}"
        await self.ari.originate(
            endpoint=f"PJSIP/{device.extension}",
            context="monitor",
            extension="s",
            channel_id=monitor_channel,
            caller_id=f'"Monitor {call.caller_number or ""}" <{device.extension}>',
            variables={"FD_SPY_TARGET": call.channel_name, "FD_CALL_ID": str(call.id)},
            ring_timeout=30,
        )
        logger.info(
            "call_monitor_started",
            call_id=str(call.id),
            supervisor=str(actor.id),
            extension=device.extension,
        )
        call.call_metadata = {
            **call.call_metadata,
            "monitored_by": [*call.call_metadata.get("monitored_by", []), str(actor.id)],
        }
        await self.session.commit()
        return {"monitor_channel_id": monitor_channel, "extension": device.extension}

    async def stop_monitor(self, monitor_channel_id: str) -> None:
        if not monitor_channel_id.startswith("fd-mon-"):
            raise UnprocessableError("Not a monitoring channel")
        await self.ari.hangup(monitor_channel_id)

    async def update_notes(self, call_id: uuid.UUID, notes: str | None) -> Call:
        call = await self.get(call_id)
        call.notes = notes
        await self.session.commit()
        return call

    # ---------------------------------------------------------------- internal
    async def add_transcript(
        self, call_id: uuid.UUID, data: InternalTranscriptCreate
    ) -> CallTranscriptSegment | None:
        call = await self.get(call_id)
        segment = CallTranscriptSegment(call_id=call.id, **data.model_dump())
        if data.is_final:
            await self.transcripts.add(segment)
            await self.session.commit()
        payload = TranscriptSegmentRead.model_validate(
            segment
            if data.is_final
            else {
                **data.model_dump(),
                "id": uuid.uuid4(),
                "call_id": call.id,
                "created_at": datetime.now(UTC),
            }
        ).model_dump(mode="json")
        await self.events.publish("call.transcript", payload)
        return segment if data.is_final else None

    async def update_internal_status(
        self, call_id: uuid.UUID, data: InternalCallStatusUpdate
    ) -> Call:
        call = await self.get(call_id)
        if data.handled_by:
            call.handled_by = data.handled_by
        if data.agent_state is not None:
            call.agent_state = data.agent_state
        if data.metadata:
            call.call_metadata = {**call.call_metadata, **data.metadata}
        await self.session.commit()
        await self.events.publish("call.updated", call_event(call))
        return call

    # ----------------------------------------------------------------- helpers
    async def _outbound_trunk(self, trunk_device_id: uuid.UUID | None) -> str:
        """Pick the route for an external number (FD_TRUNK in the dialplan)."""
        if trunk_device_id:
            trunk = await self.devices.get(trunk_device_id)
        else:
            trunk = await self.devices.default_gateway()
            if trunk is None and self.settings.telephony_static_trunk:
                return self.settings.telephony_static_trunk
        if trunk is None or trunk.device_type != DeviceType.GATEWAY or not trunk.is_active:
            raise UnprocessableError(
                "No active outbound gateway is configured. Ask an administrator to add a "
                "GSM gateway or SIP trunk under Telephony > Devices.",
                code="no_outbound_gateway",
            )
        return trunk.extension

    async def _caller_device(self, user: User, device_id: uuid.UUID | None) -> SipDevice:
        if device_id is None:
            return await DeviceService(self.session, self.ari).ensure_user_webrtc(user)
        device = await self.devices.get(device_id)
        if device is None or device.device_type == DeviceType.GATEWAY or not device.is_active:
            raise NotFoundError("Device not found")
        if device.user_id != user.id and not has_permission(user.role, Permission.CALLS_CONTROL):
            raise ForbiddenError("You can only place calls from your own devices")
        return device

    async def _ensure_online(self, device: SipDevice) -> None:
        """Fail fast with a clear message when the device is not registered."""
        try:
            endpoint = await self.ari.get_endpoint(device.extension)
        except NotFoundError as exc:
            raise ConflictError(
                f"Device {device.extension} is not provisioned on the PBX; try again shortly",
                code="device_not_provisioned",
            ) from exc
        if endpoint.get("state") == "offline":
            hint = (
                "Open the FrontDesk phone panel so your browser softphone connects."
                if device.device_type == DeviceType.WEBRTC
                else "Check that the SIP app is running and registered."
            )
            raise ConflictError(
                f"Device {device.extension} ({device.name}) is offline. {hint}",
                code="device_offline",
            )

    @staticmethod
    def _ensure_participant_or_controller(call: Call, actor: User) -> None:
        if actor.id in (call.initiated_by_id, call.answered_by_id):
            return
        if not has_permission(actor.role, Permission.CALLS_CONTROL):
            raise ForbiddenError("You can only control your own calls")
