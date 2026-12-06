# Stress tests (docs/stress-testing/README.md). Everything runs against the kibo-stress compose project in this
# folder, never the dev stack. Results go to results/<date>-<commit>/ (RUN=... to name the folder yourself).
.PHONY: up down reset users info warm smoke l1 l2 l3 l4 m1 f2 f3 races load workers1 workers4

COMPOSE := docker compose -f compose.yml
RUN ?= $(shell date +%Y%m%d-%H%M)-$(shell git rev-parse --short HEAD)
OUT := results/$(RUN)
K6 := K6_WEB_DASHBOARD=false k6 run --quiet
PSQL := $(COMPOSE) exec -T db psql -U buddy -d buddy -At

# Build and start the stack (api :18080, fake model :19000), then write the student list
up:
	$(COMPOSE) up -d --build --wait
	$(MAKE) --no-print-directory users

down:
	$(COMPOSE) down

# Back to the seed: wipe the stack's volumes and start again
reset:
	$(COMPOSE) down -v
	$(MAKE) --no-print-directory up

# Onboarded students with a roadmap, for k6 to log in as
users:
	$(PSQL) -c "SELECT coalesce(json_agg(json_build_object('id', u.id, 'email', u.email) ORDER BY u.id), '[]') FROM users u \
	  WHERE u.role = 'student' AND u.onboarded_at IS NOT NULL AND EXISTS (SELECT 1 FROM plans p WHERE p.user_id = u.id)" > k6/users.json
	@python3 -c "import json; print(len(json.load(open('k6/users.json'))), 'students in k6/users.json')"

# The machine, the commit and the stack's settings, saved beside every run
info:
	@mkdir -p $(OUT)
	@{ echo "commit: $$(git rev-parse HEAD)"; echo "date: $$(date -u +%FT%TZ)"; \
	  echo "machine: $$(sysctl -n machdep.cpu.brand_string 2>/dev/null || uname -m), $$(sysctl -n hw.ncpu 2>/dev/null) cpus, $$(( $$(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1073741824 )) GB"; \
	  echo "docker: $$(docker info --format '{{.NCPU}} cpus, {{.MemTotal}} bytes')"; \
	  echo "api command: $$(docker inspect --format '{{json .Config.Cmd}}' kibo-stress-api-1)"; \
	  echo "postgres max_connections: $$($(PSQL) -c 'SHOW max_connections')"; \
	  echo "api env: $$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' kibo-stress-api-1 | grep -E '^(DB_POOL|LLM_TIMEOUT)' | tr '\n' ' ')"; \
	  echo "k6: $$(k6 version | head -1)"; } > $(OUT)/info.txt
	@cat $(OUT)/info.txt

# After a restart the first requests load the knowledge base and the question bank: warm up before measuring,
# and clear old sessions so every level starts with the same logins
warm:
	@$(COMPOSE) exec -T redis redis-cli FLUSHDB >/dev/null
	@curl -s -X POST localhost:19000/_reset >/dev/null
	@$(K6) k6/scenarios/s0_smoke.js >/dev/null 2>&1 || (echo "warm-up smoke test failed"; exit 1)

smoke: info
	$(K6) --summary-export $(OUT)/s0.json k6/scenarios/s0_smoke.js

L1_LEVELS ?= 10 50 100 200
L2_LEVELS ?= 5 20 50 100

l1: info warm
	-for n in $(L1_LEVELS); do VUS=$$n $(K6) --summary-export $(OUT)/l1-$$n.json k6/scenarios/l1_pages.js; done

l2: info warm
	-for n in $(L2_LEVELS); do VUS=$$n MODEL_DELAY_MS=0 $(K6) --summary-export $(OUT)/l2-$$n.json k6/scenarios/l2_chat.js; done

l3: info warm
	-for n in $(L2_LEVELS); do VUS=$$n MODEL_DELAY_MS=1500 TOKENS_PER_S=60 $(K6) --summary-export $(OUT)/l3-$$n.json k6/scenarios/l2_chat.js; done

l4: info warm
	-$(K6) --summary-export $(OUT)/l4.json k6/scenarios/l4_accept.js

m1: info
	-$(K6) --summary-export $(OUT)/m1.json k6/scenarios/m1_mcp.js

f2: info warm
	-MODE=refuse DURATION=1m $(K6) --summary-export $(OUT)/f2.json k6/scenarios/f_outage.js

f3: info warm
	-MODE=timeout DURATION=3m $(K6) --summary-export $(OUT)/f3.json k6/scenarios/f_outage.js

races: info
	-uv run --quiet --with httpx --with "psycopg[binary]" races/r1_double_accept.py --out $(OUT)/r1.json
	-uv run --quiet --with httpx --with "psycopg[binary]" races/r2_two_proposals.py --out $(OUT)/r2.json

# a failed threshold is a result, not a reason to stop: every test after the smoke test runs regardless
load: smoke l1 l2 l3 l4 m1 races f2 f3

# Restart the api with 1 or 4 uvicorn processes (the data stays)
workers1:
	API_WORKERS=1 DB_POOL_SIZE=30 $(COMPOSE) up -d --wait api
workers4:
	API_WORKERS=4 DB_POOL_SIZE=20 $(COMPOSE) up -d --wait api
