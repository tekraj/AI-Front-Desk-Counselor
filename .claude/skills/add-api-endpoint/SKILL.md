---
name: add-api-endpoint
description: Add or change a REST endpoint in the FastAPI gateway (apps/api-gateway) end to end. Covers schema, repository, service, router, permission, realtime event, frontend types and tests. Use when asked for a new API route, resource or field exposed over /api/v1.
---
# Add an API endpoint

Follow the gateway's layering. Look at a similar existing resource first
(`documents` is the most complete example).

1. **Model?** If new columns or tables are needed, change `database/` first
   and create a migration (`/migration`). The gateway never defines models.
2. **Schemas**: in `app/schemas/<area>.py`, add Pydantic request/response
   models. Response models extend `ORMModel` (`app/schemas/common.py`).
   Validate at the edge (lengths, enums, `EmailStr`).
3. **Repository**: in `app/repositories/<area>.py`, add query helpers on top
   of `BaseRepository`. No permission checks here.
4. **Service**: in `app/services/<area>.py`, put the business rules, the
   commit, then `await self.events.publish("<area>.<verb>", data)`. Raise
   `AppError` subclasses with a stable `code`.
5. **Permission**: reuse a `Permission` or add one in
   `app/core/permissions.py` (and to the right roles in `ROLE_PERMISSIONS`).
6. **Router**: in `app/api/v1/endpoints/<area>.py`, the handler gets
   `session: DbSession` and `user: Annotated[User, Depends(require(Permission.X))]`,
   calls the service, and returns the schema. Register new routers in
   `app/api/v1/router.py`.
7. **Realtime**: if browsers should update live, route the event in
   `app/realtime/routing.py`. A new channel also needs an authorization
   rule in `app/realtime/channels.py`.
8. **Frontend contract**: mirror the types in `apps/web/lib/types.ts`, add a
   method to the service object in `apps/web/lib/api.ts`, and add the
   permission string to the `Permission` union.
9. **Tests**: in `apps/api-gateway/tests/test_<area>_api.py`, cover the happy
   path, the 403 for a role without the permission, validation (422), and
   the emitted event (`stream_events`).
10. Verify with `make test-gateway && make lint`, and in `apps/web` run
    `npx tsc --noEmit`.
