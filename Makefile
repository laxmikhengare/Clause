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

.PHONY: setup
setup: ## Create the Python venv and install services/api (needs Python 3.12)
	cd $(API_DIR) && python3.12 -m venv .venv && .venv/bin/pip install -U pip && .venv/bin/pip install -e ".[dev]"

.PHONY: migrate
migrate: ## Apply Alembic migrations
	cd $(API_DIR) && .venv/bin/alembic upgrade head

.PHONY: dev
dev: db-up ## Run the FastAPI service locally with reload
	cd $(API_DIR) && .venv/bin/uvicorn clause.main:app --reload --port 8000

.PHONY: ingest
ingest: ## Parse, chunk, and embed every PDF in data/pdfs/
	cd $(API_DIR) && .venv/bin/python -m clause.ingest.run

.PHONY: eval
eval: ## Run the eval set for a config, e.g. `make eval CONFIG=full`
	cd $(API_DIR) && .venv/bin/python ../../eval/run_eval.py --config $(CONFIG)

.PHONY: report
report: ## Render the ablation table as markdown
	cd $(API_DIR) && .venv/bin/python ../../eval/report.py

.PHONY: web
web: ## Run the Next.js dev server
	cd apps/web && pnpm dev
