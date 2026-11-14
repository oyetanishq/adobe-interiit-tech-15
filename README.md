<h1 align="center">Learning Buddy</h1>

## Repository structure

A monorepo of independently-built apps under `apps/`.

```text
adobe-mid/
├── apps/
│   ├── api/        # Backend (FastAPI + uv)    — :8080
│   └── web/        # Frontend (React + Vite)  — :5173
├── data-crawl/     # Open-resource knowledge-base builder (Python, uv)
├── report/         # Research report + build blueprint (LaTeX)
└── docker-compose.yml   # web, api, Postgres (:5432) and Redis (:6379)
```

## Getting started

Needs Docker Desktop running.

### Run everything in Docker

```bash
docker compose up --build    # web on :5173, api on :8080, plus Postgres and Redis
```

Add `-d` to run it in the background; `docker compose down` stops it. Rebuild (`--build`) after code changes.

### Develop with hot reload

```bash
cp apps/web/.env.example apps/web/.env
cp apps/api/.env.example apps/api/.env
make install   # pnpm install + uv sync (api and data-crawl)
make dev       # starts Postgres + Redis, then web on :5173 and api on :8080 (Ctrl+C stops web and api)
```

`make web` or `make api` starts just one. `make up` starts only the Postgres and Redis containers; `make down` stops
all containers. Don't run `make dev` while the full Docker stack is up: both use ports 5173 and 8080.

### Using the app

Either way, open **http://localhost:5173** (use `localhost`, not `127.0.0.1`: the API only accepts that origin, and the
login cookie is tied to the hostname):

1. Create an admin account at `/register`. Sign-up is open to anyone for now.
2. Add students on the Students page (`/admin`).
3. Students log in at `/login` with the email and password the admin gave them.

### Where the data lives

| Data | Where |
|---|---|
| Accounts (admins and students) | Postgres, table `users` (schema: `apps/api/src/api/schema.sql`) |
| Login sessions | Redis: `session:<sid>` (user id, login time, browser, IP) and `user_sessions:<user id>` (that user's sids), expiring after 7 days. `sid` is the SHA-256 of the cookie token. Kept in memory only, so restarting Redis logs everyone out. |
| In the browser | Only the HttpOnly `lb_session` cookie holding the token |

`docker compose down` keeps the accounts; `docker compose down -v` wipes everything (restart the API afterwards so
it recreates the tables).

Build the knowledge base (needs `data-crawl/.env`, see `data-crawl/README.md`):

```bash
make crawl GOAL=software_placement                 # one goal profile; omit GOAL for every skill
make crawl GOAL=core_chemical_career ARGS="--no-llm"
```
