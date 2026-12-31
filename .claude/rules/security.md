---
paths:
  - "apps/**"
  - "database/**"
  - "infrastructure/**"
  - "docker-compose*.yml"
  - "**/.env.example"
---
# Security rules

- No secrets, keys, passwords or environment-specific hosts in code, compose
  files or examples. Use `${VAR:?…}` in compose and `change-me…` placeholders
  in `.env.example` (`scripts/generate-secrets.sh` replaces them, and the
  gateway refuses placeholders in production).
- Auth: access JWT in memory only, rotating refresh JWT in an httpOnly
  cookie. Don't move tokens into localStorage, URLs or logs.
- Every gateway endpoint is permission-checked. Every realtime channel is
  authorized in `app/realtime/channels.py`. Visitor (public chat) data must
  never include staff details. Check routing when you add event fields.
- Uploads: validate by sniffed content and size (`services/file_validation.py`),
  never trust the client filename or MIME type, and keep files outside the
  web root.
- Call monitoring and recordings need explicit permissions
  (`calls:monitor`, `calls:recordings`) and must leave an audit trail (logs +
  call metadata).
- Internal endpoints (`/api/v1/internal`) use `X-Service-Key` and must stay
  blocked at the proxy (`infrastructure/caddy/Caddyfile`).
- Don't expose ARI, Postgres, Redis or Mailpit publicly in the production
  compose.
