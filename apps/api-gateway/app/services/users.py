"""User administration."""

from __future__ import annotations

import builtins
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from frontdesk_db.enums import Role, UserStatus
from frontdesk_db.models import User
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.logging import get_logger
from app.core.permissions import ROLE_DESCRIPTIONS, permissions_for
from app.core.security import hash_password
from app.integrations.event_bus import EventBus, get_event_bus
from app.repositories.user import UserRepository
from app.schemas.user import RoleInfo, UserCreate, UserRead, UserUpdate
from app.services.auth import AuthService, validate_password_strength

logger = get_logger(__name__)


class UserService:
    def __init__(self, session: AsyncSession, events: EventBus | None = None) -> None:
        self.session = session
        self.repo = UserRepository(session)
        self.events = events or get_event_bus()

    async def get(self, user_id: uuid.UUID) -> User:
        user = await self.repo.get(user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user

    async def list(
        self,
        *,
        search: str | None,
        role: Role | None,
        status: UserStatus | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[User], int]:
        return await self.repo.search(
            search=search, role=role, status=status, offset=offset, limit=limit
        )

    async def create(self, data: UserCreate, *, actor: User | None = None) -> User:
        validate_password_strength(data.password)
        if await self.repo.get_by_email(data.email):
            raise ConflictError("A user with this email already exists", code="email_taken")
        user = User(
            email=data.email,
            full_name=data.full_name,
            phone=data.phone,
            role=data.role,
            status=data.status,
            password_hash=hash_password(data.password),
            password_changed_at=datetime.now(UTC),
        )
        try:
            await self.repo.add(user)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("A user with this email already exists") from exc
        logger.info("user_created", user_id=str(user.id), by=str(actor.id) if actor else None)
        await self.events.publish("user.created", self._event(user))
        return user

    async def update(self, user_id: uuid.UUID, data: UserUpdate, *, actor: User) -> User:
        user = await self.get(user_id)
        changes = data.model_dump(exclude_unset=True)
        demoting = "role" in changes and changes["role"] != Role.ADMIN and user.role == Role.ADMIN
        deactivating = (
            "status" in changes and changes["status"] != UserStatus.ACTIVE and user.is_active
        )
        if user.id == actor.id and (demoting or deactivating):
            raise ForbiddenError("You cannot demote or deactivate your own account")
        if (
            (demoting or deactivating)
            and user.role == Role.ADMIN
            and await self.repo.count_admins() <= 1
        ):
            raise ForbiddenError("At least one active administrator is required")
        if "email" in changes and changes["email"] != user.email:
            existing = await self.repo.get_by_email(changes["email"])
            if existing and existing.id != user.id:
                raise ConflictError("A user with this email already exists", code="email_taken")

        security_relevant = ("role" in changes and changes["role"] != user.role) or deactivating
        for key, value in changes.items():
            setattr(user, key, value)
        await self.session.commit()
        if security_relevant:
            await AuthService(self.session).revoke_all_sessions(str(user.id))
        logger.info("user_updated", user_id=str(user.id), by=str(actor.id), fields=list(changes))
        await self.events.publish("user.updated", self._event(user))
        return user

    async def reset_password(self, user_id: uuid.UUID, new_password: str, *, actor: User) -> None:
        user = await self.get(user_id)
        validate_password_strength(new_password)
        user.password_hash = hash_password(new_password)
        user.password_changed_at = datetime.now(UTC)
        user.failed_login_attempts = 0
        user.locked_until = None
        await self.session.commit()
        await AuthService(self.session).revoke_all_sessions(str(user.id))
        logger.info("user_password_reset", user_id=str(user.id), by=str(actor.id))

    async def unlock(self, user_id: uuid.UUID) -> User:
        user = await self.get(user_id)
        user.failed_login_attempts = 0
        user.locked_until = None
        await self.session.commit()
        return user

    async def revoke_sessions(self, user_id: uuid.UUID) -> None:
        user = await self.get(user_id)
        await AuthService(self.session).revoke_all_sessions(str(user.id))

    async def roles(self) -> builtins.list[RoleInfo]:
        counts = await self.repo.count_by_role()
        return [
            RoleInfo(
                role=role,
                description=ROLE_DESCRIPTIONS[role],
                permissions=sorted(permissions_for(role)),
                user_count=counts.get(role.value, 0),
            )
            for role in Role
        ]

    async def ensure_bootstrap_admin(
        self, email: str, password: str, full_name: str
    ) -> User | None:
        """Create the first administrator if no admin exists (idempotent)."""
        if await self.repo.count_admins() > 0:
            return None
        existing = await self.repo.get_by_email(email)
        if existing:
            existing.role = Role.ADMIN
            existing.status = UserStatus.ACTIVE
            await self.session.commit()
            return existing
        return await self.create(
            UserCreate(email=email, password=password, full_name=full_name, role=Role.ADMIN)
        )

    @staticmethod
    def _event(user: User) -> dict[str, object]:
        return UserRead.model_validate(user).model_dump(mode="json")
