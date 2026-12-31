from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from frontdesk_db.enums import Role, UserStatus
from frontdesk_db.models import User

from app.api.deps import DbSession, require
from app.core.permissions import Permission
from app.schemas.common import MessageResponse, Page
from app.schemas.user import PasswordReset, RoleInfo, UserCreate, UserRead, UserUpdate
from app.services.users import UserService

router = APIRouter(prefix="/users", tags=["users"])

Reader = Annotated[User, Depends(require(Permission.USERS_READ))]
Writer = Annotated[User, Depends(require(Permission.USERS_WRITE))]


@router.get("", response_model=Page[UserRead])
async def list_users(
    session: DbSession,
    _: Reader,
    search: Annotated[str | None, Query(max_length=100)] = None,
    role: Role | None = None,
    status_: Annotated[UserStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[UserRead]:
    items, total = await UserService(session).list(
        search=search, role=role, status=status_, offset=(page - 1) * page_size, limit=page_size
    )
    return Page.build([UserRead.model_validate(u) for u in items], total, page, page_size)


@router.get("/roles", response_model=list[RoleInfo])
async def list_roles(session: DbSession, _: Reader) -> list[RoleInfo]:
    return await UserService(session).roles()


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreate, session: DbSession, actor: Writer) -> UserRead:
    return UserRead.model_validate(await UserService(session).create(body, actor=actor))


@router.get("/{user_id}", response_model=UserRead)
async def get_user(user_id: uuid.UUID, session: DbSession, _: Reader) -> UserRead:
    return UserRead.model_validate(await UserService(session).get(user_id))


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: uuid.UUID, body: UserUpdate, session: DbSession, actor: Writer
) -> UserRead:
    return UserRead.model_validate(await UserService(session).update(user_id, body, actor=actor))


@router.post("/{user_id}/reset-password", response_model=MessageResponse)
async def reset_password(
    user_id: uuid.UUID, body: PasswordReset, session: DbSession, actor: Writer
) -> MessageResponse:
    await UserService(session).reset_password(user_id, body.new_password, actor=actor)
    return MessageResponse(message="Password reset and all sessions revoked")


@router.post("/{user_id}/unlock", response_model=UserRead)
async def unlock_user(user_id: uuid.UUID, session: DbSession, _: Writer) -> UserRead:
    return UserRead.model_validate(await UserService(session).unlock(user_id))


@router.post("/{user_id}/revoke-sessions", response_model=MessageResponse)
async def revoke_sessions(user_id: uuid.UUID, session: DbSession, _: Writer) -> MessageResponse:
    await UserService(session).revoke_sessions(user_id)
    return MessageResponse(message="All sessions revoked")
