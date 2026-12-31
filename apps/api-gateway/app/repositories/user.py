from __future__ import annotations

from collections.abc import Sequence

from frontdesk_db.enums import Role, UserStatus
from frontdesk_db.models import User
from sqlalchemy import func, or_, select

from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.lower())
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def search(
        self,
        *,
        search: str | None,
        role: Role | None,
        status: UserStatus | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[User], int]:
        stmt = select(User)
        if search:
            like = f"%{search.lower()}%"
            stmt = stmt.where(or_(func.lower(User.full_name).like(like), User.email.like(like)))
        if role:
            stmt = stmt.where(User.role == role)
        if status:
            stmt = stmt.where(User.status == status)
        stmt = stmt.order_by(User.created_at.desc())
        return await self.paginate(stmt, offset=offset, limit=limit)

    async def count_by_role(self) -> dict[str, int]:
        rows = await self.session.execute(select(User.role, func.count()).group_by(User.role))
        return {str(r.value if hasattr(r, "value") else r): int(c) for r, c in rows.all()}

    async def count(self, status: UserStatus | None = None) -> int:
        stmt = select(func.count()).select_from(User)
        if status:
            stmt = stmt.where(User.status == status)
        return int((await self.session.execute(stmt)).scalar_one())

    async def count_admins(self) -> int:
        stmt = (
            select(func.count())
            .select_from(User)
            .where(User.role == Role.ADMIN, User.status == UserStatus.ACTIVE)
        )
        return int((await self.session.execute(stmt)).scalar_one())
