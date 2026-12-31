# Architecture

This document explains how the FrontDesk platform fits together and the
reasons behind the main design choices. Setup and operations are covered in
the [root README](../README.md).

## Principles

1. **One entry point.** The FastAPI gateway owns every business rule, every
   permission check and all data access. The UI, future agents and the PBX
   reach the data only through it.
2. **The UI is only a UI.** Next.js renders pages and calls the gateway. It
   has no database driver, no server-side secrets and no API routes of its
   own.
3. **Shared data layer, no logic.** The `database/` package defines the
   schema (SQLAlchemy models plus Alembic). Any Python service, including
   future agents, imports it. Rules about who may do what live in the
   gateway's services.
4. **Events, not polling.** State changes become domain events, which fan
   out to browsers through Centrifugo and are available to agents in a Redis
   Stream.
5. **Local first.** Speech runs on the CPU with open models, telephony runs
   on a self-hosted Asterisk, and nothing requires a paid or free-tier cloud
   API.

## Components

| Component | Tech | Responsibility |
|---|---|---|
| `apps/web` | Next.js 16 (App Router, React 19), shadcn/ui on Base UI, TanStack Query, centrifuge-js, sip.js | Staff console, website chat widget, browser softphone |
| `apps/api-gateway` | FastAPI, SQLAlchemy 2 (async), PyJWT, redis-py, httpx | Auth, RBAC, users, documents, chat, telephony control, speech proxy, realtime tokens, internal agent API |
| `apps/speech` | FastAPI, faster-whisper, kokoro-onnx | STT/TTS provider registry |
| `database` | SQLAlchemy models, Alembic | Schema and migrations (`frontdesk_db`) |
| PostgreSQL 17 + pgvector | | System of record (pgvector is enabled for future RAG work) |
| Redis 7 | | Refresh-token allowlist, rate limits, leader locks, the `fd:events` stream, Centrifugo engine |
| Centrifugo v6 | | WebSocket fan-out to browsers |
| Asterisk 20 | PJSIP, ARI, chan_dongle | SIP/WebRTC media, trunks, recording, ChanSpy |
| Mailpit | | Local SMTP catcher (for future email features) |
| Caddy (prod) | | TLS termination and path routing |

## Gateway internals

```
app/
  api/            HTTP layer: routers, request/response schemas, DI (deps.py)
    v1/endpoints/ one module per resource; versioned under /api/v1
    health.py     /health/live, /health/ready (unversioned)
  services/       business logic: one class per use case area; owns transactions
  repositories/   query helpers over frontdesk_db models (no rules)
  schemas/        Pydantic models (validation, serialization)
  integrations/   adapters: Asterisk ARI, Centrifugo, Redis event bus, speech client, file storage
  realtime/       channel names, channel authorization, event-to-channel routing, relay
  core/           config, security (JWT, Argon2, Fernet), permissions, errors, logging,
                  middleware (request id, access log), rate limiting, leader election
  workers/        background tasks started from the app lifespan
  cli.py          create-admin, bootstrap, sync-devices
```

- **Request flow:** router → dependency injection (session, current user,
  permission guard) → service → repository and integrations → Pydantic
  response. Errors are `AppError` subclasses, which map to a consistent JSON
  shape `{ "error": { "code", "message", "details" } }` with the request id.
- **Background work in the lifespan:**
  - the **realtime relay**, which consumes `fd:events` through a consumer
    group and publishes to Centrifugo;
  - the **ARI listener**, which takes Asterisk events and drives the call
    state machine.

  The ARI listener runs under a Redis **leader lock**, so with several
  gateway replicas only one processes PBX events. The others take over if
  the leader dies.
- **Config** is a single `Settings` object (pydantic-settings) loaded from
  the environment. With `ENVIRONMENT=production` it refuses to start if
  secrets are placeholders, the refresh cookie is insecure, or CORS allows
  `*`.

## Authentication and authorization

```
POST /auth/login ──► access JWT (15 min, response body; kept in browser memory)
                 └─► refresh JWT (7 days, httpOnly cookie fd_refresh, path /api/v1/auth)
POST /auth/refresh ─► rotates: old jti removed from the Redis allowlist, new pair issued.
                      Presenting an already-rotated jti = theft → whole family revoked.
```

- Access tokens carry `sub`, `role`, `jti`, `exp` and a `type` claim. Refresh tokens
  cannot be used as access tokens and vice versa.
- A per-user `revoked_before` timestamp in Redis invalidates every token issued
  earlier. This backs "Sign out everywhere", password changes, deactivation
  and role changes.
- Permissions are fine-grained strings (`calls:monitor`, `documents:delete`…)
  mapped from four roles in `core/permissions.py`. Endpoints declare what
  they need (`require(Permission.X)`). `/auth/me` returns the effective
  permission list, which the UI uses only to hide controls; enforcement
  always happens on the server.
