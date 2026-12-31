"""Migrations apply cleanly to an empty database and match the ORM models.

Requires ``TEST_DATABASE_URL`` (any database name; a sibling database named
``<name>_migrations`` is created and dropped around the test).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not BASE_URL, reason="TEST_DATABASE_URL not set")


async def _admin(sql: str) -> None:
    import asyncpg

    url = make_url(BASE_URL)
    conn = await asyncpg.connect(
        user=url.username, password=url.password, host=url.host, port=url.port, database="postgres"
    )
    try:
        await conn.execute(sql)
    finally:
        await conn.close()


@pytest.fixture(scope="module")
def migrations_url() -> str:
    url = make_url(BASE_URL)
    name = f"{url.database}_migrations"
    asyncio.run(_admin(f'DROP DATABASE IF EXISTS "{name}"'))
    asyncio.run(_admin(f'CREATE DATABASE "{name}"'))
    yield url.set(database=name).render_as_string(hide_password=False)
    asyncio.run(_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


def alembic(url: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=ROOT,
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
        check=False,
    )


def test_upgrade_check_and_downgrade(migrations_url: str) -> None:
    up = alembic(migrations_url, "upgrade", "head")
    assert up.returncode == 0, up.stderr
    # `alembic check` fails if the models and the migrated schema differ.
    check = alembic(migrations_url, "check")
    assert check.returncode == 0, check.stdout + check.stderr
    down = alembic(migrations_url, "downgrade", "base")
    assert down.returncode == 0, down.stderr
    again = alembic(migrations_url, "upgrade", "head")
    assert again.returncode == 0, again.stderr


def test_enum_check_constraints_are_enforced(migrations_url: str) -> None:
    import asyncpg

    assert alembic(migrations_url, "upgrade", "head").returncode == 0
    url = make_url(migrations_url)

    async def run() -> None:
        conn = await asyncpg.connect(
            user=url.username,
            password=url.password,
            host=url.host,
            port=url.port,
            database=url.database,
        )
        try:
            with pytest.raises(asyncpg.CheckViolationError):
                await conn.execute(
                    "INSERT INTO users (id, email, full_name, password_hash, role, status, "
                    "failed_login_attempts, created_at, updated_at) VALUES "
                    "(gen_random_uuid(), 'x@example.com', 'X', 'h', 'superuser', 'active', 0, "
                    "now(), now())"
                )
        finally:
            await conn.close()

    asyncio.run(run())
