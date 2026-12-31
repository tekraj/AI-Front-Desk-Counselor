---
paths:
  - "database/**"
---
# Database package rules

- This package holds **schema only**: models, enums, session factories,
  migrations. No permissions, workflows or "meaningful" queries. Those
  belong to the consuming app's services or repositories.
- New enum columns use `str_enum()` (VARCHAR + CHECK), never native PG enums.
- UUID primary keys (`UUIDPrimaryKeyMixin`), `timestamptz` timestamps
  (`TimestampMixin`, `utcnow`).
- Export new models from `models/__init__.py` so Alembic sees them.
- Every model change ships with a migration: `make migration m="…"`, then
  review the file by hand (renames, server defaults, data backfills), then
  `make test-db` (which includes `alembic check` for drift). Migrations
  must downgrade cleanly.
- Never edit a migration that may already have run anywhere. Add a new one.
- No embedding/vector tables unless the task is explicitly the RAG phase.
