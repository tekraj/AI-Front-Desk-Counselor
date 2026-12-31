"""Operational CLI.

uv run python -m app.cli create-admin --email a@b.c --name "Admin"   (prompts for password)
uv run python -m app.cli bootstrap        (FIRST_ADMIN_* env vars; idempotent)
uv run python -m app.cli sync-devices     (push all SIP devices to Asterisk)
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys
from datetime import UTC, datetime

from frontdesk_db.enums import Role, UserStatus
from frontdesk_db.models import User
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import dispose_engine, get_sessionmaker
from app.core.exceptions import AppError
from app.core.logging import configure_logging
from app.core.redis import close_redis
from app.core.security import hash_password
from app.integrations.asterisk.ari import close_ari
from app.schemas.user import UserCreate
from app.services.telephony.devices import DeviceService
from app.services.users import UserService


async def _create_admin(email: str, name: str, password: str) -> None:
    async with get_sessionmaker()() as session:
        user = await UserService(session).create(
            UserCreate(email=email, full_name=name, password=password, role=Role.ADMIN)
        )
        print(f"Created admin {user.email} ({user.id})")


async def _bootstrap() -> None:
    s = get_settings()
    if not (s.first_admin_email and s.first_admin_password):
        print("FIRST_ADMIN_EMAIL / FIRST_ADMIN_PASSWORD not set; nothing to do")
        return
    async with get_sessionmaker()() as session:
        user = await UserService(session).ensure_bootstrap_admin(
            s.first_admin_email, s.first_admin_password.get_secret_value(), s.first_admin_name
        )
        print(f"Bootstrap admin created: {user.email}" if user else "An admin already exists")


async def _seed_admin() -> None:
    email = os.environ.get("SEED_ADMIN_EMAIL")
    password = os.environ.get("SEED_ADMIN_PASSWORD")
    name = os.environ.get("SEED_ADMIN_NAME", "System Administrator")
    if not email or not password:
        print("SEED_ADMIN_EMAIL / SEED_ADMIN_PASSWORD not set; nothing to do")
        return

    async with get_sessionmaker()() as session:
        existing = await session.scalar(select(User).where(User.email == email))
        if existing:
            print(f"Admin already exists: {email}")
            return

        now = datetime.now(UTC)
        user = User(
            email=email,
            full_name=name,
            role=Role.ADMIN,
            status=UserStatus.ACTIVE,
            password_hash=hash_password(password),
            password_changed_at=now,
        )
        session.add(user)
        await session.commit()
        print(f"Seeded admin {user.email} ({user.id})")


async def _sync_devices() -> None:
    async with get_sessionmaker()() as session:
        ok, failed = await DeviceService(session).sync_all()
        print(f"Synced {ok} device(s), {failed} failed")


async def _run(args: argparse.Namespace) -> int:
    try:
        if args.command == "create-admin":
            password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password: ")
            await _create_admin(args.email, args.name, password)
        elif args.command == "bootstrap":
            await _bootstrap()
        elif args.command == "seed-admin":
            await _seed_admin()
        elif args.command == "sync-devices":
            await _sync_devices()
    except AppError as exc:
        print(f"Error: {exc.message}", file=sys.stderr)
        return 1
    finally:
        await close_ari()
        await close_redis()
        await dispose_engine()
    return 0


def main() -> None:
    configure_logging(get_settings().log_level, json_logs=False)
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-admin")
    create.add_argument("--email", required=True)
    create.add_argument("--name", default="Administrator")
    sub.add_parser("bootstrap")
    sub.add_parser("seed-admin")
    sub.add_parser("sync-devices")
    raise SystemExit(asyncio.run(_run(parser.parse_args())))


if __name__ == "__main__":
    main()
