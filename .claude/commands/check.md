---
description: Run every test suite and linter, then summarize failures
allowed-tools: Bash(make test:*), Bash(make lint:*), Bash(make test-web:*), Bash(make ps:*)
---
Run the full verification for this repo and report the results.

1. `make ps` to confirm the dev Postgres is up. If it isn't, tell me to
   run `make infra` and stop.
2. Run `make lint`, then `make test` (db, gateway, speech, web).
3. Report a short table with suite | result | failing tests. For each
   failure, quote the relevant assertion or error and name the likely file.
   Don't fix anything unless I ask.
