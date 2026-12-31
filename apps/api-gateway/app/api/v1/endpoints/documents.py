from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from frontdesk_db.enums import DocumentStatus
from frontdesk_db.models import User

from app.api.deps import DbSession, require
from app.core.permissions import Permission
from app.schemas.common import MessageResponse, Page
from app.schemas.document import DocumentRead, DocumentStats, DocumentUpdate, UploadConfig
from app.services.documents import DocumentService

router = APIRouter(prefix="/documents", tags=["documents"])

Reader = Annotated[User, Depends(require(Permission.DOCUMENTS_READ))]
Writer = Annotated[User, Depends(require(Permission.DOCUMENTS_WRITE))]
Deleter = Annotated[User, Depends(require(Permission.DOCUMENTS_DELETE))]


@router.get(
    "/config", response_model=UploadConfig, summary="Upload limits for client-side validation"
)
async def upload_config(session: DbSession, _: Reader) -> UploadConfig:
    return await DocumentService(session).upload_config()


@router.get("/stats", response_model=DocumentStats)
async def document_stats(session: DbSession, _: Reader) -> DocumentStats:
    return await DocumentService(session).stats()


@router.get("", response_model=Page[DocumentRead])
async def list_documents(
    session: DbSession,
    _: Reader,
    search: Annotated[str | None, Query(max_length=200)] = None,
    status_: Annotated[DocumentStatus | None, Query(alias="status")] = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    extension: Annotated[str | None, Query(max_length=16)] = None,
    uploaded_by: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sort: Literal["created_at", "original_filename", "file_size"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[DocumentRead]:
    items, total = await DocumentService(session).list(
        search=search,
        status=status_,
        category=category,
        extension=extension,
        uploaded_by_id=uploaded_by,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        descending=order == "desc",
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Page.build([DocumentRead.model_validate(d) for d in items], total, page, page_size)


@router.post("", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    session: DbSession,
    user: Writer,
    file: Annotated[UploadFile, File(description="Document to upload")],
    title: Annotated[str | None, Form(max_length=255)] = None,
    description: Annotated[str | None, Form(max_length=5000)] = None,
    category: Annotated[str | None, Form(max_length=100)] = None,
    tags: Annotated[str | None, Form(max_length=1000, description="Comma-separated")] = None,
) -> DocumentRead:
    tag_list = sorted({t.strip().lower()[:50] for t in (tags or "").split(",") if t.strip()})[:20]
    doc = await DocumentService(session).upload(
        file,
        user=user,
        title=title or None,
        description=description or None,
        category=(category or "").strip().lower() or None,
        tags=tag_list,
    )
    return DocumentRead.model_validate(doc)


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(document_id: uuid.UUID, session: DbSession, _: Reader) -> DocumentRead:
    return DocumentRead.model_validate(await DocumentService(session).get(document_id))


@router.patch("/{document_id}", response_model=DocumentRead)
async def update_document(
    document_id: uuid.UUID, body: DocumentUpdate, session: DbSession, _: Writer
) -> DocumentRead:
    return DocumentRead.model_validate(await DocumentService(session).update(document_id, body))


@router.get("/{document_id}/download", response_class=FileResponse)
async def download_document(document_id: uuid.UUID, session: DbSession, _: Reader) -> FileResponse:
    path, doc = await DocumentService(session).file_path(document_id)
    return FileResponse(
        path,
        media_type=doc.mime_type,
        filename=doc.original_filename,
        headers={"Cache-Control": "private, no-store"},
    )


@router.delete("/{document_id}", response_model=MessageResponse)
async def delete_document(
    document_id: uuid.UUID, session: DbSession, user: Deleter
) -> MessageResponse:
    await DocumentService(session).delete(document_id, actor=user)
    return MessageResponse(message="Document deleted")
