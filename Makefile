.PHONY: dev web api up down crawl install

# Start Postgres + Redis, then web (:5173) and api (:8080) together; Ctrl+C stops web and api
dev: up
	@$(MAKE) -j2 --no-print-directory web api

web:
	cd apps/web && pnpm dev

api: up
	cd apps/api && uv run fastapi dev src/api/main.py --port 8080

# Postgres (127.0.0.1:5432) + Redis (127.0.0.1:6379) only, for `make dev`; returns once both are healthy.
# (`docker compose up --build` runs the whole app in containers instead.)
up:
	docker compose up -d --wait db redis

# Stop all containers. Postgres data is kept; sessions are lost. `docker compose down -v` wipes everything.
down:
	docker compose down

# Build the open-resource knowledge base into data-crawl/out/
#   make crawl                                  # every skill
#   make crawl GOAL=software_placement          # one goal profile
#   make crawl GOAL=core_chemical_career ARGS="--no-llm --per-skill 5"
GOAL ?=
ARGS ?=
crawl:
	cd data-crawl && uv run datacrawl $(if $(GOAL),--goal $(GOAL)) $(ARGS)

install:
	cd apps/web && pnpm install
	cd apps/api && uv sync
	cd data-crawl && uv sync
