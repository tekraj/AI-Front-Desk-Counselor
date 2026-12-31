"""Document storage and metadata management.

Only storage + metadata. No parsing, chunking or embeddings: the future RAG
ingestion pipeline will consume ``document.created`` events from the event
stream and read files through the storage backend.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta

from fastapi import UploadFile
from frontdesk_db.enums import DocumentStatus
from frontdesk_db.models import Document, User
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError
from app.core.logging import get_logger
from app.integrations.event_bus import EventBus, get_event_bus
from app.integrations.storage import CHUNK_SIZE, StorageBackend, get_storage
from app.repositories.document import DocumentRepository
from app.schemas.document import DocumentRead, DocumentStats, DocumentUpdate, UploadConfig
from app.services.file_validation import resolve_type, sanitize_filename, verify_content

logger = get_logger(__name__)

DEFAULT_CATEGORIES = [
    "admissions",
    "programs",
    "scholarships",
    "examinations",
    "routines",
    "notices",
    "policies",
    "student-life",
    "general",
]


async def _iter_upload(upload: UploadFile) -> AsyncIterator[bytes]:
    while chunk := await upload.read(CHUNK_SIZE):
        yield chunk


class DocumentService:
    def __init__(
        self,
        session: AsyncSession,
        storage: StorageBackend | None = None,
        events: EventBus | None = None,
    ) -> None:
        self.session = session
        self.repo = DocumentRepository(session)
        self.storage = storage or get_storage()
        self.events = events or get_event_bus()
        self.settings = get_settings()

    async def upload_config(self) -> UploadConfig:
        existing = await self.repo.categories()
        return UploadConfig(
            max_upload_size_bytes=self.settings.max_upload_size_bytes,
            allowed_extensions=self.settings.allowed_upload_extensions,
            categories=sorted(set(DEFAULT_CATEGORIES) | set(existing)),
        )

    async def upload(
        self,
        upload: UploadFile,
        *,
        user: User,
        title: str | None,
        description: str | None,
        category: str | None,
        tags: list[str],
    ) -> Document:
        original = sanitize_filename(upload.filename)
        ext, mime = resolve_type(original, self.settings.allowed_upload_extensions)
        key = self.storage.new_key(ext)

        doc = Document(
            filename=key.rsplit("/", 1)[-1],
            original_filename=original,
            storage_path=key,
            mime_type=mime,
            file_extension=ext,
            file_size=0,
            status=DocumentStatus.UPLOADING,
            title=title,
            description=description,
            category=category,
            tags=tags,
            uploaded_by_id=user.id,
        )
        await self.repo.add(doc)
        await self.session.commit()

        try:
            stored = await self.storage.save_stream(
                _iter_upload(upload), key=key, max_bytes=self.settings.max_upload_size_bytes
            )
            verify_content(ext, stored.head)
        except AppError as exc:
            await self.storage.delete(key)
            doc.status = DocumentStatus.FAILED
            doc.error_message = exc.message
            await self.session.commit()
            logger.info("document_rejected", document_id=str(doc.id), reason=exc.code)
            raise
        except Exception:
            await self.storage.delete(key)
            doc.status = DocumentStatus.FAILED
            doc.error_message = "Storage error"
            await self.session.commit()
            logger.exception("document_storage_failed", document_id=str(doc.id))
            raise

        doc.file_size = stored.size
        doc.checksum_sha256 = stored.sha256
        doc.status = DocumentStatus.UPLOADED
        await self.session.commit()
        await self.session.refresh(doc)
        logger.info("document_uploaded", document_id=str(doc.id), size=stored.size)
        await self.events.publish(
            "document.created", DocumentRead.model_validate(doc).model_dump(mode="json")
        )
        return doc

    async def get(self, document_id: uuid.UUID) -> Document:
        doc = await self.repo.get(document_id)
        if doc is None:
            raise NotFoundError("Document not found")
        return doc

    async def list(self, **filters: object) -> tuple[Sequence[Document], int]:
        return await self.repo.search(**filters)  # type: ignore[arg-type]

    async def update(self, document_id: uuid.UUID, data: DocumentUpdate) -> Document:
        doc = await self.get(document_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(doc, key, value if key != "tags" else (value or []))
        await self.session.commit()
        await self.session.refresh(doc)
        return doc

    async def delete(self, document_id: uuid.UUID, *, actor: User) -> None:
        doc = await self.get(document_id)
        await self.storage.delete(doc.storage_path)
        await self.repo.delete(doc)
        await self.session.commit()
        logger.info("document_deleted", document_id=str(document_id), by=str(actor.id))
        await self.events.publish("document.deleted", {"id": str(document_id)})

    async def file_path(self, document_id: uuid.UUID):  # -> tuple[Path, Document]
        doc = await self.get(document_id)
        if doc.status != DocumentStatus.UPLOADED or not await self.storage.exists(doc.storage_path):
            raise NotFoundError("Document file is not available")
        return self.storage.local_path(doc.storage_path), doc

    async def stats(self) -> DocumentStats:
        total, size, by_status, by_ext = await self.repo.stats()
        return DocumentStats(
            total=total, total_size_bytes=size, by_status=by_status, by_extension=by_ext
        )

    async def count_recent(self, days: int = 7) -> int:
        return await self.repo.count_since(datetime.now(UTC) - timedelta(days=days))
