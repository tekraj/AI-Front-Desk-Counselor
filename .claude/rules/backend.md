---
paths:
  - "apps/api-gateway/**/*.py"
---
# API gateway rules

- Layering: `api/v1/endpoints` (HTTP, DI, schemas) → `services/` (rules,
  transactions, events) → `repositories/` (queries) and `integrations/`
  (external systems). Endpoints contain no business logic and no SQL.
- Every endpoint depends on `require(Permission.X)` (`app/api/deps.py`),
  `require_service_key` (internal), or is deliberately public (`public_chat`,
  rate-limited). Add new permissions to `core/permissions.py` and to the role
  map, and update `apps/web/lib/types.ts`.
- Raise `AppError` subclasses (`NotFoundError`, `ForbiddenError`,
  `ConflictError`, `UnprocessableError` …) with a stable snake_case `code`.
  Never return ad-hoc error dicts.
- After a state change, publish a domain event with `EventBus.publish(type,
  data)` once the commit succeeds. Route it in `app/realtime/routing.py`. Never
  call Centrifugo directly from a service.
- Async everywhere (SQLAlchemy async session, httpx, redis.asyncio). No
  blocking I/O in request handlers.
- Settings: add fields to `core/config.py`, then mirror them in
  `apps/api-gateway/.env.example`, the root `.env.example` and both compose
  files.
- Logging: `get_logger(__name__)` with structured key/values. Never log
  tokens, passwords, SIP secrets or document contents.
- Style: Python 3.12, full type hints (mypy strict-ish), ruff, 100 columns.
  Use `builtins.list` in classes that define a `list` method.
- Tests: add or extend tests in `tests/` for every endpoint or service
  change, using the conftest fixtures (`client`, `ari`) and helpers (`make_user`, `login`,
  `stream_events`, `FakeAri`).
