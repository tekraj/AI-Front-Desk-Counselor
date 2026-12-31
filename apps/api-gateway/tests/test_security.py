"""Unit tests: password hashing, JWTs, field encryption."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.fernet import Fernet

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    FieldCipher,
    create_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("Correct-Horse-9")
    assert hashed.startswith("$argon2id$")
    assert verify_password("Correct-Horse-9", hashed)
    assert not verify_password("wrong", hashed)


def test_access_token_roundtrip() -> None:
    token, payload = create_token("user-1", "access", role="operator")
    decoded = decode_token(token, "access")
    assert decoded.sub == "user-1"
    assert decoded.role == "operator"
    assert decoded.jti == payload.jti


def test_refresh_token_cannot_be_used_as_access_token() -> None:
    token, _ = create_token("user-1", "refresh")
    with pytest.raises(UnauthorizedError) as exc:
        decode_token(token, "access")
    assert exc.value.code == "invalid_token"


def test_expired_token_rejected() -> None:
    s = get_settings()
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": "u",
            "type": "access",
            "jti": "x",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        s.secret_key.get_secret_value(),
        algorithm=s.jwt_algorithm,
    )
    with pytest.raises(UnauthorizedError) as exc:
        decode_token(token, "access")
    assert exc.value.code == "token_expired"


def test_tampered_token_rejected() -> None:
    token, _ = create_token("user-1", "access")
    forged = jwt.encode(
        {"sub": "admin", "type": "access", "jti": "x", "iat": 1, "exp": 9999999999},
        "another-secret-of-sufficient-length-1234",
        algorithm="HS256",
    )
    with pytest.raises(UnauthorizedError):
        decode_token(forged, "access")
    assert decode_token(token, "access").sub == "user-1"


def test_field_cipher_roundtrip_and_wrong_key() -> None:
    cipher = FieldCipher(Fernet.generate_key().decode())
    secret = cipher.encrypt("sip-password")
    assert secret != "sip-password"
    assert cipher.decrypt(secret) == "sip-password"
    with pytest.raises(ValueError):
        FieldCipher(Fernet.generate_key().decode()).decrypt(secret)


def _prod_settings(**overrides: str) -> object:
    from app.core.config import Settings

    values = {
        "environment": "production",
        "refresh_cookie_secure": "true",
        "secret_key": "x" * 48,
        "field_encryption_key": Fernet.generate_key().decode(),
        "centrifugo_api_key": "k" * 32,
        "centrifugo_token_hmac_secret": "h" * 40,
        "ari_password": "a" * 24,
        "cors_origins": "https://frontdesk.example.edu",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_production_accepts_real_secrets() -> None:
    _prod_settings()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("centrifugo_api_key", "change-me-centrifugo-api-key"),
        ("ari_password", ""),
        ("secret_key", "change-me-to-a-long-random-string-at-least-32-chars"),
    ],
)
def test_production_rejects_placeholder_secrets(field: str, value: str) -> None:
    with pytest.raises(ValueError, match=field.upper()):
        _prod_settings(**{field: value})
