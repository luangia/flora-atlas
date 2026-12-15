# Flora Atlas — one entry point for every task.  Run `make help`.
#
# Local settings come from .env (git-ignored; copy .env.example). `-include` means
# "don't fail if it's missing"; `export` passes the values to every recipe below.
-include .env
export

# Run Node commands with the version pinned in web/.nvmrc, whatever the shell's default is.
NODE := fnm exec --using=$(shell cat web/.nvmrc)
PSQL := docker compose exec db psql -U $(POSTGRES_USER) -d $(POSTGRES_DB)

.DEFAULT_GOAL := help
.PHONY: help setup env db-up db-down db-reset db-psql migrate reference reference-report \
        species add-plant crosscheck ranges export export-schema validate curate curated-schema \
        check test lint web-dev web-test web-build

help: ## List available commands
	@grep -hE '^[a-z-]+:.*## ' Makefile | awk -F':.*## ' '{printf "  make %-17s %s\n", $$1, $$2}'

env: ## Create .env from .env.example if it doesn't exist
	@test -f .env || (cp .env.example .env && echo "Created .env from .env.example")

setup: env ## Install Python and Node dependencies
	cd pipeline && uv sync
	cd web && $(NODE) pnpm install

db-up: ## Start PostGIS and wait until it accepts connections
	docker compose up -d --wait db

db-down: ## Stop PostGIS (data is kept in the pgdata volume)
	docker compose down

db-reset: ## Delete the database volume and start fresh (rebuildable by design)
	docker compose down -v
	docker compose up -d --wait db

db-psql: ## Open a SQL shell inside the database container
	$(PSQL)

migrate: ## Apply pending database migrations
	cd pipeline && uv run python -m flora_pipeline.db

reference: migrate ## Download, verify, load and repair the reference geography
	cd pipeline && uv run python -m flora_pipeline.ingest.reference
	cd pipeline && uv run python -m flora_pipeline.analyse.overlay

reference-report: ## Summarise loaded layers, repairs and 180-degree features
	cd pipeline && uv run python -m flora_pipeline.ingest.report

species: migrate ## Import every listed plant from WCVP, then load our research
	cd pipeline && uv run python -m flora_pipeline.ingest.wcvp
	cd pipeline && uv run python -m flora_pipeline.curate.load

add-plant: ## Look up a plant and add it to the list: make add-plant NAME="Coffea canephora"
	cd pipeline && uv run python -m flora_pipeline.ingest.crosscheck add "$(NAME)"

crosscheck: ## Ask GBIF and Wikidata whether our plant IDs agree
	cd pipeline && uv run python -m flora_pipeline.ingest.crosscheck check

ranges: ## Show which ecoregions each plant's recorded range covers
	cd pipeline && uv run python -m flora_pipeline.analyse.ranges

export: ## Write the files the website reads: plants and map tiles
	cd pipeline && uv run python -m flora_pipeline.export.plants
	cd pipeline && uv run python -m flora_pipeline.export.tiles

export-schema: ## Regenerate the contract between pipeline and website
	cd pipeline && uv run python -m flora_pipeline.export.plants --write-schema
	cd web && $(NODE) pnpm types

validate: ## Check the plant list and research files (no database needed)
	cd pipeline && uv run python -m flora_pipeline.curate.load --check

curate: migrate ## Load our research files into PostGIS
	cd pipeline && uv run python -m flora_pipeline.curate.load

curated-schema: ## Regenerate the JSON Schema editors use for species files
	cd pipeline && uv run python -m flora_pipeline.curate.load --write-schema

test: ## Run pipeline tests
	cd pipeline && uv run pytest

lint: ## Lint and format-check pipeline code
	cd pipeline && uv run ruff check . && uv run ruff format --check .

web-dev: ## Start the website dev server
	cd web && $(NODE) pnpm dev

web-test: ## Test the website code
	cd web && $(NODE) node --test tests/*.test.ts

web-build: ## Build the static website into web/dist
	cd web && $(NODE) pnpm build

check: ## Prove the whole environment works (DB, Python, tests, web build)
	@echo "== PostGIS =="
	@$(PSQL) -Atc "SELECT postgis_full_version();" | cut -c1-60
	@echo "== Python geo stack + DB connection =="
	@cd pipeline && uv run python -m flora_pipeline.check
	@echo "== Curated files =="
	@$(MAKE) --no-print-directory validate
	@echo "== Export =="
	@$(MAKE) --no-print-directory export
	@echo "== Tests & lint =="
	@$(MAKE) --no-print-directory test lint
	@echo "== Website =="
	@$(MAKE) --no-print-directory web-test
	@$(MAKE) --no-print-directory web-build
	@echo "\nAll checks passed."
