# PBX (Asterisk 20): telephony gateway

Asterisk is the media and signalling core of the FrontDesk platform. It
terminates browser WebRTC softphones, SIP phones and mobile SIP apps, and
connects to the outside world through a **trunk**: a GSM gateway, a USB GSM
modem or an ITSP SIP trunk. The API gateway controls it over **ARI**, so every
external call is authorized, audited and published to the portal in real time.

```
 Browser softphone (WebRTC) ─┐  wss /ws
 Mobile SIP app (Linphone…) ─┤  SIP 5060 + RTP 10000-10099/udp
 Desk phone / softphone ─────┤
                             ▼
                      ┌──────────────┐  ARI REST + events  ┌──────────────┐
                      │   Asterisk   │◄───────────────────►│ API gateway  │
                      └──────┬───────┘     (port 8088)     └──────────────┘
                             │ trunk (one of)
         ┌───────────────────┼─────────────────────┐
   GSM gateway (SIM)   USB modem (chan_dongle)   ITSP SIP trunk
   GoIP / Dinstar…     Huawei E1550/E173…        any SIP provider
```

## Read this first: what a "mobile phone integration" really needs

Plugging a phone into the server does **not** let the platform place cellular
calls through it. Phones do not expose their voice channel to a computer over
USB, and Android/iOS give no supported API that bridges call audio to another
system. There are three supported ways to reach the phone network:

| Option | Hardware/service | Good for | Caveats |
|---|---|---|---|
| **GSM-to-SIP gateway** (recommended) | GoIP-1/4, Dinstar, Yeastar TG… with a SIM | Real SIM number, reliable, 1–32 channels | Costs ~USD 60–400. Check local regulations on GSM gateways; some carriers block them |
| **USB GSM modem** (`chan_dongle`) | Huawei E1550/E173/E1752 with **voice-enabled firmware** | Cheap lab setup with a SIM | Old 3G modems only; 3G is being switched off in many countries; one call at a time; modest audio quality |
| **ITSP SIP trunk** | Account with a SIP provider (DID number) | Production quality, many channels, no hardware | Monthly cost; needs internet and (for inbound) a reachable PBX or provider registration |

A **mobile phone as a staff handset** is a different thing, and it is fully
supported: install a SIP app (Linphone, Zoiper, Groundwire, Acrobits) and
register it as a FrontDesk device. The phone then rings for inbound calls and
places calls through the platform's trunk. It uses Wi-Fi or mobile data, not
the phone's own SIM.

"Android SIM bridge" apps that turn an Android phone into a SIP gateway exist.
They rely on unofficial APIs, break across Android versions and are often
against carrier terms. They can be registered as a `gateway` device for
experiments, but they are not supported here.

## Concepts

- **Devices** live in the PostgreSQL `sip_devices` table and are managed from
  the portal (*Devices* page, `devices:manage` permission) or
  `/api/v1/telephony/devices`. The gateway pushes them into Asterisk's realtime
  store (astdb) over ARI; you never edit `pjsip.conf` to add a phone. Run
  `uv run python -m app.cli sync-devices` (or *Devices → Sync to PBX*) after
  restoring a database.
- **Device types**: `webrtc` (browser softphone, created automatically per
  operator), `softphone`, `mobile`, and `gateway` (a GSM gateway or SIP trunk
  that registers *to* Asterisk). Gateway devices use the `from-trunk` context.
  All other devices use `from-internal`.
- **Outbound policy**: devices cannot dial external numbers directly
  (`from-internal` refuses them). Operators place calls from the portal. The
  gateway checks the `calls:make` permission, the blocked prefixes
  (`TELEPHONY_BLOCKED_PREFIXES`, emergency and premium numbers by default)
  and the optional allowlist. It then originates the operator's device into
  `outbound-gated` with `FD_TRUNK` set to the chosen trunk.
- **Trunk selection**: the active `gateway` device marked **default
  outbound** wins. Otherwise `TELEPHONY_STATIC_TRUNK` is used (`dongle:dongle0`
  or a PJSIP endpoint name from `custom/pjsip_trunks.conf`). With neither,
  external calls fail with `422 no_outbound_gateway`, while internal
  extension calls keep working.
- **Inbound**: calls arriving on `from-trunk` enter the ARI app. The gateway
  creates the call record, publishes it to `calls:events`, and rings the
  online operators' devices (`TELEPHONY_INBOUND_ROUTE=operators`). If the
  gateway is down, Asterisk rings the fallback group so calls are not dropped.
- **Monitoring**: supervisors (`calls:monitor`) listen to live calls from
  *Monitoring*. The gateway originates the supervisor's device into the
  `monitor` context (`ChanSpy` with `q`uiet and `E` flags: listen only, no
  beep, no whisper). Every listen session is logged.
