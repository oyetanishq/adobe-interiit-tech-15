.PHONY: dev web api up down reset grader migrate migration install listsize

# Start Postgres + Redis and the grader in Docker, then web (:5173) and api (:8080) together.
# Ctrl+C stops web and api; the containers keep running until `make down`.
dev: up grader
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

# Back to the seed: wipe every volume (accounts, roadmaps, chat memory), rebuild and start again
reset:
	docker compose down -v
	docker compose up -d --build --wait

# The grader in Docker for `make dev` (api on 127.0.0.1:8090). GRADER_URL defaults to http://127.0.0.1:8090
grader:
	docker compose up -d --build --wait grader-api grader-coordinator executor-cpp executor-python executor-dwsim executor-freecad executor-openfoam

# Apply migrations (the api also does this on startup)
migrate: up
	cd apps/api && uv run alembic upgrade head

# New empty migration: make migration m="add courses"
migration:
	cd apps/api && uv run alembic revision -m "$(m)" --rev-id $$(printf '%04d' $$(( $$(ls src/api/migrations/versions | grep -c '^[0-9]') + 1 )))

install:
	cd apps/web && pnpm install
	cd apps/api && uv sync

listsize:
	@docker compose config --images | xargs -r docker image inspect --format '{{.Size}}' 2>/dev/null | awk '{sum += $$1} END {printf "Docker Images :  %.2f GB\n", sum / 1e9}'
	@du -sk data/ | awk '{gb = $$1 / 1e6; if (gb < 1) printf "Data Directory: %.2f MB\n", $$1 / 1000; else printf "Data Directory: %.2f GB\n", gb}'

