from __future__ import annotations

import uuid

from sqlalchemy import JSON, BigInteger, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from frontdesk_db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from frontdesk_db.enums import DocumentStatus
from frontdesk_db.models.user import User


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Uploaded file metadata. Content lives in the storage backend.

    Embeddings / chunks are intentionally NOT modelled here; the future RAG
    ingestion pipeline will add its own tables referencing ``documents.id``.
    """

    __tablename__ = "documents"

    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    storage_path: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True)
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[DocumentStatus] = mapped_column(
        str_enum(DocumentStatus, "document_status", 16),
        nullable=False,
        default=DocumentStatus.UPLOADING,
        index=True,
    )
    title: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(100), index=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    uploaded_by: Mapped[User | None] = relationship(lazy="joined")
