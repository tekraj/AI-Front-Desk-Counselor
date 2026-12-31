"""Test harness for the API gateway.

Integration tests run against a real PostgreSQL database (the schema uses
timezone-aware timestamps and CHECK constraints, which SQLite does not model
faithfully). Point ``TEST_DATABASE_URL`` at a disposable database, e.g.::

    TEST_DATABASE_URL=postgresql+asyncpg://frontdesk:<pw>@localhost:5432/frontdesk_test

The database is created if missing and its tables are rebuilt from the
shared ``frontdesk_db`` models. Redis is replaced by fakeredis; Asterisk ARI,
Centrifugo and the speech service are replaced by in-process fakes, so no
other service needs to be running. Without ``TEST_DATABASE_URL`` the
integration tests are skipped and only the unit tests run.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import AsyncIterator
from typing import Any

import pytest
from cryptography.fernet import Fernet

# ---------------------------------------------------------------- environment
# Must be set before anything imports app.core.config (settings are cached).
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")
_ENV = {
    "ENVIRONMENT": "test",
    "LOG_LEVEL": "WARNING",
    "LOG_JSON": "false",
    "DATABASE_URL": TEST_DATABASE_URL or "postgresql+asyncpg://unused:unused@localhost:1/unused",
    "SECRET_KEY": "test-secret-key-that-is-long-enough-for-hs256-signing",
    "FIELD_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    "SERVICE_API_KEYS": "test-service-key",
    "CENTRIFUGO_API_KEY": "test-centrifugo-key",
    "CENTRIFUGO_TOKEN_HMAC_SECRET": "test-centrifugo-hmac-secret-0123456789abcdef",
    "ARI_PASSWORD": "test-ari",
    "TELEPHONY_ENABLED": "true",
    "TELEPHONY_BLOCKED_PREFIXES": "100,112,911,00",
    "TELEPHONY_ALLOWLIST_ENABLED": "false",
    "TELEPHONY_INBOUND_ROUTE": "operators",
    "STORAGE_DIR": tempfile.mkdtemp(prefix="fd-test-storage-"),
    "RECORDINGS_DIR": tempfile.mkdtemp(prefix="fd-test-recordings-"),
    "FIRST_ADMIN_EMAIL": "",
    "FIRST_ADMIN_PASSWORD": "",
    "CORS_ORIGINS": "http://localhost:3000",
    "PUBLIC_CHAT_ALLOWED_ORIGINS": "http://localhost:3000",
    "PUBLIC_CHAT_RATE_LIMIT_PER_MINUTE": "1000",
    "REALTIME_RELAY_ENABLED": "false",
}
os.environ.update(_ENV)

requires_db = pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL not set")

PASSWORD = "Sup3r-Secret-pass"


# ---------------------------------------------------------------- fakes
class FakeAri:
    """Records ARI calls; endpoints are online unless marked offline."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.offline: set[str] = set()
        self.channels: list[dict[str, Any]] = []

    def _record(self, name: str, *args: Any, **kwargs: Any) -> None:
        self.calls.append((name, args, kwargs))

    def called(self, name: str) -> list[tuple[tuple[Any, ...], dict[str, Any]]]:
        return [(a, k) for n, a, k in self.calls if n == name]

    async def ping(self) -> bool:
        return True

    async def info(self) -> dict[str, Any]:
        return {"system": {"version": "20.11.1"}}

    async def put_config(self, object_type: str, object_id: str, fields: dict[str, str]) -> None:
        self._record("put_config", object_type, object_id, fields)

    async def delete_config(self, object_type: str, object_id: str) -> None:
        self._record("delete_config", object_type, object_id)

    async def list_endpoints(self) -> list[dict[str, Any]]:
        return []

    async def get_endpoint(self, resource: str) -> dict[str, Any]:
        return {"resource": resource, "state": "offline" if resource in self.offline else "online"}

    async def originate(self, **kwargs: Any) -> dict[str, Any]:
        self._record("originate", **kwargs)
        return {"id": kwargs.get("channel_id")}

    async def hangup(self, channel_id: str, reason: str = "normal") -> None:
        self._record("hangup", channel_id, reason=reason)

    async def continue_in_dialplan(self, channel_id: str, **kwargs: Any) -> None:
        self._record("continue_in_dialplan", channel_id, **kwargs)

    async def set_variable(self, channel_id: str, variable: str, value: str) -> None:
        self._record("set_variable", channel_id, variable, value)

    async def list_channels(self) -> list[dict[str, Any]]:
        return self.channels

    async def get_channel(self, channel_id: str) -> dict[str, Any]:
        return {"id": channel_id}

    async def ring(self, channel_id: str) -> None:
        self._record("ring", channel_id)

    async def close(self) -> None:
        return None


