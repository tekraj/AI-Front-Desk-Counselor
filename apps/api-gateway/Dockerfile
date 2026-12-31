# syntax=docker/dockerfile:1
# Build context: repository root (needs database/ for the shared frontdesk_db package).
#   docker build -f apps/api-gateway/Dockerfile --target prod .
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /uvx /bin/
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app/apps/api-gateway

# --- dependency layer (cached until pyproject/uv.lock change)
FROM base AS deps
COPY apps/api-gateway/pyproject.toml apps/api-gateway/uv.lock ./
COPY database/pyproject.toml /app/database/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-package frontdesk-db

# --- development image (dev deps, code bind-mounted, auto-reload)
FROM deps AS dev
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-package frontdesk-db
COPY database /app/database
COPY apps/api-gateway ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", \
     "--reload-dir", "/app/apps/api-gateway/app", "--reload-dir", "/app/database/src"]

# --- production image
FROM deps AS prod
COPY database /app/database
COPY apps/api-gateway ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev \
    && useradd --system --uid 10001 --home /app app \
    && mkdir -p /data/storage /data/recordings \
    && chown -R app:app /data
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD curl -fsS http://127.0.0.1:8000/health/live || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*", "--workers", "2"]
