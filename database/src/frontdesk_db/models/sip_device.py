from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from frontdesk_db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from frontdesk_db.enums import DeviceType
from frontdesk_db.models.user import User


class SipDevice(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A SIP endpoint provisioned into Asterisk (via ARI push configuration).

    This table is the source of truth; Asterisk's astdb is a synced cache.
    """

    __tablename__ = "sip_devices"

    extension: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    device_type: Mapped[DeviceType] = mapped_column(
        str_enum(DeviceType, "device_type", 16),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    secret_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_default_outbound: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ring_on_inbound: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sync_error: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User | None] = relationship(lazy="joined")
