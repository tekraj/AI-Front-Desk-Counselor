# AI Admissions & Front Desk Counselor: Platform

The infrastructure and application platform for the BernHard CSIT *Agentic
AI* course project (see [docs/BernHard-CSIT-Agentic-AI-Syllabus.tex](docs/BernHard-CSIT-Agentic-AI-Syllabus.tex)).
It provides everything a front-desk AI agent needs to plug into: a staff
console, an API gateway with auth and RBAC, document management, real-time
website chat, telephony (WebRTC, SIP phones, GSM/SIP trunks), live call
monitoring, and local speech-to-text and text-to-speech.

**What is deliberately not here:** AI agents, MCP servers, RAG and embeddings.
Students build those in [apps/agents/](apps/agents/) and
[mcp-servers/](mcp-servers/) on top of the interfaces this platform exposes
(see [Extending with agents](#extending-with-agents)).

## Contents

- [Architecture](#architecture)
- [Repository layout](#repository-layout)
- [Quick start](#quick-start)
- [Development modes](#development-modes)
- [Services and ports](#services-and-ports)
- [Configuration](#configuration)
- [Features](#features)
- [Telephony and mobile phones](#telephony-and-mobile-phones)
- [Speech (STT/TTS)](#speech-stttts)
- [Embedding the website chat widget](#embedding-the-website-chat-widget)
- [Testing and linting](#testing-and-linting)
- [Production deployment](#production-deployment)
- [Extending with agents](#extending-with-agents)
- [Troubleshooting](#troubleshooting)

## Architecture

```
                       Browser (staff console, website widget, softphone)
                                │ HTTPS            │ WSS              │ WSS (SIP)
                                ▼                  ▼                  ▼
   ┌──────────────── Caddy (prod) / direct ports (dev) ─────────────────────┐
   │   /          /api, /health        /connection            /ws           │
   └────┬────────────────┬─────────────────┬───────────────────┬────────────┘
        ▼                ▼                 ▼                   ▼
   ┌─────────┐   ┌──────────────┐   ┌────────────┐      ┌────────────┐
   │ Next.js │   │ API gateway  │──►│ Centrifugo │      │  Asterisk  │◄── SIP phones,
   │ (UI     │   │ (FastAPI)    │   │ (realtime) │      │  (PBX)     │    GSM gateway,
   │  only)  │   │ auth · RBAC  │   └─────▲──────┘      └─────▲──────┘    ITSP trunk
   └─────────┘   │ docs · chat  │ publish │                   │ ARI
                 │ calls · …    ├─────────┘   ┌───────────────┘
                 └──┬───┬───┬───┘◄────────────┘
                    │   │   └──────────► Speech service (faster-whisper, Kokoro)
                    │   └──────────────► Redis (cache, refresh tokens, Streams)
                    └──────────────────► PostgreSQL 17 + pgvector
```

- **Next.js never touches the database.** Every operation goes through the
  gateway's versioned REST API (`/api/v1`). Real-time updates arrive over
  Centrifugo using tokens the gateway issues after an RBAC check.
- **Domain events** are written to the Redis Stream `fd:events`. A relay
  (consumer group) routes each event to Centrifugo channels. Future agents
  can read the same stream.
- **Asterisk** is controlled by the gateway over ARI. Devices are stored in
  PostgreSQL and pushed to Asterisk, and outbound calls are authorized by
  the gateway before they are originated.
- **All database code** (SQLAlchemy models, Alembic migrations, session
  factory) lives in the shared [database/](database/) package
  (`frontdesk_db`), with no business logic.

More detail, including the event flow, the channel map and the auth design,
is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Repository layout

```
apps/
  web/            Next.js 16 staff console + embeddable chat widget (UI only)
  api-gateway/    FastAPI gateway: the single entry point for all business logic
  speech/         Speech service: STT/TTS provider registry (local by default)
  agents/         (empty) student AI agents
database/         Shared DB package: ORM models, Alembic migrations, session
mcp-servers/      (empty) student MCP servers
infrastructure/
  pbx/            Asterisk image, dialplan, trunk examples (see its README)
  centrifugo/     Centrifugo config
  caddy/          Production reverse proxy (TLS, routing)
  postgres/ redis/
scripts/          generate-secrets.sh, helpers
docker-compose.yml       Production stack
docker-compose-dev.yml   Development stack (infra by default, apps via profile)
Makefile                 Common tasks (`make help`)
```

## Quick start

**Requirements:** Docker with Compose v2, plus GNU make. For running apps on
the host you also need [uv](https://docs.astral.sh/uv/) (Python 3.12 is
installed automatically) and Node.js 24.

```bash
make setup        # .env from .env.example, random secrets, uv/npm dependencies
make dev-docker   # everything in Docker with hot reload
```

Open <http://localhost:3000> and sign in with `FIRST_ADMIN_EMAIL` /
`FIRST_ADMIN_PASSWORD` from `.env` (default `admin@example.com` /
`ChangeMe-Admin-2026`; change it right away). The first start downloads
the speech models (about 400 MB) into a volume, so the first TTS or STT
request takes longer.

Then try it out:
1. **Documents**: upload a PDF.
2. Open <http://localhost:3000/widget/chat> in another window and send a
   message. It appears in **Chat** instantly.
3. **FrontDesk**: the browser softphone registers (allow the microphone).
   Dial `*43` for an echo test.
4. **Speech**: synthesize text, or transcribe from the microphone live.

## Development modes

| | Mode A: infra in Docker, apps on host | Mode B: everything in Docker |
|---|---|---|
| Start | `make infra`, then `make migrate`, then `make gateway`, `make speech` and `make web` in three terminals | `make dev-docker` |
| Best for | Debugging, IDE breakpoints, fastest reloads | Zero host setup |
| Config | per-app `.env` files (`apps/*/.env.example`) | root `.env` |

Both modes use the same compose file. The app containers are behind the
`apps` profile, so `make infra` starts only PostgreSQL, Redis, Centrifugo,
Asterisk and Mailpit. Source is bind-mounted in Mode B (uvicorn `--reload`,
`next dev`). Other useful targets: `make logs`, `make ps`, `make down`
(volumes are kept), `make migration m="add foo"`.

> In Mode A, copy each `apps/*/.env.example` to `.env` and use the **same**
> secrets as the root `.env` (`CENTRIFUGO_*`, `ARI_PASSWORD`, `POSTGRES_*`),
> because the infra containers read the root file.

## Services and ports

| Service | Dev host port | Notes |
|---|---|---|
| Web console | 3000 | Next.js |
| API gateway | 8000 | OpenAPI docs at `/docs` (off in the production stack: `DOCS_ENABLED=false`) |
| Speech service | 8200 | Internal; the browser goes through the gateway |
| Centrifugo | 8100 | WebSocket `/connection/websocket` |
| PostgreSQL | 5432 | pgvector image (extension enabled, no vector tables yet) |
| Redis | 6379 | |
| Asterisk | 5060 udp/tcp, 8088, 10000–10099/udp | SIP, ARI + WebRTC WS, RTP |
| Mailpit | 8025 (UI), 1025 (SMTP) | Local mail catcher for future email features |

Every port is configurable in `.env` (`*_PORT`) to avoid clashes. Health
endpoints: gateway `/health/live` and `/health/ready` (checks the database and
Redis, which are the critical dependencies), speech `/health/live` and
`/health/ready`. The full dependency report (Centrifugo, PBX, speech) is on
the **System** page (`GET /api/v1/dashboard/services`).

## Configuration

- **Root `.env`** drives Docker Compose and the Makefile (`make migrate`
  builds `DATABASE_URL` from its `POSTGRES_*` values). **`apps/*/.env`** files
  are for running the apps on the host. Every variable is
  documented in its `.env.example`.
- No secrets live in the code. `make secrets` (`scripts/generate-secrets.sh`)
  replaces every `change-me…` value with a random one. With
  `ENVIRONMENT=production` the gateway refuses to start if a secret is empty
  or still a placeholder, if the refresh cookie is not `Secure`, or if CORS
  allows `*`.
- Key groups: database (`POSTGRES_*`); auth (`SECRET_KEY`,
  `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`);
  `FIELD_ENCRYPTION_KEY` (Fernet, encrypts SIP passwords at rest); realtime
  (`CENTRIFUGO_*`); telephony (`ARI_*`, `PBX_*`, `SIP_*`, `TELEPHONY_*`);
  speech (`STT_PROVIDER`, `TTS_PROVIDER`, `WHISPER_MODEL`, `KOKORO_VOICE`,
  optional `DEEPGRAM_API_KEY` and `GROQ_API_KEY`); browser origins
  (`CORS_ORIGINS`, `PUBLIC_CHAT_ALLOWED_ORIGINS`,
  `CENTRIFUGO_ALLOWED_ORIGINS`).

## Features

**Auth and users.** JWT access tokens (15 min, in memory in the browser) plus
a rotating refresh JWT in an httpOnly, path-scoped `SameSite=Lax` cookie
(`Secure` in production). Refresh
tokens are allowlisted in Redis, and reusing a rotated token revokes the
whole session family. Passwords are hashed with Argon2id, and accounts lock
after repeated failures. "Sign out everywhere" and password changes revoke
existing tokens.

The four roles map to fine-grained permissions in
`apps/api-gateway/app/core/permissions.py`:

| Role | Can |
|---|---|
| admin | everything, including users, devices and system |
| supervisor | operations, live call monitoring, recordings |
| operator | answer chats and calls, upload documents |
| viewer | read-only dashboards, documents, chats, calls |

The UI hides what a role cannot do. The gateway enforces it on every
endpoint and every realtime channel.

**Documents.** Upload with a progress bar, content-type sniffing and a size
limit, plus metadata (title, category, tags, description), search, filter,
sort, download and delete. Rejected files are kept as `failed` records for
auditing, and their bytes are discarded.

**Chat.** A website visitor widget plus a staff inbox: real-time messages,
waiting/active/closed status, assignment, and history. Visitor channels
receive only their own messages and status, never staff details.

**FrontDesk telephony.** Browser softphone (sip.js), click-to-call,
answer/reject/end, incoming call dialog, active call bar, call history with
notes, transcripts and recordings.

**Live monitoring.** Supervisors watch up to four live calls at once, with
duration, a live transcript feed (once a transcriber publishes to
`/internal/calls/{id}/transcript`) and listen-in through their own device.
Access is limited to `calls:monitor`.

**Dashboard.** Live counters (active calls, waiting chats, documents,
devices) and charts.

## Telephony and mobile phones

Connecting a phone to the server does **not** let the platform make cellular
calls. You need one of:

- a **GSM-to-SIP gateway** with a SIM (GoIP, Dinstar…; recommended);
- a **USB GSM modem** with voice firmware (chan_dongle; lab use);
- an **ITSP SIP trunk** (production).

A mobile phone can be a **staff handset** through a SIP app (Linphone,
Zoiper), which uses Wi-Fi or data, not its own SIM. Without any trunk,
browser-to-browser and SIP-app extension calls still work fully.

Setup, NAT, ports, and the Android/iOS limitations are covered in
[infrastructure/pbx/README.md](infrastructure/pbx/README.md).

## Speech (STT/TTS)

The speech service ([apps/speech/](apps/speech/)) wraps providers behind one
interface and runs on the CPU by default:

| | Local (default) | Optional external |
|---|---|---|
| STT | faster-whisper (`base.en`, int8) | Deepgram, Groq Whisper |
| TTS | Kokoro-82M ONNX (`af_heart`) | Deepgram Aura, edge-tts |

Providers are selected per request (`provider`, `language`), or through the
`STT_PROVIDER` and `TTS_PROVIDER` defaults. External providers activate only
when their key is set, and nothing depends on a free API tier.

- **English** is supported out of the box.
- **Nepali and auto-detection** need a multilingual Whisper model
  (`WHISPER_MODEL=small` or larger, slower on the CPU). Language routing in
  the registry is already in place.
- Kokoro has no Nepali voice, so Nepali TTS needs an additional provider.

The gateway exposes `/api/v1/speech/{providers,tts,stt}` plus the WebSocket
`/api/v1/speech/stt/stream` (16 kHz PCM16) for live transcription.

## Embedding the website chat widget

```html
<script src="https://YOUR-DOMAIN/widget.js" data-site="college.edu.np"
        data-color="#3b5bdb" data-position="right" async></script>
```

The widget runs in an iframe served from your FrontDesk domain
(`/widget/chat`), so it works on any website with no origin configuration.
Only that path may be framed; every other page sends `X-Frame-Options: DENY`.
Origin allowlists (`PUBLIC_CHAT_ALLOWED_ORIGINS` in dev,
`PUBLIC_CHAT_EXTRA_ORIGINS` in production) matter only for a custom chat
client that calls `/api/v1/public/chat` directly from another domain.

## Testing and linting

```bash
make test           # everything below
make test-gateway   # 75 tests: unit + integration (real Postgres, fakeredis, fake ARI)
make test-db        # migrations: upgrade, drift check, downgrade, constraints
make test-speech    # speech registry/API with fake providers (no models needed)
make test-web       # tsc + eslint
make lint           # ruff + ruff format --check + mypy
```

Integration tests need the dev PostgreSQL (`make infra`). They create and use
a separate `frontdesk_test` database (override with `TEST_DATABASE_URL`).

## Production deployment

`docker-compose.yml` runs the full stack behind **Caddy**, which handles
automatic HTTPS and routes `/api` and `/health` to the gateway,
`/connection` to Centrifugo and `/ws` to Asterisk. ARI, the database and
`/api/v1/internal` are never exposed.

1. On a Linux server with a DNS name, run `cp .env.example .env && make secrets`.
2. Set `ENVIRONMENT=production`, `SITE_DOMAIN=frontdesk.example.edu`,
   `PBX_EXTERNAL_IP=<public IP>`, a strong `FIRST_ADMIN_PASSWORD`,
   and `SPEECH_SERVICE_API_KEY`. Browser origins are derived from
   `SITE_DOMAIN` automatically.
3. Open TCP 80/443 and, if you use SIP phones or trunks, UDP/TCP 5060 and UDP
   10000–10099. Restrict SIP to known networks where possible.
4. Run `make prod-build && make prod-up`. Migrations run once in the
   `migrate` service before the gateway starts.

Back up the `postgres-data`, `storage` and `recordings` volumes. Images run
as non-root users, with resource limits set on the speech service. Mailpit
binds to `127.0.0.1` only (reach it through an SSH tunnel), and its mailbox
can be read over POP3 (not IMAP).

## Extending with agents

The platform already exposes what an agent needs:

- **Service API keys** (`SERVICE_API_KEYS`, header `X-Service-Key`) for
  `/api/v1/internal/*`: list active calls, post transcript segments, update
  call status, publish agent status (`agents:status` channel).
- **Event stream** `fd:events` in Redis: consume it with your own consumer
  group to react to new chats, messages and calls.
- **Chat**: sender type `agent` already exists. **Calls**: the `ai-agent`
  dialplan context hands a call to the `ARI_AI_APP` Stasis app (for
  externalMedia or AudioSocket).
- **Speech**: call the speech service or the gateway's speech API.
- **pgvector** is installed. Add embedding tables as new migrations in
  `database/`.

## Troubleshooting

| Problem | Fix |
|---|---|
| Port already in use | Change the matching `*_PORT` in `.env` |
| Softphone never registers | Check that `SIP_WS_URL` is reachable. The microphone needs HTTPS or localhost |
| Calls connect but no audio (WSL2/Docker Desktop) | UDP forwarding into WSL is unreliable. Use mirrored networking (`networkingMode=mirrored` in `.wslconfig`) or a Linux host. Set `PBX_ICE_ADVERTISED_IP` to the address the browser can reach |
| Mobile app registers, no audio | Set `PBX_EXTERNAL_IP` to the host LAN or public IP, publish the RTP range, and disable SIP ALG on the router |
| Gateway `/health/ready` returns 503 | The database or Redis is unreachable. For Centrifugo, PBX and speech, check the **System** page |
| First TTS/STT request is slow | Models download on first use. Set `SPEECH_PRELOAD_MODELS=true` to load them at startup |
| 401 loops after changing `SECRET_KEY` | Expected: existing tokens become invalid. Sign in again |

Further reading: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md),
[database/README.md](database/README.md),
[apps/api-gateway/README.md](apps/api-gateway/README.md),
[apps/speech/README.md](apps/speech/README.md),
[apps/web/README.md](apps/web/README.md),
[infrastructure/pbx/README.md](infrastructure/pbx/README.md).
