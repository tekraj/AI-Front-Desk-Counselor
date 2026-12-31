# FrontDesk platform: common tasks.  Run `make help` for the list.
SHELL := /bin/bash
DEV := docker compose -f docker-compose-dev.yml
PROD := docker compose -f docker-compose.yml

# Load .env (ports, passwords) so host-run commands use the same values.
ifneq (,$(wildcard .env))
include .env
export
endif
POSTGRES_PORT ?= 5432
DB_URL = postgresql+asyncpg://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@localhost:$(POSTGRES_PORT)
TEST_DATABASE_URL ?= $(DB_URL)/frontdesk_test

.DEFAULT_GOAL := help
.PHONY: help setup secrets install infra infra-down dev-docker down logs ps migrate migration \
        gateway speech web test test-gateway test-speech test-db test-web lint \
        prod-build prod-up prod-down prod-logs

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

# ------------------------------------------------------------------ setup
setup: ## First-time setup: .env with generated secrets + dependencies
	@test -f .env || cp .env.example .env
	@./scripts/generate-secrets.sh
	@$(MAKE) --no-print-directory install

secrets: ## Replace remaining change-me values in .env with random secrets
	@./scripts/generate-secrets.sh

install: ## Install Python (uv) and Node dependencies for host development
	cd database && uv sync
	cd apps/api-gateway && uv sync
	cd apps/speech && uv sync
	cd apps/web && npm install

# ------------------------------------------------------------ development
infra: ## Mode A: start infrastructure only (postgres, redis, centrifugo, asterisk, mailpit)
	$(DEV) up -d
	@$(DEV) ps

infra-down: ## Stop the development stack (keeps volumes)
	$(DEV) --profile apps down

dev-docker: ## Mode B: run everything in Docker with hot reload
	$(DEV) --profile apps up -d --build
	@$(DEV) --profile apps ps

down: infra-down ## Alias for infra-down

logs: ## Follow development logs (all services)
	$(DEV) --profile apps logs -f --tail=100

ps: ## Show development containers
	$(DEV) --profile apps ps

migrate: ## Apply database migrations (host)
	cd database && DATABASE_URL=$(DB_URL)/$(POSTGRES_DB) uv run alembic upgrade head

migration: ## Autogenerate a migration: make migration m="add foo"
	@test -n "$(m)" || (echo 'usage: make migration m="message"' && exit 1)
	cd database && DATABASE_URL=$(DB_URL)/$(POSTGRES_DB) uv run alembic revision --autogenerate -m "$(m)"

gateway: ## Run the API gateway on the host (auto-reload)
	cd apps/api-gateway && uv run uvicorn app.main:app --reload --port $(or $(API_PORT),8000)

speech: ## Run the speech service on the host (auto-reload)
	cd apps/speech && uv run uvicorn app.main:app --reload --port $(or $(SPEECH_PORT),8200)

web: ## Run the Next.js console on the host
	cd apps/web && npm run dev

# ------------------------------------------------------------------ quality
test: test-db test-gateway test-speech test-web ## Run every test suite

test-gateway: ## Gateway tests (unit + integration against the dev Postgres)
	cd apps/api-gateway && TEST_DATABASE_URL=$(TEST_DATABASE_URL) uv run pytest

test-speech: ## Speech service tests (fake providers, no models)
	cd apps/speech && uv run pytest

test-db: ## Migration tests (upgrade / downgrade / drift)
	cd database && TEST_DATABASE_URL=$(TEST_DATABASE_URL) uv run pytest

test-web: ## Type-check and lint the web app
	cd apps/web && npx tsc --noEmit && npm run lint

lint: ## Lint and type-check Python code
	cd apps/api-gateway && uv run ruff check app tests && uv run ruff format --check app tests && uv run mypy app
	cd apps/speech && uv run ruff check app tests
	cd database && uv run ruff check src tests

# --------------------------------------------------------------- production
prod-build: ## Build production images
	$(PROD) build

prod-up: ## Start the production stack (see README "Production")
	$(PROD) up -d
	@$(PROD) ps

prod-down: ## Stop the production stack (keeps volumes)
	$(PROD) down

prod-logs: ## Follow production logs
	$(PROD) logs -f --tail=100