- **Service-to-service:** `X-Service-Key` (from `SERVICE_API_KEYS`) protects
  `/api/v1/internal/*`, the surface intended for agents and the future voice
  gateway. Caddy blocks it from the internet.
- **Website visitors** are anonymous. Starting a chat returns a session id
  plus a visitor token bound to that session. All public endpoints are
  rate-limited and origin-checked.

## Realtime

```
service ──XADD──► Redis Stream fd:events ──XREADGROUP──► RealtimeRelay ──► Centrifugo API ──► browsers
                                   └── (future) agent consumer groups
```

- Browsers never publish. They connect with a **connection token**, and for
  each private channel request a **subscription token** from
  `/api/v1/realtime/subscription-token`, which checks the user's permission for
  that channel.

| Channel | Receives | Requires |
|---|---|---|
| `dashboard:events` | counters changed (calls, documents, users, chats) | `dashboard:read` |
| `chat:inbox` | chat sessions and messages (staff view) | `chat:read` |
| `chat:session_<id>` | messages for one chat; `chat.session.status` | `chat:read`, or the visitor token for that session |
| `calls:events` | call created/updated/ended | `calls:read` |
| `monitor:call_<id>` | call state, live transcript segments, agent status for that call | `calls:monitor` |
| `agents:status` | agent heartbeat/status | `dashboard:read` |
| `user:<id>` | personal notifications, own calls | the user |

- **Privacy:** visitor channels receive only messages and a minimal status
  event, never the full staff-side session object (assignee name or email).
- Routing lives in `app/realtime/routing.py`, the single place that maps
  event types to channels.

## Telephony

The gateway is the brain and Asterisk is the muscle. Asterisk's dialplan
cannot place an external call unless the gateway sends it into the
`outbound-gated` context over ARI.

- **Outbound click-to-call:**
  1. The portal sends `POST /calls`.
  2. The gateway checks the `calls:make` permission and the number policy
     (blocked prefixes, allowlist), then picks a trunk.
  3. It creates the call row and originates the operator's own device.
  4. When the operator answers, Asterisk dials the number through `FD_TRUNK`.
  5. ARI events update the call row, and `call.*` events stream to the UI.
- **Inbound:**
  1. Trunk → `from-trunk` → `Stasis(frontdesk, inbound)`.
  2. The gateway records the call and rings the online operators
     (`ring-operators`). The portal shows the incoming-call dialog.
  3. Answer, reject and end are ARI operations authorized by the gateway.
- **Monitoring:** the gateway originates the supervisor's device into the
  `monitor` context (`ChanSpy qE`, listen only), records the monitor in the
  call metadata, and streams the transcript on `monitor:call_<id>`.
- **Devices:** the source of truth is PostgreSQL, with SIP secrets encrypted
  by Fernet. Devices are provisioned into Asterisk's realtime (astdb) over
  ARI, so adding a phone never needs a config reload.

See [infrastructure/pbx/README.md](../infrastructure/pbx/README.md) for
trunks, mobile phones and NAT.

## Speech

`apps/speech` keeps a **provider registry**. Each provider declares its kind
(STT or TTS), its languages and whether it is configured. A request names a
provider and language, or falls back to the defaults. The registry rejects a
provider that cannot serve the requested language. Local models load lazily,
or at startup with `SPEECH_PRELOAD_MODELS`, and are cached in a volume.

The gateway proxies speech for browsers (with auth and RBAC) and adds
`/speech/stt/stream`, a WebSocket that buffers 16 kHz PCM, segments it, and
returns partial and final transcripts. The same path will serve call audio
once a voice agent is added.

## Data model

Tables are `users`, `documents`, `chat_sessions`, `chat_messages`, `calls`,
`call_transcript_segments` and `sip_devices`. There are no embedding tables
yet. Enums are stored as `VARCHAR` with `CHECK` constraints, so adding a
value is a simple migration with no `ALTER TYPE`. Timestamps are
`timestamptz`, and ids are UUIDs. Details are in
[database/README.md](../database/README.md).

## Frontend

- **App Router with prerendered shells.** Pages are server components that
  render a client view. Authentication is restored on the client (refresh
  cookie → access token in memory), and API calls wait for that restore.
- **Data:** TanStack Query for server state. Realtime events invalidate or
  patch query caches, which avoids duplicating state.
- **Providers:** Theme → Query → Auth → Realtime (Centrifuge) → Softphone
  (sip.js `SessionManager`) → Sidebar shell.
- **Widget:** `/widget/chat` is a standalone page that the `public/widget.js`
  loader embeds in an iframe. It is the only framable route.

## Scaling notes

- The gateway is stateless: tokens live in Redis and the ARI listener uses a
  leader lock. It can be scaled horizontally behind Caddy.
- Centrifugo uses the Redis engine, so it can be scaled the same way.
- Speech is CPU-bound. Scale it with replicas, or switch STT to Deepgram or
  Groq per request.
- Asterisk handles roughly 50 concurrent calls with the default RTP range.
  Widen `PBX_RTP_START`/`PBX_RTP_END` for more.
