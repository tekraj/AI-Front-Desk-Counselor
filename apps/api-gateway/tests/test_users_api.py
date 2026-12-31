"""Integration: user management and role-based access control."""

from __future__ import annotations

from typing import Any

from tests.conftest import login, make_user, requires_db

pytestmark = requires_db

NEW_USER = {
    "email": "new.operator@example.com",
    "full_name": "New Operator",
    "role": "operator",
    "password": "Welcome-To-FD-1",
}


async def test_admin_creates_user_who_can_then_log_in(
    client: Any, admin_headers: dict[str, str]
) -> None:
    resp = await client.post("/api/v1/users", json=NEW_USER, headers=admin_headers)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["role"] == "operator" and "password_hash" not in body
    await login(client, NEW_USER["email"], NEW_USER["password"])


async def test_duplicate_email_conflicts(client: Any, admin_headers: dict[str, str]) -> None:
    assert (
        await client.post("/api/v1/users", json=NEW_USER, headers=admin_headers)
    ).status_code == 201
    dup = await client.post(
        "/api/v1/users",
        json={**NEW_USER, "email": NEW_USER["email"].upper()},
        headers=admin_headers,
    )
    assert dup.status_code == 409


async def test_weak_password_rejected(client: Any, admin_headers: dict[str, str]) -> None:
    resp = await client.post(
        "/api/v1/users", json={**NEW_USER, "password": "alllowercase1"}, headers=admin_headers
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] in ("weak_password", "validation_error")


async def test_operator_cannot_manage_users(client: Any) -> None:
    await make_user("operator")
    headers = await login(client, "operator@example.com")
    assert (await client.get("/api/v1/users", headers=headers)).status_code == 403
    assert (await client.post("/api/v1/users", json=NEW_USER, headers=headers)).status_code == 403


async def test_viewer_cannot_escalate_via_profile_update(
    client: Any, admin_headers: dict[str, str]
) -> None:
    viewer = await make_user("viewer")
    headers = await login(client, "viewer@example.com")
    resp = await client.patch(f"/api/v1/users/{viewer.id}", json={"role": "admin"}, headers=headers)
    assert resp.status_code == 403


async def test_admin_cannot_demote_or_deactivate_themselves(
    client: Any, admin_headers: dict[str, str]
) -> None:
    me = (await client.get("/api/v1/auth/me", headers=admin_headers)).json()
    resp = await client.patch(
        f"/api/v1/users/{me['id']}", json={"status": "inactive"}, headers=admin_headers
    )
    assert resp.status_code in (403, 409, 422)


async def test_roles_endpoint_lists_matrix(client: Any, admin_headers: dict[str, str]) -> None:
    roles = (await client.get("/api/v1/users/roles", headers=admin_headers)).json()
    by_role = {r["role"]: r for r in roles}
    assert set(by_role) == {"admin", "supervisor", "operator", "viewer"}
    assert "users:write" not in by_role["viewer"]["permissions"]


async def test_search_and_pagination(client: Any, admin_headers: dict[str, str]) -> None:
    for i in range(3):
        await make_user("operator", email=f"op{i}@example.com", full_name=f"Ram Operator {i}")
    page = (
        await client.get(
            "/api/v1/users", params={"search": "ram", "page_size": 2}, headers=admin_headers
        )
    ).json()
    assert page["total"] == 3 and len(page["items"]) == 2 and page["pages"] == 2
