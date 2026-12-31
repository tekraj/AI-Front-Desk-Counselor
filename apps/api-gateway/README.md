# FrontDesk API gateway (FastAPI)

The single entry point for the platform: authentication (JWT), users and
RBAC, documents, chat (staff and public widget), telephony control (Asterisk
ARI), speech proxy, realtime tokens (Centrifugo), and the internal API for
future agents. Database models come from the shared
[`frontdesk-db`](../../database/README.md) package.

## Run on the host

```bash
cp .env.example .env            # use the same secrets as the root .env
uv sync
make infra && make migrate      # from the repo root: Postgres, Redis, Centrifugo, Asterisk
uv run uvicorn app.main:app --reload --port 8000   # or `make gateway`
```

- OpenAPI docs: <http://localhost:8000/docs> (`DOCS_ENABLED`).
- Health: `/health/live` and `/health/ready` (database + Redis). The full
  dependency report is at `/api/v1/dashboard/services`.
- On startup, the first admin is created from `FIRST_ADMIN_*` if no admin
  exists.

CLI:

```bash
uv run python -m app.cli create-admin --email a@b.c --name "Admin"   # prompts for password
uv run python -m app.cli sync-devices                                # re-push SIP devices to Asterisk
```

### Seed a development administrator

Set `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD`, and optionally
`SEED_ADMIN_NAME` in the environment, then run:

```bash
uv run python -m app.cli seed-admin
```

The command is idempotent and is intended for development/test environments.
The Compose `migrate` service runs this command after Alembic upgrades, so
the configured seed administrator is created automatically only when missing.
For Docker Compose, export the variables from the root `.env` and run the
command inside the gateway container:

```bash
docker compose exec \
  -e SEED_ADMIN_EMAIL="$SEED_ADMIN_EMAIL" \
  -e SEED_ADMIN_PASSWORD="$SEED_ADMIN_PASSWORD" \
  api-gateway python -m app.cli seed-admin
```

## API overview (`/api/v1`)

| Prefix | What |
|---|---|
| `/auth` | login, refresh (rotating cookie), logout, me, change-password |
| `/users` | list, create, update (role, status, deactivate), roles, reset password, unlock, revoke sessions |
| `/documents` | upload (multipart), list/search/filter, metadata update, download, delete |
| `/chat` | staff inbox: sessions, messages, assign, close |
| `/public/chat` | visitor widget: start session, messages, realtime token, close (rate-limited, origin-checked) |
| `/calls` | history and filters, active, stats, detail, notes (`PATCH`), click-to-call, reject, hangup, monitor start/stop, transcript, recording (answering happens on the softphone over SIP) |
| `/telephony` | PBX status, SIP devices, credentials, rotate secret, sync |
| `/speech` | providers, TTS, STT, WebSocket `/speech/stt/stream` |
| `/realtime` | Centrifugo connection and subscription tokens |
| `/dashboard` | summary counters and series, service status |
| `/internal` | `X-Service-Key` only: active calls, transcript segments, call status, agent status |

Errors always have the shape
`{"error": {"code", "message", "details", "request_id"}}`.

## Code layout

`api/` (routers, DI) → `services/` (business logic, transactions, events) →
`repositories/` (queries) and `integrations/` (ARI, Centrifugo, Redis
Streams, speech, storage). Permissions are defined in
`core/permissions.py`, and event-to-channel routing in
`realtime/routing.py`. See [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md).

## Tests

```bash
uv run pytest                  # needs the dev Postgres: TEST_DATABASE_URL defaults via `make test-gateway`
uv run ruff check . && uv run ruff format --check . && uv run mypy app
```

Integration tests run against a real PostgreSQL database (`frontdesk_test`)
with fakeredis and a fake ARI client. No Asterisk, Centrifugo or speech
models are needed.
