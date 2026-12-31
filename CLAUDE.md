# FrontDesk platform

Platform for an AI admissions and front-desk counselor (course project, see
`docs/BernHard-CSIT-Agentic-AI-Syllabus.tex`). Overview: @README.md. Design:
@docs/ARCHITECTURE.md.

## Layout

- `apps/web`: Next.js 16 console + chat widget. **UI only.**
- `apps/api-gateway`: FastAPI, the single entry point for all business logic.
- `apps/speech`: STT/TTS provider registry (local by default).
- `database/`: shared `frontdesk_db` package (models + Alembic). **No business logic.**
- `apps/agents/`, `mcp-servers/`: intentionally empty (student work).
- `infrastructure/`: Asterisk (pbx), Centrifugo, Caddy, Postgres/Redis config.

## Commands

- `make help` lists every target.
- `make infra` starts the dev infra in Docker. `make dev-docker` runs
  everything in Docker.
- `make gateway` / `make speech` / `make web` run the apps on the host.
- `make migrate`, `make migration m="..."`
- `make test` (or `test-gateway`, `test-db`, `test-speech`, `test-web`), and
  `make lint` (ruff, ruff format, mypy).
- Python uses **uv** (`uv run …`, `uv add …`), never pip. Node uses npm.

## Hard rules

- Next.js never accesses the database and has no API routes. Everything goes
  through `/api/v1` on the gateway.
- All ORM models and migrations live in `database/`. Gateway code queries
  them through `app/repositories`, and rules live in `app/services`.
- Every new endpoint declares a permission (`require(Permission.X)`), and
  every new realtime channel gets a rule in `app/realtime/channels.py`.
- Never hard-code secrets or environment values. Add new settings to
  `app/core/config.py` **and** to every relevant `.env.example` and compose
  file.
- Don't read or print real `.env` files. Use the `.env.example` files.
- Telephony: devices never dial external numbers directly. Outbound calls
  go through `CallService` (policy checks) and then ARI `outbound-gated`.
- Out of scope unless asked: agents, MCP servers, RAG and embeddings.
- Don't commit unless asked.

## Before saying "done"

Run the checks for what you touched: `make test-gateway`, `make lint`,
`make test-db` (models or migrations), and in `apps/web`
`npx tsc --noEmit && npm run lint` (and `npm run build` for routing or
rendering changes). Next.js 16 differs from older versions: read
`apps/web/node_modules/next/dist/docs/` before changing routing, caching or
rendering.
