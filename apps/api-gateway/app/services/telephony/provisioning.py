"""Translate a SipDevice into Asterisk PJSIP objects (auth, aor, endpoint)."""

from __future__ import annotations

from frontdesk_db.enums import DeviceType
from frontdesk_db.models import SipDevice

CONTEXT_INTERNAL = "from-internal"
CONTEXT_TRUNK = "from-trunk"


def pjsip_objects(device: SipDevice, secret: str, sip_domain: str) -> dict[str, dict[str, str]]:
    ext = device.extension
    is_gateway = device.device_type == DeviceType.GATEWAY
    is_webrtc = device.device_type == DeviceType.WEBRTC
    display = device.name.replace('"', "").replace("<", "").replace(">", "")

    auth = {"auth_type": "userpass", "username": ext, "password": secret}
    aor = {
        "max_contacts": "1" if is_webrtc else "2",
        "remove_existing": "yes",
        "qualify_frequency": "0" if is_webrtc else "30",
        "remove_unavailable": "no" if is_webrtc else "yes",
    }
    endpoint = {
        "aors": ext,
        "auth": ext,
        "context": CONTEXT_TRUNK if is_gateway else CONTEXT_INTERNAL,
        "disallow": "all",
        "allow": "opus,ulaw,alaw" if is_webrtc else "ulaw,alaw,g722,opus,gsm",
        "callerid": f'"{display}" <{ext}>',
        "from_domain": sip_domain,
        "direct_media": "no",
        "rtp_symmetric": "yes",
        "force_rport": "yes",
        "rewrite_contact": "yes",
        "dtmf_mode": "rfc4733",
        "device_state_busy_at": "1" if not is_gateway else "0",
    }
    if is_webrtc:
        endpoint["webrtc"] = "yes"
        endpoint["transport"] = "transport-ws"
    if is_gateway:
        # Accept caller ID supplied by the GSM gateway / trunk.
        endpoint["trust_id_inbound"] = "yes"
        endpoint["callerid"] = ""
        del endpoint["device_state_busy_at"]
    return {"auth": auth, "aor": aor, "endpoint": endpoint}
