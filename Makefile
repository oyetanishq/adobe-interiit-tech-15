.PHONY: dev web api up down migrate migration crawl install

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

# Apply migrations (the api also does this on startup)
migrate: up
	cd apps/api && uv run alembic upgrade head

# New empty migration: make migration m="add courses"
migration:
	cd apps/api && uv run alembic revision -m "$(m)" --rev-id $$(printf '%04d' $$(( $$(ls src/api/migrations/versions | grep -c '^[0-9]') + 1 )))

# Collect links per skill into apps/data-crawl/out/links/ (no model calls)
#   make crawl                                  # every skill in taxonomy/new-goals.json, 50 links each
#   make crawl GOAL=mechanical_core             # only the skills one goal uses
#   make crawl ARGS="--skill dsa --per-skill 10"
GOAL ?=
ARGS ?=
crawl:
	cd apps/data-crawl && uv run datacrawl $(if $(GOAL),--goal $(GOAL)) $(ARGS)

install:
	cd apps/web && pnpm install
	cd apps/api && uv sync
	cd apps/data-crawl && uv sync
