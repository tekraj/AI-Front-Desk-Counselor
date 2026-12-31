from __future__ import annotations

import uuid
from datetime import datetime

from frontdesk_db.enums import UserStatus
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.permissions import Permission, Role
from app.schemas.common import ORMModel

PHONE_PATTERN = r"^\+?[0-9 ()-]{6,20}$"


class UserBase(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=200)
    phone: str | None = Field(None, pattern=PHONE_PATTERN)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower().strip()

    @field_validator("full_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("full_name must not be blank")
        return v


class UserCreate(UserBase):
    password: str = Field(..., min_length=10, max_length=128)
    role: Role = Role.OPERATOR
    status: UserStatus = UserStatus.ACTIVE


class UserUpdate(BaseModel):
    email: EmailStr | None = None
    full_name: str | None = Field(None, min_length=1, max_length=200)
    phone: str | None = Field(None, pattern=PHONE_PATTERN)
    role: Role | None = None
    status: UserStatus | None = None

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str | None) -> str | None:
        return v.lower().strip() if v else v


class PasswordReset(BaseModel):
    new_password: str = Field(..., min_length=10, max_length=128)


class UserRead(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role: Role
    status: UserStatus
    last_login_at: datetime | None
    last_login_ip: str | None
    locked_until: datetime | None
    created_at: datetime
    updated_at: datetime


class UserSummary(ORMModel):
    id: uuid.UUID
    full_name: str
    email: str
    role: Role


class CurrentUser(UserRead):
    permissions: list[Permission]


class RoleInfo(BaseModel):
    role: Role
    description: str
    permissions: list[Permission]
    user_count: int = 0
