# Clause — top-level commands. Run `make help` for the list.
# The Python targets assume services/api/.venv exists (see `make setup`).

API_DIR := services/api
VENV    := $(API_DIR)/.venv
PY      := $(VENV)/bin/python

.DEFAULT_GOAL := help

.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

.PHONY: db-up
db-up: ## Start Postgres+pgvector in Docker
	docker compose up -d db

.PHONY: db-down
db-down: ## Stop Postgres
	docker compose down

.PHONY: build
build: ## Build the API Docker image (heavy: torch + docling)
	docker compose build api

.PHONY: migrate
migrate: db-up ## Apply Alembic migrations (in the API container)
	docker compose run --rm api alembic upgrade head

.PHONY: dev
dev: db-up ## Run the full stack (db + API) via Docker Compose
	docker compose up api

.PHONY: ingest
ingest: db-up ## Parse, chunk, and embed every PDF in data/pdfs/
	docker compose run --rm api python -m clause.ingest.run

.PHONY: setup-local
setup-local: ## (Optional) local venv instead of Docker — needs Python 3.12
	cd $(API_DIR) && python3.12 -m venv .venv && .venv/bin/pip install -U pip && .venv/bin/pip install -e ".[dev]"

.PHONY: eval
eval: ## Run the eval set for a config, e.g. `make eval CONFIG=full`
	cd $(API_DIR) && .venv/bin/python ../../eval/run_eval.py --config $(CONFIG)

.PHONY: report
report: ## Render the ablation table as markdown
	cd $(API_DIR) && .venv/bin/python ../../eval/report.py

.PHONY: web
web: ## Run the Next.js dev server
	cd apps/web && pnpm dev
