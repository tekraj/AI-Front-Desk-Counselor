"""SIP device management (browser softphones, mobile SIP apps, GSM gateways)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from frontdesk_db.enums import DeviceType
from frontdesk_db.models import SipDevice, User
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, NotFoundError, UnprocessableError
from app.core.logging import get_logger
from app.core.security import generate_secret, get_cipher
from app.integrations.asterisk.ari import AriClient, get_ari
from app.repositories.device import SipDeviceRepository
from app.repositories.user import UserRepository
from app.schemas.call import SipCredentials, SipDeviceCreate, SipDeviceRead, SipDeviceUpdate
from app.services.telephony.provisioning import pjsip_objects

logger = get_logger(__name__)


class DeviceService:
    def __init__(self, session: AsyncSession, ari: AriClient | None = None) -> None:
        self.session = session
        self.repo = SipDeviceRepository(session)
        self.ari = ari or get_ari()
        self.settings = get_settings()
        self.cipher = get_cipher()

    # ----------------------------------------------------------------- queries
    async def get(self, device_id: uuid.UUID) -> SipDevice:
        device = await self.repo.get(device_id)
        if device is None:
            raise NotFoundError("Device not found")
        return device

    async def list_with_state(
        self, device_type: DeviceType | None = None, user_id: uuid.UUID | None = None
    ) -> list[SipDeviceRead]:
        devices: Sequence[SipDevice] = (
            await self.repo.list_for_user(user_id)
            if user_id
            else await self.repo.list_all(device_type)
        )
        states = await self.registration_states()
        result = []
        for d in devices:
            item = SipDeviceRead.model_validate(d)
            item.registration = states.get(d.extension, "unknown" if states else None)
            result.append(item)
        return result

    async def registration_states(self) -> dict[str, str]:
        if not self.settings.telephony_enabled:
            return {}
        try:
            endpoints = await self.ari.list_endpoints()
        except AppError:
            return {}
        return {e["resource"]: e.get("state", "unknown") for e in endpoints}

    # ---------------------------------------------------------------- mutations
    async def create(self, data: SipDeviceCreate) -> SipDevice:
        if data.user_id and await UserRepository(self.session).get(data.user_id) is None:
            raise NotFoundError("User not found")
        if data.device_type == DeviceType.WEBRTC and data.user_id is None:
            raise UnprocessableError("Browser softphones must belong to a user")
        extension = data.extension or await self._allocate_extension()
        if await self.repo.get_by_extension(extension):
            raise ConflictError("Extension already in use", code="extension_taken")
        if data.is_default_outbound:
            if data.device_type != DeviceType.GATEWAY:
                raise UnprocessableError("Only gateways can be the default outbound route")
            await self.repo.clear_default_gateway()
        secret = generate_secret(18)
        device = SipDevice(
            extension=extension,
            name=data.name,
            device_type=data.device_type,
            user_id=data.user_id,
            secret_encrypted=self.cipher.encrypt(secret),
            is_default_outbound=data.is_default_outbound,
            ring_on_inbound=data.ring_on_inbound and data.device_type != DeviceType.GATEWAY,
            description=data.description,
        )
        try:
            await self.repo.add(device)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("Extension already in use", code="extension_taken") from exc
        await self.sync(device)
        logger.info("device_created", extension=extension, type=device.device_type.value)
        return device

    async def update(self, device_id: uuid.UUID, data: SipDeviceUpdate) -> SipDevice:
        device = await self.get(device_id)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("is_default_outbound"):
            if device.device_type != DeviceType.GATEWAY:
                raise UnprocessableError("Only gateways can be the default outbound route")
            await self.repo.clear_default_gateway()
        for key, value in changes.items():
            setattr(device, key, value)
        await self.session.commit()
        await self.session.refresh(device)
        await self.sync(device)
        return device

    async def rotate_secret(self, device_id: uuid.UUID) -> SipDevice:
        device = await self.get(device_id)
        device.secret_encrypted = self.cipher.encrypt(generate_secret(18))
        await self.session.commit()
        await self.sync(device)
        return device

    async def delete(self, device_id: uuid.UUID) -> None:
        device = await self.get(device_id)
        await self._remove_from_pbx(device.extension)
        await self.repo.delete(device)
        await self.session.commit()
        logger.info("device_deleted", extension=device.extension)

    async def ensure_user_webrtc(self, user: User) -> SipDevice:
        device = await self.repo.get_user_webrtc(user.id)
        if device is None:
            device = await self.create(
                SipDeviceCreate(name=user.full_name, device_type=DeviceType.WEBRTC, user_id=user.id)
            )
        elif device.sync_error or device.last_synced_at is None:
            await self.sync(device)
        return device

    def credentials(self, device: SipDevice) -> SipCredentials:
        secret = self.cipher.decrypt(device.secret_encrypted)
        is_webrtc = device.device_type == DeviceType.WEBRTC
        return SipCredentials(
            device_id=device.id,
            extension=device.extension,
            username=device.extension,
            password=secret,
            domain=self.settings.sip_domain,
            sip_uri=f"sip:{device.extension}@{self.settings.sip_domain}",
            ws_url=self.settings.sip_ws_url if is_webrtc else None,
            transport_hint="wss/ws (WebRTC)" if is_webrtc else "udp or tcp, port 5060",
            display_name=device.name,
            ice_servers=self.settings.sip_ice_servers,
        )

    # --------------------------------------------------------------- PBX sync
    async def sync(self, device: SipDevice) -> bool:
        """Push (or remove) the device in Asterisk. Failures are recorded, not raised."""
        if not self.settings.telephony_enabled:
            return False
        try:
            if device.is_active:
                objects = pjsip_objects(
                    device,
                    self.cipher.decrypt(device.secret_encrypted),
                    self.settings.sip_domain,
                )
                # Order matters: endpoint references auth and aor.
                for kind in ("auth", "aor", "endpoint"):
                    await self.ari.put_config(kind, device.extension, objects[kind])
            else:
                await self._remove_from_pbx(device.extension)
            device.last_synced_at = datetime.now(UTC)
            device.sync_error = None
            ok = True
        except AppError as exc:
            device.sync_error = exc.message[:500]
            logger.warning("device_sync_failed", extension=device.extension, error=exc.message)
            ok = False
        await self.session.commit()
        return ok

    async def sync_all(self) -> tuple[int, int]:
        ok = failed = 0
        for device in await self.repo.list_all():
            if await self.sync(device):
                ok += 1
            else:
                failed += 1
        logger.info("devices_synced", ok=ok, failed=failed)
        return ok, failed

    async def _remove_from_pbx(self, extension: str) -> None:
        if not self.settings.telephony_enabled:
            return
        try:
            for kind in ("endpoint", "aor", "auth"):
                await self.ari.delete_config(kind, extension)
        except AppError as exc:
            logger.warning("device_remove_failed", extension=extension, error=exc.message)

    async def _allocate_extension(self) -> str:
        used = await self.repo.used_extensions()
        for number in range(
            self.settings.extension_range_start, self.settings.extension_range_end + 1
        ):
            if str(number) not in used:
                return str(number)
        raise ConflictError("No free extensions left in the configured range")