# ---------------------------------------------------------------- fixtures
@pytest.fixture(scope="session")
async def database() -> AsyncIterator[None]:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL not set")
    import asyncpg
    import frontdesk_db.models  # noqa: F401  (register tables on Base.metadata)
    from frontdesk_db import Base
    from sqlalchemy.engine import make_url

    from app.core.database import dispose_engine, get_engine

    url = make_url(TEST_DATABASE_URL)
    conn = await asyncpg.connect(
        user=url.username, password=url.password, host=url.host, port=url.port, database="postgres"
    )
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", url.database)
        if not exists:
            await conn.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await conn.close()

    engine = get_engine()
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)
    yield
    await dispose_engine()


@pytest.fixture
async def redis() -> AsyncIterator[Any]:
    from fakeredis import FakeAsyncRedis

    import app.integrations.event_bus as event_bus
    from app.core.redis import set_redis

    client = FakeAsyncRedis(decode_responses=True)
    set_redis(client)
    event_bus._bus = None  # rebuild the bus on the fake client
    yield client
    await client.flushall()
    set_redis(None)
    event_bus._bus = None


@pytest.fixture
def ari() -> Any:
    from app.integrations.asterisk import ari as ari_module

    fake = FakeAri()
    ari_module.set_ari(fake)  # type: ignore[arg-type]
    yield fake
    ari_module.set_ari(None)


@pytest.fixture
async def clean_db(database: None) -> AsyncIterator[None]:
    yield
    from frontdesk_db import Base

    from app.core.database import get_engine

    async with get_engine().begin() as conn:
        tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
        await conn.exec_driver_sql(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")


@pytest.fixture
async def client(clean_db: None, redis: Any, ari: FakeAri) -> AsyncIterator[Any]:
    import httpx
    from asgi_lifespan import LifespanManager

    from app.main import create_app

    app = create_app()
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            headers={"Origin": "http://localhost:3000"},
        ) as c:
            yield c


@pytest.fixture
async def session(clean_db: None) -> AsyncIterator[Any]:
    from app.core.database import get_sessionmaker

    async with get_sessionmaker()() as s:
        yield s


async def make_user(role: str = "admin", email: str | None = None, **extra: Any) -> Any:
    from frontdesk_db.enums import Role, UserStatus
    from frontdesk_db.models import User

    from app.core.database import get_sessionmaker
    from app.core.security import hash_password

    async with get_sessionmaker()() as s:
        user = User(
            email=email or f"{role}@example.com",
            full_name=extra.pop("full_name", f"Test {role.title()}"),
            role=Role(role),
            status=UserStatus(extra.pop("status", "active")),
            password_hash=hash_password(PASSWORD),
            **extra,
        )
        s.add(user)
        await s.commit()
        await s.refresh(user)
        return user


async def login(client: Any, email: str, password: str = PASSWORD) -> dict[str, str]:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
async def admin_headers(client: Any) -> dict[str, str]:
    await make_user("admin")
    return await login(client, "admin@example.com")


async def stream_events(redis: Any) -> list[str]:
    """Event types published to the domain event stream, oldest first."""
    from app.core.config import get_settings

    entries = await redis.xrange(get_settings().event_stream_key)
    return [fields["type"] for _, fields in entries]
