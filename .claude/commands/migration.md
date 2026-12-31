---
description: Create and verify an Alembic migration for model changes
argument-hint: <short description, e.g. "add campus to documents">
allowed-tools: Bash(make migration:*), Bash(make test-db:*), Bash(git diff:*), Read, Edit
---
Create a database migration for: $ARGUMENTS

1. Check `git diff database/src` and confirm model changes exist. Make sure
   new models are exported in `database/src/frontdesk_db/models/__init__.py`.
2. `make migration m="$ARGUMENTS"`.
3. Read the generated file in `database/migrations/versions/` and fix what
   autogenerate gets wrong:
   - renames (it emits a drop plus an add);
   - server defaults;
   - CHECK constraints for `str_enum` columns;
   - data backfills;
   - a working `downgrade()`.
4. `make test-db` must pass (upgrade, `alembic check`, downgrade,
   re-upgrade).
5. Summarize the schema change and anything a deployer must know.