- **AI agent hook**: the `ai-agent` context hands a call to the `ARI_AI_APP`
  Stasis app, which is reserved for the future voice agent (externalMedia or
  AudioSocket). If no agent is connected, the call falls back to the
  operators.

### Dialplan contexts (`config/extensions.conf`)

| Context | Entered by | Purpose |
|---|---|---|
| `from-internal` | staff devices | extension-to-extension calls, `*43` echo test, `*44` playback test |
| `from-trunk` → `inbound` | gateways/trunks/dongle | inbound external calls, handed to ARI |
| `ring-operators` | gateway (ARI) | rings `FD_RING` (operator devices) with optional recording |
| `outbound-gated` | gateway (ARI originate) | authorized outbound calls via `FD_TRUNK` (`PJSIP/…@trunk` or `Dongle/…`) |
| `monitor` | gateway (ARI originate) | supervisor listen-in (`ChanSpy qE`) |
| `ai-agent` | future voice agent | Stasis hand-off to `ARI_AI_APP` |
| `sub-record` | subroutine | `MixMonitor` when `PBX_RECORD_CALLS=yes` |

## Configuration

The container renders `config/*.conf` with `envsubst` at start, then copies
any `custom/*.conf` over the rendered files. Main variables (root `.env`):

| Variable | Meaning |
|---|---|
| `ARI_USERNAME` / `ARI_PASSWORD` | ARI credentials shared with the gateway |
| `PBX_EXTERNAL_IP` | IP that phones use to reach the PBX; sets PJSIP `external_media_address`/`external_signaling_address`. Leave empty for browser-only local dev. LAN IP for phones on Wi-Fi, public IP for remote phones. **Required** in production |
| `PBX_ICE_ADVERTISED_IP` | Address offered as the ICE candidate to WebRTC browsers (default `127.0.0.1` in dev) |
| `PBX_SIP_PORT`, `PBX_HTTP_PORT`, `PBX_RTP_START`–`PBX_RTP_END` | Published ports (RTP range defaults to 10000–10099, i.e. about 50 concurrent calls) |
| `PBX_RECORD_CALLS` | `yes` to record calls (WAV in the `recordings` volume). **Tell callers** where the law requires consent |
| `PBX_RING_TIMEOUT` | Seconds to ring before giving up |
| `TELEPHONY_STATIC_TRUNK` | Fallback outbound trunk (`dongle:dongle0` or a PJSIP endpoint name) |
| `DONGLE_ENABLED`, `DONGLE_IMEI` | Enable chan_dongle (see below) |

## Setting up a trunk

### A. GSM gateway (GoIP, Dinstar, …)

1. In the portal, open **Devices → Add device**. Choose type **Gateway**, an
   extension such as `9001`, a display name, and tick **Default outbound**.
   Copy the generated SIP username and password.
2. In the gateway's web UI, configure SIP registration (wording varies by
   vendor): SIP server/proxy is the PBX host (`PBX_EXTERNAL_IP`) on port
   `5060`, and the user/auth ID and password are the values from step 1.
   Use codec G.711 (PCMU/PCMA).
3. Set the gateway's GSM→SIP routing to forward inbound calls to the
   registered account. Set SIP→GSM to allow calls from it.
4. The device shows **Online** on the Devices page once it registers.
   Outbound calls from the FrontDesk page now leave through the SIM, and
   calls to the SIM number ring the operators.

### B. USB GSM modem (chan_dongle)

Requires a Huawei modem with **voice enabled** (E1550, E173, E1752 and
similar, sometimes after a firmware change) and a SIM with the PIN disabled.

1. Plug the modem into the Docker host and find its serial ports
   (`ls /dev/ttyUSB*`; usually three appear, where `ttyUSB1` is audio and
   `ttyUSB2` is data). Get the IMEI (`AT+CGSN` or the label).
2. Create `docker-compose.override.yml` next to the compose file. Compose
   merges it automatically for the dev file; for production pass it with an
   extra `-f`:
   ```yaml
   services:
     asterisk:
       devices:
         - /dev/ttyUSB1:/dev/ttyUSB1
         - /dev/ttyUSB2:/dev/ttyUSB2
       environment:
         DONGLE_AUDIO: /dev/ttyUSB1
         DONGLE_DATA: /dev/ttyUSB2
   ```
3. In `.env`, set `DONGLE_ENABLED=yes`, `DONGLE_IMEI=<imei>` and
   `TELEPHONY_STATIC_TRUNK=dongle:dongle0`, then recreate the container
   (`docker compose … up -d asterisk api-gateway`).
4. Check the modem with
   `docker compose exec asterisk asterisk -rx "dongle show devices"`.
   The state should read `Free`.

