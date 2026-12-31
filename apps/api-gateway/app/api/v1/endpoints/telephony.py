from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from frontdesk_db.enums import DeviceType
from frontdesk_db.models import User

from app.api.deps import CurrentUser, DbSession, require
from app.core.config import get_settings
from app.core.exceptions import AppError, ForbiddenError
from app.core.permissions import Permission, has_permission
from app.integrations.asterisk.ari import get_ari
from app.schemas.call import (
    SipCredentials,
    SipDeviceCreate,
    SipDeviceRead,
    SipDeviceUpdate,
    TelephonyStatus,
)
from app.schemas.common import MessageResponse
from app.services.telephony.devices import DeviceService

router = APIRouter(prefix="/telephony", tags=["telephony"])

Caller = Annotated[User, Depends(require(Permission.CALLS_MAKE))]
DeviceReader = Annotated[User, Depends(require(Permission.DEVICES_READ))]
DeviceManager = Annotated[User, Depends(require(Permission.DEVICES_MANAGE))]


@router.get(
    "/softphone",
    response_model=SipCredentials,
    summary="Credentials for the signed-in user's browser softphone (auto-provisioned)",
)
async def softphone(session: DbSession, user: Caller) -> SipCredentials:
    service = DeviceService(session)
    device = await service.ensure_user_webrtc(user)
    return service.credentials(device)


@router.get("/status", response_model=TelephonyStatus)
async def telephony_status(session: DbSession, _: Caller) -> TelephonyStatus:
    settings = get_settings()
    service = DeviceService(session)
    devices = await service.list_with_state()
    version = None
    connected = False
    if settings.telephony_enabled:
        try:
            info = await get_ari().info()
            version = (info.get("system") or {}).get("version")
            connected = True
        except AppError:
            connected = False
    gateways = [d for d in devices if d.device_type == DeviceType.GATEWAY]
    default = next((g.extension for g in gateways if g.is_default_outbound and g.is_active), None)
    default = default or settings.telephony_static_trunk or None
    return TelephonyStatus(
        enabled=settings.telephony_enabled,
        ari_connected=connected,
        asterisk_version=version,
        registered_devices=sum(1 for d in devices if d.registration == "online"),
        total_devices=len(devices),
        gateways=gateways,
        default_outbound_gateway=default,
    )


@router.get("/devices/mine", response_model=list[SipDeviceRead])
async def my_devices(session: DbSession, user: Caller) -> list[SipDeviceRead]:
    return await DeviceService(session).list_with_state(user_id=user.id)


@router.get("/devices", response_model=list[SipDeviceRead])
async def list_devices(
    session: DbSession, _: DeviceReader, device_type: DeviceType | None = None
) -> list[SipDeviceRead]:
    return await DeviceService(session).list_with_state(device_type)


@router.post("/devices", response_model=SipDeviceRead, status_code=status.HTTP_201_CREATED)
async def create_device(
    body: SipDeviceCreate, session: DbSession, _: DeviceManager
) -> SipDeviceRead:
    return SipDeviceRead.model_validate(await DeviceService(session).create(body))


@router.patch("/devices/{device_id}", response_model=SipDeviceRead)
async def update_device(
    device_id: uuid.UUID, body: SipDeviceUpdate, session: DbSession, _: DeviceManager
) -> SipDeviceRead:
    return SipDeviceRead.model_validate(await DeviceService(session).update(device_id, body))


@router.delete("/devices/{device_id}", response_model=MessageResponse)
async def delete_device(
    device_id: uuid.UUID, session: DbSession, _: DeviceManager
) -> MessageResponse:
    await DeviceService(session).delete(device_id)
    return MessageResponse(message="Device removed")


@router.get(
    "/devices/{device_id}/credentials",
    response_model=SipCredentials,
    summary="Reveal SIP credentials (own device, or devices:manage)",
)
async def device_credentials(
    device_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> SipCredentials:
    service = DeviceService(session)
    device = await service.get(device_id)
    if device.user_id != user.id and not has_permission(user.role, Permission.DEVICES_MANAGE):
        raise ForbiddenError("You may not view these credentials")
    return service.credentials(device)


@router.post("/devices/{device_id}/rotate-secret", response_model=SipDeviceRead)
async def rotate_secret(
    device_id: uuid.UUID, session: DbSession, _: DeviceManager
) -> SipDeviceRead:
    return SipDeviceRead.model_validate(await DeviceService(session).rotate_secret(device_id))


@router.post("/devices/sync", response_model=MessageResponse)
async def sync_devices(session: DbSession, _: DeviceManager) -> MessageResponse:
    ok, failed = await DeviceService(session).sync_all()
    return MessageResponse(message=f"Synced {ok} device(s), {failed} failed")
