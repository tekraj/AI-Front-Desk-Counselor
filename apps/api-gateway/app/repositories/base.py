"""Generic async repository. Repositories only build queries; no business rules."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any, TypeVar

from frontdesk_db.base import Base
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository[ModelT: Base]:
    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, id_: uuid.UUID) -> ModelT | None:
        return await self.session.get(self.model, id_)

    async def add(self, obj: ModelT) -> ModelT:
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def delete(self, obj: ModelT) -> None:
        await self.session.delete(obj)
        await self.session.flush()

    async def paginate(
        self, stmt: Select[Any], *, offset: int, limit: int
    ) -> tuple[Sequence[ModelT], int]:
        count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
        total = int((await self.session.execute(count_stmt)).scalar_one())
        rows = (await self.session.execute(stmt.offset(offset).limit(limit))).unique().scalars()
        return rows.all(), total
