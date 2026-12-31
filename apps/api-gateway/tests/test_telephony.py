"""Integration: SIP device provisioning, click-to-call, ARI call state machine, monitoring."""

from __future__ import annotations

from typing import Any

from frontdesk_db.enums import CallStatus
from frontdesk_db.models import Call
from sqlalchemy import select

from app.core.database import get_sessionmaker
from app.services.telephony.ari_events import CallEventProcessor
from tests.conftest import FakeAri, login, make_user, requires_db, stream_events

pytestmark = requires_db


async def create_device(client: Any, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    resp = await client.post("/api/v1/telephony/devices", json=body, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def get_call(call_id: str | None = None, channel_id: str | None = None) -> Call:
    async with get_sessionmaker()() as s:
        stmt = (
            select(Call).where(Call.id == call_id)
            if call_id
            else select(Call).where(Call.channel_id == channel_id)
        )
        return (await s.execute(stmt)).scalar_one()


async def test_device_is_pushed_to_pbx_and_secret_is_encrypted(
    client: Any, admin_headers: dict[str, str], ari: FakeAri
) -> None:
    dev = await create_device(client, admin_headers, name="Reception mobile", device_type="mobile")
    ext = dev["extension"]
    pushed = {(args[0], args[1]) for args, _ in ari.called("put_config")}
    assert {("auth", ext), ("aor", ext), ("endpoint", ext)} <= pushed
    auth_fields = next(args[2] for args, _ in ari.called("put_config") if args[0] == "auth")
    creds = (
        await client.get(
            f"/api/v1/telephony/devices/{dev['id']}/credentials", headers=admin_headers
        )
    ).json()
    assert creds["password"] and creds["username"] == ext
    assert auth_fields["password"] == creds["password"]

    async with get_sessionmaker()() as s:
        from frontdesk_db.models import SipDevice

        row = (await s.execute(select(SipDevice).where(SipDevice.extension == ext))).scalar_one()
        assert creds["password"] not in row.secret_encrypted  # stored encrypted


async def test_softphone_is_auto_provisioned_per_operator(client: Any, ari: FakeAri) -> None:
    await make_user("operator")
    headers = await login(client, "operator@example.com")
    first = (await client.get("/api/v1/telephony/softphone", headers=headers)).json()
    second = (await client.get("/api/v1/telephony/softphone", headers=headers)).json()
    assert first["extension"] == second["extension"]
    assert first["ws_url"] and first["sip_uri"].startswith("sip:")

    aor_fields = next(args[2] for args, _ in ari.called("put_config") if args[0] == "aor")
    assert aor_fields["qualify_frequency"] == "0"
    assert aor_fields["remove_unavailable"] == "no"

    endpoint_fields = next(args[2] for args, _ in ari.called("put_config") if args[0] == "endpoint")
    assert endpoint_fields["from_domain"] == "pbx.lan"


async def test_outbound_requires_a_gateway(client: Any, admin_headers: dict[str, str]) -> None:
    resp = await client.post(
        "/api/v1/calls/outbound", json={"destination": "9841234567"}, headers=admin_headers
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "no_outbound_gateway"


async def test_outbound_call_originates_via_gateway(
    client: Any, admin_headers: dict[str, str], ari: FakeAri, redis: Any
) -> None:
    gw = await create_device(
        client, admin_headers, name="GoIP", device_type="gateway", is_default_outbound=True
    )
    resp = await client.post(
        "/api/v1/calls/outbound", json={"destination": "+977 984-1234567"}, headers=admin_headers
    )
    assert resp.status_code == 201, resp.text
    call = resp.json()
    assert call["direction"] == "outbound" and call["status"] == "initiated"
    assert call["callee_number"] == "+9779841234567" and call["trunk"] == gw["extension"]

    ((_, kwargs),) = ari.called("originate")
    assert kwargs["context"] == "outbound-gated"
    assert kwargs["extension"] == "+9779841234567"
    assert kwargs["variables"]["FD_TRUNK"] == gw["extension"]
    assert kwargs["variables"]["FD_CALL_ID"] == call["id"]
    assert "call.created" in await stream_events(redis)


async def test_blocked_number_and_offline_device(
    client: Any, admin_headers: dict[str, str], ari: FakeAri
) -> None:
    await create_device(
        client, admin_headers, name="GoIP", device_type="gateway", is_default_outbound=True
    )
    blocked = await client.post(
        "/api/v1/calls/outbound", json={"destination": "112"}, headers=admin_headers
    )
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "number_blocked"

    soft = (await client.get("/api/v1/telephony/softphone", headers=admin_headers)).json()
    ari.offline.add(soft["extension"])
    offline = await client.post(
        "/api/v1/calls/outbound", json={"destination": "9841234567"}, headers=admin_headers
    )
    assert offline.status_code == 409 and offline.json()["error"]["code"] == "device_offline"
    assert not ari.called("originate")


async def test_viewer_cannot_place_calls(client: Any) -> None:
    await make_user("viewer")
    headers = await login(client, "viewer@example.com")
    resp = await client.post(
        "/api/v1/calls/outbound", json={"destination": "9841234567"}, headers=headers
    )
    assert resp.status_code == 403


async def test_inbound_call_lifecycle_answered_by_operator(
    client: Any, admin_headers: dict[str, str], ari: FakeAri, redis: Any
) -> None:
    operator = await make_user("operator")
    op_headers = await login(client, "operator@example.com")
    soft = (await client.get("/api/v1/telephony/softphone", headers=op_headers)).json()
    processor = CallEventProcessor(get_sessionmaker(), ari=ari)  # type: ignore[arg-type]

    channel = {
        "id": "1700000000.1",
        "name": "PJSIP/1001-00000001",
        "caller": {"number": "9841000000", "name": "Hari"},
    }
    await processor.handle(
        {"type": "StasisStart", "args": ["inbound", "015555555"], "channel": channel}
    )
    call = await get_call(channel_id=channel["id"])
    assert call.status == CallStatus.RINGING and call.caller_number == "9841000000"
    ring = [args for args, _ in ari.called("set_variable") if args[1] == "FD_RING"]
    assert ring and f"PJSIP/{soft['extension']}" in ring[0][2]
    ((_, cont),) = ari.called("continue_in_dialplan")
    assert cont["context"] == "ring-operators"

    peer = {"id": "1700000000.2", "name": f"PJSIP/{soft['extension']}-00000002"}
    await processor.handle(
        {"type": "Dial", "caller": channel, "peer": peer, "dialstatus": "ANSWER"}
    )
    call = await get_call(channel_id=channel["id"])
    assert call.status == CallStatus.IN_PROGRESS and call.answered_by_id == operator.id

    await processor.handle(
        {"type": "ChannelDestroyed", "channel": channel, "cause_txt": "Normal Clearing"}
    )
    call = await get_call(channel_id=channel["id"])
    assert call.status == CallStatus.COMPLETED
    assert call.duration_seconds is not None and call.ended_at is not None
    types = await stream_events(redis)
    assert types.count("call.created") == 1 and "call.updated" in types and "call.ended" in types


async def test_unanswered_inbound_call_is_missed(client: Any, ari: FakeAri) -> None:
    processor = CallEventProcessor(get_sessionmaker(), ari=ari)  # type: ignore[arg-type]
    channel = {
        "id": "1700000001.1",
        "name": "PJSIP/1001-0000000a",
        "caller": {"number": "9842000000"},
    }
    await processor.handle({"type": "StasisStart", "args": ["inbound"], "channel": channel})
    # Duplicate StasisStart (e.g. re-entry) must not create a second call.
    await processor.handle({"type": "StasisStart", "args": ["inbound"], "channel": channel})
    await processor.handle(
        {"type": "ChannelDestroyed", "channel": channel, "cause_txt": "No answer"}
    )
    call = await get_call(channel_id=channel["id"])
    assert call.status == CallStatus.MISSED


async def test_reconnect_finalises_calls_that_ended_while_disconnected(
    client: Any, ari: FakeAri
) -> None:
    processor = CallEventProcessor(get_sessionmaker(), ari=ari)  # type: ignore[arg-type]
    channel = {
        "id": "1700000002.1",
        "name": "PJSIP/1001-0000000b",
        "caller": {"number": "9843000000"},
    }
    await processor.handle({"type": "StasisStart", "args": ["inbound"], "channel": channel})
    ari.channels = []  # Asterisk no longer knows the channel
    await processor.on_connect()
    call = await get_call(channel_id=channel["id"])
    assert call.status == CallStatus.MISSED and call.hangup_cause == "lost_while_disconnected"


async def test_monitoring_requires_permission_and_a_connected_call(
    client: Any, admin_headers: dict[str, str], ari: FakeAri
) -> None:
    processor = CallEventProcessor(get_sessionmaker(), ari=ari)  # type: ignore[arg-type]
    channel = {
        "id": "1700000003.1",
        "name": "PJSIP/1001-0000000c",
        "caller": {"number": "9844000000"},
    }
    await processor.handle({"type": "StasisStart", "args": ["inbound"], "channel": channel})
    call = await get_call(channel_id=channel["id"])

    not_yet = await client.post(f"/api/v1/calls/{call.id}/monitor", headers=admin_headers)
    assert not_yet.status_code == 409

    await processor.handle(
        {
            "type": "Dial",
            "caller": channel,
            "dialstatus": "ANSWER",
            "peer": {"id": "x.2", "name": "PJSIP/2001-1"},
        }
    )
    await make_user("operator")
    op = await login(client, "operator@example.com")
    assert (await client.post(f"/api/v1/calls/{call.id}/monitor", headers=op)).status_code == 403

    ok = await client.post(f"/api/v1/calls/{call.id}/monitor", headers=admin_headers)
    assert ok.status_code == 200, ok.text
    ((_, kwargs),) = [c for c in ari.called("originate") if c[1]["context"] == "monitor"]
    assert kwargs["variables"]["FD_SPY_TARGET"] == channel["name"]
    assert ok.json()["monitor_channel_id"].startswith("fd-mon-")


async def test_internal_transcripts_are_stored_and_streamed(
    client: Any, admin_headers: dict[str, str], ari: FakeAri, redis: Any
) -> None:
    processor = CallEventProcessor(get_sessionmaker(), ari=ari)  # type: ignore[arg-type]
    channel = {
        "id": "1700000004.1",
        "name": "PJSIP/1001-0000000d",
        "caller": {"number": "9845000000"},
    }
    await processor.handle({"type": "StasisStart", "args": ["inbound"], "channel": channel})
    call = await get_call(channel_id=channel["id"])
    url = f"/api/v1/internal/calls/{call.id}/transcripts"
    key = {"X-Service-Key": "test-service-key"}
    await client.post(
        url, json={"speaker": "caller", "text": "Namaste", "is_final": False}, headers=key
    )
    final = await client.post(
        url, json={"speaker": "caller", "text": "Namaste, fees?", "is_final": True}, headers=key
    )
    assert final.status_code == 202
    transcript = (
        await client.get(f"/api/v1/calls/{call.id}/transcript", headers=admin_headers)
    ).json()
    assert [t["text"] for t in transcript] == ["Namaste, fees?"]  # partials are not persisted
    assert (await stream_events(redis)).count("call.transcript") == 2


async def test_realtime_subscription_tokens_follow_rbac(
    client: Any, admin_headers: dict[str, str]
) -> None:
    await make_user("operator")
    op = await login(client, "operator@example.com")
    url = "/api/v1/realtime/subscription-token"
    assert (await client.post(url, json={"channel": "chat:inbox"}, headers=op)).status_code == 200
    monitor = "monitor:call_6f1c0b8e-6f55-4c59-9a8f-3f2b1d2f9a10"
    assert (await client.post(url, json={"channel": monitor}, headers=op)).status_code == 403
    assert (
        await client.post(url, json={"channel": monitor}, headers=admin_headers)
    ).status_code == 200
    assert (
        await client.post(url, json={"channel": "made:up"}, headers=admin_headers)
    ).status_code == 403


async def test_static_trunk_used_when_no_gateway_device(
    client: Any, admin_headers: dict[str, str], ari: FakeAri, monkeypatch: Any
) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "telephony_static_trunk", "dongle:dongle0")
    resp = await client.post(
        "/api/v1/calls/outbound", json={"destination": "9841234567"}, headers=admin_headers
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["trunk"] == "dongle:dongle0"
    ((_, kwargs),) = ari.called("originate")
    assert kwargs["variables"]["FD_TRUNK"] == "dongle:dongle0"
    status = (await client.get("/api/v1/telephony/status", headers=admin_headers)).json()
    assert status["default_outbound_gateway"] == "dongle:dongle0"
