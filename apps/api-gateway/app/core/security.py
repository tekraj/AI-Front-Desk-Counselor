"""Password hashing (Argon2id), JWTs and field-level encryption."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import Settings, get_settings
from app.core.exceptions import UnauthorizedError

TokenType = Literal["access", "refresh"]

_hasher = PasswordHasher()  # Argon2id with library-recommended parameters


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


# A constant dummy hash so login timing does not reveal whether an email exists.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def dummy_verify() -> None:
    verify_password("invalid-password", _DUMMY_HASH)


@dataclass(frozen=True, slots=True)
class TokenPayload:
    sub: str
    type: TokenType
    jti: str
    exp: datetime
    iat: datetime
    role: str | None = None


def _encode(claims: dict[str, Any], settings: Settings) -> str:
    return jwt.encode(
        claims, settings.secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )


def create_token(
    subject: str,
    token_type: TokenType,
    *,
    role: str | None = None,
    settings: Settings | None = None,
) -> tuple[str, TokenPayload]:
    settings = settings or get_settings()
    now = datetime.now(UTC)
    ttl = (
        timedelta(minutes=settings.access_token_expire_minutes)
        if token_type == "access"
        else timedelta(days=settings.refresh_token_expire_days)
    )
    payload = TokenPayload(
        sub=subject, type=token_type, jti=uuid.uuid4().hex, exp=now + ttl, iat=now, role=role
    )
    claims: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "jti": payload.jti,
        "iat": now,
        "nbf": now,
        "exp": payload.exp,
        "iss": settings.jwt_issuer,
    }
    if role:
        claims["role"] = role
    return _encode(claims, settings), payload


def decode_token(
    token: str, expected_type: TokenType, settings: Settings | None = None
) -> TokenPayload:
    settings = settings or get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "jti", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Token has expired", code="token_expired") from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid token", code="invalid_token") from exc
    if claims.get("type") != expected_type:
        raise UnauthorizedError("Invalid token type", code="invalid_token")
    return TokenPayload(
        sub=claims["sub"],
        type=claims["type"],
        jti=claims["jti"],
        exp=datetime.fromtimestamp(claims["exp"], tz=UTC),
        iat=datetime.fromtimestamp(claims["iat"], tz=UTC),
        role=claims.get("role"),
    )


def sha256_hex(value: str | bytes) -> str:
    data = value.encode() if isinstance(value, str) else value
    return hashlib.sha256(data).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def generate_secret(nbytes: int = 18) -> str:
    return secrets.token_urlsafe(nbytes)


class FieldCipher:
    """Symmetric encryption for secrets that must be recoverable (e.g. SIP passwords)."""

    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key.encode())

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode()).decode()
        except InvalidToken as exc:  # key rotated or data corrupted
            raise ValueError("Unable to decrypt field: invalid key or corrupted data") from exc


def get_cipher(settings: Settings | None = None) -> FieldCipher:
    settings = settings or get_settings()
    return FieldCipher(settings.field_encryption_key.get_secret_value())
