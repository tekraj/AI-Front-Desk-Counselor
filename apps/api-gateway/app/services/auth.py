"""Authentication: credential checks, lockout, JWT issuing and refresh rotation.

Access tokens: short-lived JWTs sent as ``Authorization: Bearer``.
Refresh tokens: JWTs in an httpOnly cookie; each jti is stored in Redis and
rotated on every refresh. Presenting an already-rotated refresh token is
treated as theft and revokes all of the user's sessions.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast

from frontdesk_db.enums import UserStatus
from frontdesk_db.models import User
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError, UnprocessableError
from app.core.logging import get_logger
from app.core.redis import get_redis
from app.core.security import (
    TokenPayload,
    create_token,
    decode_token,
    dummy_verify,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from app.repositories.user import UserRepository

logger = get_logger(__name__)


def _refresh_key(jti: str) -> str:
    return f"fd:refresh:{jti}"


def _sessions_key(user_id: str) -> str:
    return f"fd:user_sessions:{user_id}"


def _revoked_before_key(user_id: str) -> str:
    return f"fd:revoked_before:{user_id}"


@dataclass(slots=True)
class IssuedTokens:
    access_token: str
    refresh_token: str
    access_expires_in: int
    refresh_expires_at: datetime
    user: User


class AuthService:
    def __init__(self, session: AsyncSession, redis: Redis | None = None) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.redis = redis or get_redis()
        self.settings = get_settings()

    async def authenticate(self, email: str, password: str, ip: str | None) -> IssuedTokens:
        user = await self.users.get_by_email(email)
        if user is None:
            dummy_verify()
            raise UnauthorizedError("Invalid email or password", code="invalid_credentials")

        now = datetime.now(UTC)
        if user.locked_until and user.locked_until > now:
            raise UnauthorizedError(
                "Account temporarily locked after repeated failed logins. Try again later.",
                code="account_locked",
            )
        if not verify_password(password, user.password_hash):
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= self.settings.login_max_attempts:
                user.locked_until = now + timedelta(minutes=self.settings.login_lockout_minutes)
                user.failed_login_attempts = 0
                logger.warning("account_locked", user_id=str(user.id))
            await self.session.commit()
            raise UnauthorizedError("Invalid email or password", code="invalid_credentials")
        if user.status != UserStatus.ACTIVE:
            raise UnauthorizedError("Account is deactivated", code="account_inactive")

        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        user.failed_login_attempts = 0
        user.locked_until = None
        user.last_login_at = now
        user.last_login_ip = ip
        await self.session.commit()
        logger.info("login_success", user_id=str(user.id))
        return await self._issue(user)

    async def _issue(self, user: User) -> IssuedTokens:
        access, _ = create_token(str(user.id), "access", role=user.role.value)
        refresh, payload = create_token(str(user.id), "refresh")
        ttl = int((payload.exp - datetime.now(UTC)).total_seconds())
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.set(_refresh_key(payload.jti), str(user.id), ex=ttl)
            pipe.sadd(_sessions_key(str(user.id)), payload.jti)
            pipe.expire(_sessions_key(str(user.id)), ttl)
            await pipe.execute()
        return IssuedTokens(
            access_token=access,
            refresh_token=refresh,
            access_expires_in=self.settings.access_token_expire_minutes * 60,
            refresh_expires_at=payload.exp,
            user=user,
        )

    async def refresh(self, refresh_token: str | None) -> IssuedTokens:
        if not refresh_token:
            raise UnauthorizedError("Missing refresh token", code="refresh_missing")
        payload = decode_token(refresh_token, "refresh")
        stored = await self.redis.getdel(_refresh_key(payload.jti))
        if stored is None:
            # Valid signature but unknown jti: token was already rotated or revoked.
            logger.warning("refresh_token_reuse_detected", user_id=payload.sub)
            await self.revoke_all_sessions(payload.sub)
            raise UnauthorizedError("Session expired, please sign in again", code="refresh_reused")
        await self.redis.srem(_sessions_key(payload.sub), payload.jti)
        user = await self.users.get(uuid.UUID(payload.sub))
        if user is None or user.status != UserStatus.ACTIVE:
            raise UnauthorizedError("Account is not active", code="account_inactive")
        return await self._issue(user)

    async def logout(self, refresh_token: str | None) -> None:
        if not refresh_token:
            return
        try:
            payload = decode_token(refresh_token, "refresh")
        except UnauthorizedError:
            return
        await self.redis.delete(_refresh_key(payload.jti))
        await self.redis.srem(_sessions_key(payload.sub), payload.jti)

    async def revoke_all_sessions(self, user_id: str) -> None:
        """Invalidate every refresh token and all access tokens issued before now."""
        jtis = cast("set[str]", await self.redis.smembers(_sessions_key(user_id)))
        async with self.redis.pipeline(transaction=True) as pipe:
            for jti in jtis:
                pipe.delete(_refresh_key(jti))
            pipe.delete(_sessions_key(user_id))
            pipe.set(
                _revoked_before_key(user_id),
                int(datetime.now(UTC).timestamp()),
                ex=self.settings.access_token_expire_minutes * 60 + 60,
            )
            await pipe.execute()

    async def is_access_revoked(self, payload: TokenPayload) -> bool:
        value = await self.redis.get(_revoked_before_key(payload.sub))
        # JWT ``iat`` has one-second resolution: treat tokens issued in the same
        # second as the revocation as revoked (fail closed).
        return value is not None and int(payload.iat.timestamp()) <= int(value)

    async def change_password(self, user: User, current: str, new: str) -> None:
        if not verify_password(current, user.password_hash):
            raise UnprocessableError("Current password is incorrect", code="invalid_password")
        validate_password_strength(new)
        if verify_password(new, user.password_hash):
            raise UnprocessableError("New password must differ from the current one")
        user.password_hash = hash_password(new)
        user.password_changed_at = datetime.now(UTC)
        await self.session.commit()
        await self.revoke_all_sessions(str(user.id))


def validate_password_strength(password: str) -> None:
    settings = get_settings()
    problems = []
    if len(password) < settings.password_min_length:
        problems.append(f"at least {settings.password_min_length} characters")
    if not any(c.islower() for c in password):
        problems.append("a lowercase letter")
    if not any(c.isupper() for c in password):
        problems.append("an uppercase letter")
    if not any(c.isdigit() for c in password):
        problems.append("a digit")
    if problems:
        raise UnprocessableError(
            "Password must contain " + ", ".join(problems), code="weak_password"
        )
