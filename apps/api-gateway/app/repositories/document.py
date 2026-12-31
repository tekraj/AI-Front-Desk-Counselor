from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from frontdesk_db.enums import DocumentStatus
from frontdesk_db.models import Document
from sqlalchemy import func, or_, select

from app.repositories.base import BaseRepository

SORTABLE = {
    "created_at": Document.created_at,
    "original_filename": Document.original_filename,
    "file_size": Document.file_size,
}


class DocumentRepository(BaseRepository[Document]):
    model = Document

    async def search(
        self,
        *,
        search: str | None,
        status: DocumentStatus | None,
        category: str | None,
        extension: str | None,
        uploaded_by_id: object | None,
        date_from: datetime | None,
        date_to: datetime | None,
        sort: str,
        descending: bool,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[Document], int]:
        stmt = select(Document)
        if search:
            like = f"%{search.lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(Document.original_filename).like(like),
                    func.lower(func.coalesce(Document.title, "")).like(like),
                    func.lower(func.coalesce(Document.description, "")).like(like),
                )
            )
        if status:
            stmt = stmt.where(Document.status == status)
        if category:
            stmt = stmt.where(Document.category == category)
        if extension:
            stmt = stmt.where(Document.file_extension == extension.lower())
        if uploaded_by_id:
            stmt = stmt.where(Document.uploaded_by_id == uploaded_by_id)
        if date_from:
            stmt = stmt.where(Document.created_at >= date_from)
        if date_to:
            stmt = stmt.where(Document.created_at <= date_to)
        column = SORTABLE.get(sort, Document.created_at)
        stmt = stmt.order_by(column.desc() if descending else column.asc())
        return await self.paginate(stmt, offset=offset, limit=limit)

    async def find_by_checksum(self, checksum: str) -> Document | None:
        stmt = select(Document).where(
            Document.checksum_sha256 == checksum, Document.status == DocumentStatus.UPLOADED
        )
        return (await self.session.execute(stmt.limit(1))).unique().scalar_one_or_none()

    async def stats(self) -> tuple[int, int, dict[str, int], dict[str, int]]:
        total, size = (
            await self.session.execute(
                select(func.count(), func.coalesce(func.sum(Document.file_size), 0))
            )
        ).one()
        by_status = dict(
            (
                await self.session.execute(
                    select(Document.status, func.count()).group_by(Document.status)
                )
            ).all()
        )
        by_ext = dict(
            (
                await self.session.execute(
                    select(Document.file_extension, func.count()).group_by(Document.file_extension)
                )
            ).all()
        )
        return (
            int(total),
            int(size),
            {str(getattr(k, "value", k)): int(v) for k, v in by_status.items()},
            {str(k): int(v) for k, v in by_ext.items()},
        )

    async def count_since(self, since: datetime) -> int:
        stmt = select(func.count()).select_from(Document).where(Document.created_at >= since)
        return int((await self.session.execute(stmt)).scalar_one())

    async def categories(self) -> list[str]:
        stmt = select(Document.category).where(Document.category.is_not(None)).distinct()
        return sorted(c for c in (await self.session.execute(stmt)).scalars() if c)
