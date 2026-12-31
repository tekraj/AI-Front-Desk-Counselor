from __future__ import annotations

import uuid
from collections.abc import Sequence

from frontdesk_db.enums import DeviceType
from frontdesk_db.models import SipDevice
from sqlalchemy import select, update

from app.repositories.base import BaseRepository


class SipDeviceRepository(BaseRepository[SipDevice]):
    model = SipDevice

    async def get_by_extension(self, extension: str) -> SipDevice | None:
        stmt = select(SipDevice).where(SipDevice.extension == extension)
        return (await self.session.execute(stmt)).unique().scalar_one_or_none()

    async def list_all(self, device_type: DeviceType | None = None) -> Sequence[SipDevice]:
        stmt = select(SipDevice)
        if device_type:
            stmt = stmt.where(SipDevice.device_type == device_type)
        stmt = stmt.order_by(SipDevice.extension)
        return (await self.session.execute(stmt)).unique().scalars().all()

    async def list_for_user(self, user_id: uuid.UUID) -> Sequence[SipDevice]:
        stmt = select(SipDevice).where(SipDevice.user_id == user_id).order_by(SipDevice.extension)
        return (await self.session.execute(stmt)).unique().scalars().all()

    async def get_user_webrtc(self, user_id: uuid.UUID) -> SipDevice | None:
        stmt = select(SipDevice).where(
            SipDevice.user_id == user_id, SipDevice.device_type == DeviceType.WEBRTC
        )
        return (await self.session.execute(stmt.limit(1))).unique().scalar_one_or_none()

    async def default_gateway(self) -> SipDevice | None:
        stmt = select(SipDevice).where(
            SipDevice.device_type == DeviceType.GATEWAY,
            SipDevice.is_active.is_(True),
            SipDevice.is_default_outbound.is_(True),
        )
        return (await self.session.execute(stmt.limit(1))).unique().scalar_one_or_none()

    async def clear_default_gateway(self) -> None:
        await self.session.execute(
            update(SipDevice)
            .where(SipDevice.is_default_outbound.is_(True))
            .values(is_default_outbound=False)
        )

    async def used_extensions(self) -> set[str]:
        return set((await self.session.execute(select(SipDevice.extension))).scalars())

    async def ring_targets(self) -> Sequence[SipDevice]:
        """Active non-gateway devices configured to ring on inbound calls."""
        stmt = select(SipDevice).where(
            SipDevice.is_active.is_(True),
            SipDevice.ring_on_inbound.is_(True),
            SipDevice.device_type != DeviceType.GATEWAY,
        )
        return (await self.session.execute(stmt)).unique().scalars().all()
