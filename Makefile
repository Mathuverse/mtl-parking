# mtl-parking. Run `make` for the list.
SHELL := /bin/bash
.DEFAULT_GOAL := help
HOMELAB ?= $(HOME)/homelab
LOADER_IMAGE ?= mtl-parking-loader:local

.PHONY: help db load stage measure check lint typecheck test test-unit loader-image homelab-load measure-parser build crosscheck web serve e2e measure-latency

help: ## Show this help
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

db: ## Start the local PostGIS (127.0.0.1:5434)
	docker compose up -d --wait db

load: db ## One command: download every dataset, validate, migrate, stage (local DB)
	uv run mtl-parking-loader all

stage: db ## Validate and stage the files already in data/raw (no download)
	uv run mtl-parking-loader stage

measure-parser: ## Coverage and precision of the sign parser -> docs/parser-measurement.md
	uv run python scripts/measure_parser.py > docs/parser-measurement.md

build: ## Rebuild the curb stretches from the staged data (local DB)
	uv run mtl-parking-loader build

crosscheck: ## Curb rules vs the paid-parking agency's records -> docs/paid-crosscheck.md
	uv run python scripts/crosscheck_paid.py > docs/paid-crosscheck.md

measure: ## Print the spatial measurements used in docs/data-notes.md (local DB)
	docker compose exec -T db psql -U parking -d parking -X -f - < scripts/measure_staging.sql
	uv run python scripts/explore_raw.py

check: lint typecheck test ## Everything CI runs

lint: ## ruff lint + format check
	uv run ruff check .
	uv run ruff format --check .

typecheck: ## pyright (strict)
	uv run pyright

test: ## All tests (integration tests need Docker)
	uv run pytest

test-unit: ## Tests that need no Docker
	uv run pytest -m "not integration"

web: ## Build the front end into web/dist (served by the API)
	cd web && npm ci && npm run build

serve: ## API + built front end on http://localhost:8000 (local DB)
	uv run uvicorn mtl_parking.web.app:app --port 8000

e2e: ## Playwright against a running server with the full data (BASE_URL, default :8000)
	cd web && npx playwright test

measure-latency: ## /api/spot latency against BASE (default http://localhost:8000)
	uv run python scripts/measure_latency.py $(or $(BASE),http://localhost:8000) 500
	uv run python scripts/measure_layers.py $(or $(BASE),http://localhost:8000) 100

loader-image: ## Build the loader image for this machine
	docker build -f docker/loader.Dockerfile -t $(LOADER_IMAGE) .

# The homelab Postgres sits on an internal network with no route to the internet, so the files
# are downloaded here first and the container only validates and stages them.
homelab-load: loader-image ## Download here, then stage into the homelab's shared Postgres
	uv run mtl-parking-loader download
	docker run --rm --network homelab_demos --read-only --cap-drop ALL \
	  --security-opt no-new-privileges:true --memory 1g --cpus 1 \
	  -v "$(CURDIR)/data/raw:/data/raw:ro" \
	  -v "$(HOMELAB)/secrets/pg_parking_password:/run/secrets/pg_parking_password:ro" \
	  -e DATABASE_URL=postgresql://parking@postgres:5432/parking \
	  -e DATABASE_PASSWORD_FILE=/run/secrets/pg_parking_password \
	  $(LOADER_IMAGE) stage
