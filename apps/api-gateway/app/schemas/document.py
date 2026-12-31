from __future__ import annotations

import uuid
from datetime import datetime

from frontdesk_db.enums import DocumentStatus
from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel
from app.schemas.user import UserSummary


class DocumentRead(ORMModel):
    id: uuid.UUID
    filename: str
    original_filename: str
    mime_type: str
    file_extension: str
    file_size: int
    checksum_sha256: str | None
    status: DocumentStatus
    title: str | None
    description: str | None
    category: str | None
    tags: list[str]
    error_message: str | None
    uploaded_by: UserSummary | None
    created_at: datetime
    updated_at: datetime


class DocumentUpdate(BaseModel):
    title: str | None = Field(None, max_length=255)
    description: str | None = Field(None, max_length=5000)
    category: str | None = Field(None, max_length=100)
    tags: list[str] | None = Field(None, max_length=20)

    @field_validator("tags")
    @classmethod
    def _tags(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        cleaned = sorted({t.strip().lower()[:50] for t in v if t.strip()})
        return cleaned


class UploadConfig(BaseModel):
    max_upload_size_bytes: int
    allowed_extensions: list[str]
    categories: list[str]


class DocumentStats(BaseModel):
    total: int
    total_size_bytes: int
    by_status: dict[str, int]
    by_extension: dict[str, int]
