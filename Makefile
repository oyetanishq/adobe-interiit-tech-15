.PHONY: dev web api up down reset seed grader migrate migration install listsize

# Start Postgres + Redis, Adminer (:8088) and the grader in Docker, then web (:5173) and api (:8080) together.
# Ctrl+C stops web and api, then the containers (`docker compose down`: data is kept).
# The trap is a no-op handler, not an ignore, so web and api still get Ctrl+C and this shell lives on to clean up.
dev: up grader
	@trap ':' INT TERM; $(MAKE) -j2 --no-print-directory web api; echo "Stopping containers..."; docker compose down

web:
	cd apps/web && pnpm dev

# Hot reload; on Ctrl+C give open requests (a chat reply waiting on the LLM, browser keep-alives) 2s, not forever
api: up
	cd apps/api && uv run uvicorn api.main:app --app-dir src --reload --reload-dir src --port 8080 --timeout-graceful-shutdown 2

# Postgres (127.0.0.1:5432) + Redis (127.0.0.1:6379) + Adminer (127.0.0.1:8088) + LiveKit (127.0.0.1:7880), for
# `make dev`; returns once they're up. LiveKit's webhooks go to the api on the host.
# (`docker compose up --build` runs the whole app in containers instead.)
up:
	docker compose up -d --wait db redis adminer
	LIVEKIT_WEBHOOK_URL=http://host.docker.internal:8080/api/livekit/webhook docker compose up -d livekit

# Stop all containers. Postgres data is kept; sessions are lost. `docker compose down -v` wipes everything.
down:
	docker compose down

# Back to the seed: wipe every volume (accounts, roadmaps, chat memory), rebuild and start again. The api loads
# data/seed into the new, empty database on startup (api/seed.py).
reset:
	docker compose down -v
	docker compose up -d --build --wait

# Back to the seed without wiping volumes: empty every seeded table of the dev database (all accounts and what they
# did, everyone logged out) and load data/seed again
seed: up
	cd apps/api && uv run python -m api.seed --reset

# The grader in Docker for `make dev` (api on 127.0.0.1:8090). GRADER_URL defaults to http://127.0.0.1:8090
# It reads the question bank (data/knowledge_base/questions) at startup, so it is restarted to pick up a changed seed.
grader:
	docker compose up -d --build --wait grader-api grader-coordinator executor-cpp executor-python executor-dwsim executor-freecad executor-openfoam
	docker compose restart grader-api grader-coordinator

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

