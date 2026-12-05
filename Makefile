.DEFAULT_GOAL := help

COMPOSE ?= docker compose

.PHONY: help up down logs ps config migrate diagnostic diagnostic-fail pgvector test-backend lint-backend test-frontend

help:
	@echo "CareDocs commands:"
	@echo "  make up                 Build and start the stack"
	@echo "  make down               Stop the stack"
	@echo "  make logs               Follow container logs"
	@echo "  make ps                 Show service status"
	@echo "  make config             Validate Compose configuration"
	@echo "  make migrate            Run database migrations"
	@echo "  make diagnostic         Run the infrastructure diagnostic"
	@echo "  make diagnostic-fail    Record an intentional diagnostic failure"
	@echo "  make pgvector           Show the installed pgvector version"
	@echo "  make lint-backend       Run Ruff and mypy"
	@echo "  make test-backend       Run backend tests"
	@echo "  make test-frontend      Run frontend checks and the production build"

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

ps:
	$(COMPOSE) ps

config:
	$(COMPOSE) config

migrate:
	$(COMPOSE) run --rm migrate

diagnostic:
	$(COMPOSE) exec -T backend python -m app.workers.cli

diagnostic-fail:
	$(COMPOSE) exec -T backend python -m app.workers.cli --fail

pgvector:
	$(COMPOSE) exec -T postgres psql -U caredocs -d caredocs -c "SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';"

lint-backend:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app

test-backend:
	cd backend && TEST_POSTGRES_PORT=$${TEST_POSTGRES_PORT:-5434} TEST_REDIS_URL=$${TEST_REDIS_URL:-redis://127.0.0.1:6380/1} uv run pytest

test-frontend:
	cd frontend && npm run lint && npm run format:check && npm run typecheck && npm run test && npm run build
