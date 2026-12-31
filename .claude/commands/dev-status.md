---
description: Show the health of the local development stack
allowed-tools: Bash(make ps:*), Bash(curl -s http://localhost:*), Bash(docker compose -f docker-compose-dev.yml logs:*)
---
Report on the local dev stack:

1. `make ps`: list containers and their health.
2. `curl -s http://localhost:8000/health/ready` (gateway) and
   `curl -s http://localhost:8200/health/ready` (speech). Ports may differ
   (see `API_PORT`/`SPEECH_PORT`); if a request fails, say which service is
   not running on the host.
3. For any unhealthy container, show the last ~30 log lines
   (`docker compose -f docker-compose-dev.yml logs --tail 30 <svc>`) and
   suggest a fix.

Do not start, stop or recreate anything without asking.
