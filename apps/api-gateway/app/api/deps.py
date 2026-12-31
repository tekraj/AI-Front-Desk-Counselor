"""FastAPI dependencies: DB session, JWT authentication, RBAC guards."""

from __future__ import annotations

import ipaddress
import uuid
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from frontdesk_db.enums import UserStatus
from frontdesk_db.models import User
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db_session
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.permissions import Permission, has_permission
from app.core.security import constant_time_equals, decode_token
from app.repositories.user import UserRepository
from app.services.auth import AuthService

DbSession = Annotated[AsyncSession, Depends(get_db_session)]

_bearer = HTTPBearer(auto_error=False, description="JWT access token from /auth/login")


async def get_current_user(
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError(headers={"WWW-Authenticate": "Bearer"})
    return await user_from_access_token(session, credentials.credentials)


async def user_from_access_token(session: AsyncSession, token: str) -> User:
    payload = decode_token(token, "access")
    if await AuthService(session).is_access_revoked(payload):
        raise UnauthorizedError("Session was revoked", code="token_revoked")
    try:
        user_id = uuid.UUID(payload.sub)
    except ValueError as exc:
        raise UnauthorizedError("Invalid token subject", code="invalid_token") from exc
    user = await UserRepository(session).get(user_id)
    if user is None or user.status != UserStatus.ACTIVE:
        raise UnauthorizedError("Account is not active", code="account_inactive")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require(*permissions: Permission) -> Callable[..., Coroutine[Any, Any, User]]:
    """Dependency that requires ALL of the given permissions."""

    async def _guard(user: CurrentUser) -> User:
        missing = [p for p in permissions if not has_permission(user.role, p)]
        if missing:
            raise ForbiddenError(details={"missing_permissions": [m.value for m in missing]})
        return user

    return _guard


async def require_service_key(
    x_service_key: Annotated[str | None, Header()] = None,
) -> str:
    """Authenticate internal services (future AI agents / voice gateway)."""
    keys = get_settings().service_api_keys
    if not x_service_key or not any(constant_time_equals(x_service_key, k) for k in keys):
        raise UnauthorizedError("Invalid service key", code="invalid_service_key")
    return x_service_key


def client_ip(request: Request) -> str | None:
    """Client IP, honouring X-Forwarded-For only from configured trusted proxies."""
    peer = request.client.host if request.client else None
    trusted = get_settings().trusted_proxies
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and peer and trusted:
        try:
            peer_ip = ipaddress.ip_address(peer)
            if any(peer_ip in ipaddress.ip_network(net, strict=False) for net in trusted):
                return forwarded.split(",")[0].strip()
        except ValueError:
            pass
    return peer
