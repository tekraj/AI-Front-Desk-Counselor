"""Integration: public website chat <-> staff inbox, realtime events, internal agent API."""

from __future__ import annotations

from typing import Any

from tests.conftest import login, make_user, requires_db, stream_events

pytestmark = requires_db


async def start_chat(client: Any, message: str = "What are the BSc CSIT fees?") -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/public/chat/sessions",
        json={"visitor_name": "Sita", "site": "college.edu.np", "initial_message": message},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_visitor_chat_round_trip(client: Any, redis: Any) -> None:
    started = await start_chat(client)
    sid, vtoken = started["session_id"], started["visitor_token"]
    assert started["status"] == "waiting"
    assert started["realtime"]["channel"] == f"chat:session_{sid}"

    await make_user("operator")
    staff = await login(client, "operator@example.com")
    inbox = (
        await client.get("/api/v1/chat/sessions", params={"status": "waiting"}, headers=staff)
    ).json()
    assert [s["id"] for s in inbox["items"]] == [sid]

    assigned = await client.post(f"/api/v1/chat/sessions/{sid}/assign", json={}, headers=staff)
    assert assigned.status_code == 200 and assigned.json()["status"] == "active"
    reply = await client.post(
        f"/api/v1/chat/sessions/{sid}/messages",
        json={"content": "NPR 1,00,000/semester"},
        headers=staff,
    )
    assert reply.status_code == 201

    msgs = (
        await client.get(
            f"/api/v1/public/chat/sessions/{sid}/messages", headers={"X-Visitor-Token": vtoken}
        )
    ).json()
    contents = [m["content"] for m in msgs]
    assert contents[0] == "What are the BSc CSIT fees?"
    assert "NPR 1,00,000/semester" in contents

    types = await stream_events(redis)
    assert "chat.session.created" in types and "chat.message.created" in types
    assert "chat.session.status" in types  # visitor-safe status for the widget


async def test_visitor_token_is_required_and_scoped(client: Any) -> None:
    a = await start_chat(client)
    b = await start_chat(client, "another visitor")
    url = f"/api/v1/public/chat/sessions/{a['session_id']}/messages"
    assert (await client.get(url)).status_code in (401, 403)
    assert (await client.get(url, headers={"X-Visitor-Token": b["visitor_token"]})).status_code in (
        401,
        403,
    )


async def test_disallowed_origin_rejected(client: Any) -> None:
    resp = await client.post(
        "/api/v1/public/chat/sessions",
        json={"initial_message": "hi"},
        headers={"Origin": "https://evil.example"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "origin_forbidden"


async def test_returning_visitor_reopens_closed_chat(client: Any) -> None:
    started = await start_chat(client)
    sid = started["session_id"]
    await make_user("operator")
    staff = await login(client, "operator@example.com")
    assert (
        await client.post(f"/api/v1/chat/sessions/{sid}/close", headers=staff)
    ).status_code == 200
    resp = await client.post(
        f"/api/v1/public/chat/sessions/{sid}/messages",
        json={"content": "hello?"},
        headers={"X-Visitor-Token": started["visitor_token"]},
    )
    assert resp.status_code == 201
    reopened = (await client.get(f"/api/v1/chat/sessions/{sid}", headers=staff)).json()
    # Never assigned, so it goes back to the waiting queue.
    assert reopened["status"] == "waiting" and reopened["closed_at"] is None


async def test_agent_can_reply_with_service_key_only(client: Any) -> None:
    sid = (await start_chat(client))["session_id"]
    url = f"/api/v1/internal/chat/sessions/{sid}/messages"
    assert (await client.post(url, json={"content": "Hi!"})).status_code == 401
    assert (
        await client.post(url, json={"content": "Hi!"}, headers={"X-Service-Key": "wrong"})
    ).status_code == 401
    ok = await client.post(
        url,
        json={"content": "Hello, I am the AI counselor."},
        headers={"X-Service-Key": "test-service-key"},
    )
    assert ok.status_code == 201, ok.text
    assert ok.json()["sender_type"] == "agent"


async def test_viewer_cannot_reply(client: Any) -> None:
    sid = (await start_chat(client))["session_id"]
    await make_user("viewer")
    viewer = await login(client, "viewer@example.com")
    assert (await client.get(f"/api/v1/chat/sessions/{sid}", headers=viewer)).status_code == 200
    resp = await client.post(
        f"/api/v1/chat/sessions/{sid}/messages", json={"content": "x"}, headers=viewer
    )
    assert resp.status_code == 403
