"""Database URL resolution shared by Alembic and tooling."""

from __future__ import annotations

import os

DEFAULT_DATABASE_URL = "postgresql+asyncpg://frontdesk:frontdesk@localhost:5432/frontdesk"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
