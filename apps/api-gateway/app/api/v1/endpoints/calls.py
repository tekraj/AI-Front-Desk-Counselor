from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from frontdesk_db.enums import CallDirection, CallStatus, HandledBy
from frontdesk_db.models import User

from app.api.deps import CurrentUser, DbSession, require
from app.core.exceptions import ForbiddenError
from app.core.permissions import Permission, has_permission
from app.schemas.call import (
    CallDetail,
    CallNotesUpdate,
    CallRead,
    CallStats,
    OutboundCallRequest,
    TranscriptSegmentRead,
)
from app.schemas.common import MessageResponse, Page
from app.services.telephony.calls import CallService, to_read

router = APIRouter(prefix="/calls", tags=["calls"])

Reader = Annotated[User, Depends(require(Permission.CALLS_READ))]
Caller = Annotated[User, Depends(require(Permission.CALLS_MAKE))]
Monitor = Annotated[User, Depends(require(Permission.CALLS_MONITOR))]
Recordings = Annotated[User, Depends(require(Permission.CALLS_RECORDINGS))]


@router.get("", response_model=Page[CallRead], summary="Call history")
async def list_calls(
    session: DbSession,
    _: Reader,
    direction: CallDirection | None = None,
    status_: Annotated[CallStatus | None, Query(alias="status")] = None,
    handled_by: HandledBy | None = None,
    search: Annotated[str | None, Query(max_length=64)] = None,
    user_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[CallRead]:
    items, total = await CallService(session).list(
        direction=direction,
        status=status_,
        handled_by=handled_by,
        search=search,
        user_id=user_id,
        date_from=date_from,
        date_to=date_to,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Page.build([to_read(c) for c in items], total, page, page_size)


@router.get("/active", response_model=list[CallRead])
async def active_calls(
    session: DbSession, _: Reader, handled_by: HandledBy | None = None
) -> list[CallRead]:
    return [to_read(c) for c in await CallService(session).active(handled_by)]


@router.get("/stats", response_model=CallStats)
async def call_stats(session: DbSession, _: Reader) -> CallStats:
    return await CallService(session).stats()


@router.post(
    "/outbound",
    response_model=CallRead,
    status_code=status.HTTP_201_CREATED,
    summary="Click-to-call: rings your device, then dials the destination",
)
async def place_call(body: OutboundCallRequest, session: DbSession, user: Caller) -> CallRead:
    return to_read(await CallService(session).place_outbound(user, body))


@router.get("/{call_id}", response_model=CallDetail)
async def get_call(call_id: uuid.UUID, session: DbSession, user: Reader) -> CallDetail:
    service = CallService(session)
    call = await service.get(call_id)
    detail = CallDetail.model_validate({**to_read(call).model_dump(), "transcript": []})
    if has_permission(user.role, Permission.CALLS_MONITOR) or user.id in (
        call.initiated_by_id,
        call.answered_by_id,
    ):
        detail.transcript = [
            TranscriptSegmentRead.model_validate(s) for s in await service.transcript(call_id)
        ]
    return detail


@router.patch("/{call_id}", response_model=CallRead)
async def update_call_notes(
    call_id: uuid.UUID, body: CallNotesUpdate, session: DbSession, _: Caller
) -> CallRead:
    return to_read(await CallService(session).update_notes(call_id, body.notes))


@router.post("/{call_id}/hangup", response_model=MessageResponse)
async def hangup_call(call_id: uuid.UUID, session: DbSession, user: Caller) -> MessageResponse:
    await CallService(session).hangup(call_id, user)
    return MessageResponse(message="Hangup requested")


@router.post("/{call_id}/reject", response_model=CallRead)
async def reject_call(call_id: uuid.UUID, session: DbSession, user: Caller) -> CallRead:
    return to_read(await CallService(session).reject(call_id, user))


@router.post(
    "/{call_id}/monitor",
    summary="Listen in: rings your device (browser softphone by default), listen-only",
)
async def monitor_call(
    call_id: uuid.UUID, session: DbSession, user: Monitor, device_id: uuid.UUID | None = None
) -> dict[str, str]:
    return await CallService(session).monitor(call_id, user, device_id)


@router.delete("/monitor/{monitor_channel_id}", response_model=MessageResponse)
async def stop_monitor(monitor_channel_id: str, session: DbSession, _: Monitor) -> MessageResponse:
    await CallService(session).stop_monitor(monitor_channel_id)
    return MessageResponse(message="Monitoring stopped")


@router.get("/{call_id}/transcript", response_model=list[TranscriptSegmentRead])
async def call_transcript(
    call_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> list[TranscriptSegmentRead]:
    service = CallService(session)
    call = await service.get(call_id)
    if not has_permission(user.role, Permission.CALLS_MONITOR) and user.id not in (
        call.initiated_by_id,
        call.answered_by_id,
    ):
        raise ForbiddenError("You may not view this transcript")
    return [TranscriptSegmentRead.model_validate(s) for s in await service.transcript(call_id)]


@router.get("/{call_id}/recording", response_class=FileResponse)
async def call_recording(call_id: uuid.UUID, session: DbSession, _: Recordings) -> FileResponse:
    service = CallService(session)
    path = service.recording_file(await service.get(call_id))
    return FileResponse(
        path,
        media_type="audio/wav",
        filename=f"call-{call_id}.wav",
        headers={"Cache-Control": "private, no-store"},
    )