Inbound calls to the SIM enter `from-trunk`. SMS is received by chan_dongle
but not yet surfaced in the platform.

**WSL2:** USB devices need [usbipd-win](https://learn.microsoft.com/windows/wsl/connect-usb)
to be attached to the WSL VM before Docker can see them.

### C. ITSP SIP trunk

1. Copy `custom/pjsip_trunks.conf.example` to `custom/pjsip_trunks.conf`
   (this file is gitignored because it holds credentials). Fill in the
   provider host, username and password, and keep the endpoint name `itsp`
   or choose your own.
2. In `.env`, set `TELEPHONY_STATIC_TRUNK=itsp` (the endpoint name), then
   restart `asterisk` and `api-gateway`.
3. Check the trunk with
   `docker compose exec asterisk asterisk -rx "pjsip show registrations"`.
   It should report `Registered`.
4. Ask the provider to deliver your DID to the registration. Inbound calls
   enter `from-trunk` through the `identify` section.

If the provider authenticates by IP instead of registration, drop the
`registration` section and list the provider's IPs in `identify`.

## Staff devices

- **Browser softphone**: automatic. Every user with `calls:make` gets a
  `webrtc` device. The portal registers it over `wss://<site>/ws` (prod) or
  `ws://localhost:8088/ws` (dev). Mic access needs HTTPS or `localhost`.
- **Mobile SIP app** (Linphone, free, recommended; also Zoiper or Groundwire):
  1. Add a device of type **Mobile** for the user, then open
     *Devices → ⋯ → Credentials* to see the SIP username, password and URI.
  2. In the app, enter the username, password and domain (`PBX_EXTERNAL_IP`
     or your SIP domain), with transport UDP and port 5060.
  3. Set `PBX_EXTERNAL_IP` to the host's **LAN IP** when the phone is on the
     same Wi-Fi, or to the **public IP** (with ports forwarded) when it is
     remote.
  4. Dial `*43` (echo test) to verify the audio path in both directions.
  - iOS and Android suspend background apps, so reliable ringing needs an app
    with push support (Groundwire, Acrobits, Linphone's push gateway) or the
    app kept in the foreground. This is a mobile OS limitation, not a PBX one.
- **Desk phones / desktop softphones**: type **Softphone**, same settings.

## Networking, NAT and firewall

| Port | Protocol | Who needs it |
|---|---|---|
| 5060 | UDP/TCP | SIP phones, gateways, ITSP |
| 10000–10099 | UDP | RTP media (all calls) |
| 8088 | TCP | ARI and the WebRTC WebSocket. **Dev only**: in production Caddy proxies `/ws` and ARI stays on the internal network |

- One-way or no audio is almost always NAT. Set `PBX_EXTERNAL_IP` correctly,
  publish the full RTP range, and disable "SIP ALG" on consumer routers.
- **WSL2 / Docker Desktop**: UDP port forwarding from Windows into WSL is
  unreliable for RTP. Use WSL **mirrored networking**
  (`networkingMode=mirrored` in `%UserProfile%\.wslconfig`) or run the stack
  on a Linux host when testing phones on the LAN. Browser softphones on the
  same machine work in either mode.
- Exposing SIP to the internet attracts scanners immediately. Keep the long
  random device passwords the platform generates (rotate them from *Devices*),
  and restrict 5060 to known networks with a firewall where possible.

## Troubleshooting

```bash
docker compose -f docker-compose-dev.yml exec asterisk asterisk -rvvv   # live console
asterisk -rx "pjsip show endpoints"       # devices and registration state
asterisk -rx "pjsip show contacts"        # where each device registered from
asterisk -rx "pjsip set logger on"        # SIP trace
asterisk -rx "rtp set debug on"           # media trace (no-audio problems)
asterisk -rx "ari show apps"              # gateway connected? (frontdesk app)
asterisk -rx "dongle show devices"        # USB modem state
```

| Symptom | Check |
|---|---|
| Softphone shows *Disconnected* | `SIP_WS_URL` reachable from the browser (dev: port 8088; prod: Caddy `/ws`), page served over HTTPS or localhost |
| Device registers but no audio | `PBX_EXTERNAL_IP`/`PBX_ICE_ADVERTISED_IP`, RTP range published, WSL2 networking |
| `422 no_outbound_gateway` | no default gateway device and `TELEPHONY_STATIC_TRUNK` empty |
| Calls refused with "number blocked" | `TELEPHONY_BLOCKED_PREFIXES` / allowlist |
| Inbound rings nobody | No operator softphone online. Check *FrontDesk* registration state |
| Device changes not applied | `sync-devices` (gateway was down when the device was edited) |
