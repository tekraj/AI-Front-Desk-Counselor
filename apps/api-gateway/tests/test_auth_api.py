"""Integration: JWT login, refresh rotation, reuse detection, lockout, logout."""

from __future__ import annotations

import asyncio
from typing import Any

from tests.conftest import PASSWORD, login, make_user, requires_db

pytestmark = requires_db


async def test_login_returns_access_token_and_refresh_cookie(client: Any) -> None:
    await make_user("operator")
    resp = await client.post(
        "/api/v1/auth/login", json={"email": "operator@example.com", "password": PASSWORD}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "operator"
    assert "calls:make" in body["user"]["permissions"]
    cookie = resp.headers["set-cookie"]
    assert "fd_refresh=" in cookie and "HttpOnly" in cookie and "Path=/api/v1/auth" in cookie
    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.status_code == 200 and me.json()["email"] == "operator@example.com"


async def test_wrong_password_and_unknown_user_look_identical(client: Any) -> None:
    await make_user("operator")
    a = await client.post(
        "/api/v1/auth/login", json={"email": "operator@example.com", "password": "nope-nope-1A"}
    )
    b = await client.post(
        "/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-1A"}
    )
    assert a.status_code == b.status_code == 401
    assert a.json()["error"]["code"] == b.json()["error"]["code"]


async def test_account_locks_after_repeated_failures(client: Any) -> None:
    await make_user("operator")
    for _ in range(5):
        await client.post(
            "/api/v1/auth/login",
            json={"email": "operator@example.com", "password": "bad-Password-1"},
        )
    resp = await client.post(
        "/api/v1/auth/login", json={"email": "operator@example.com", "password": PASSWORD}
    )
    assert resp.status_code in (401, 423)
    assert "lock" in resp.json()["error"]["code"]


async def test_protected_routes_require_a_token(client: Any) -> None:
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    bad = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert bad.status_code == 401


async def test_refresh_rotates_and_detects_reuse(client: Any) -> None:
    await make_user("operator")
    await login(client, "operator@example.com")
    old_cookie = client.cookies.get("fd_refresh")

    rotated = await client.post("/api/v1/auth/refresh")
    assert rotated.status_code == 200
    assert client.cookies.get("fd_refresh") != old_cookie

    # Replaying the old (already rotated) refresh token is treated as theft:
    # it fails AND revokes every session, including the freshly rotated one.
    client.cookies.set("fd_refresh", old_cookie, path="/api/v1/auth")
    replay = await client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "refresh_reused"
    access = rotated.json()["access_token"]
    assert (
        await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    ).status_code == 401


async def test_logout_invalidates_refresh_token(client: Any) -> None:
    await make_user("operator")
    await login(client, "operator@example.com")
    cookie = client.cookies.get("fd_refresh")
    assert (await client.post("/api/v1/auth/logout")).status_code == 200
    client.cookies.set("fd_refresh", cookie, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


async def test_change_password_revokes_existing_tokens(client: Any) -> None:
    await make_user("operator")
    headers = await login(client, "operator@example.com")
    resp = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": PASSWORD, "new_password": "Brand-New-Pass-42"},
    )
    assert resp.status_code == 200, resp.text
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    await asyncio.sleep(1.1)  # revocation has one-second resolution
    await login(client, "operator@example.com", "Brand-New-Pass-42")


async def test_inactive_user_cannot_log_in(client: Any) -> None:
    await make_user("operator", status="inactive")
    resp = await client.post(
        "/api/v1/auth/login", json={"email": "operator@example.com", "password": PASSWORD}
    )
    assert resp.status_code in (401, 403)
