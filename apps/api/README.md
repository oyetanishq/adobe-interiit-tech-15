# api

Learning Buddy backend (FastAPI, managed with uv) — :8080

Needs Postgres and Redis: run `make up` at the repo root first (or just `make dev`, which does it for you).
On startup the API runs `alembic upgrade head` (`src/api/migrate.py`), which creates the tables and the seed
accounts. Migrations are hand-written raw SQL in `src/api/migrations/versions/` (there are no ORM models, so no
autogenerate). The seeded students are in `seed/students.csv`; the CLI uses `alembic.ini`, e.g.
`uv run alembic history`.

```bash
cp .env.example .env
uv sync
uv run fastapi dev src/api/main.py --port 8080   # dev server with reload
uv run api                                       # or: run via the project script (reads .env)
```

Interactive docs at <http://localhost:8080/docs>.

## Settings

Read from `.env` (see `.env.example`). The defaults match `docker-compose.yml`.

| Variable | Default | Meaning |
|---|---|---|
| `CORS_ORIGINS` | `["http://localhost:5173"]` | Exact web-app origins allowed to call the API with the session cookie. `*` is refused. |
| `DATABASE_URL` | `postgresql://buddy:buddy@127.0.0.1:5432/buddy` | Postgres |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` | Redis (sessions) |
| `SESSION_TTL_SECONDS` | `604800` | How long a login lasts (7 days, not extended by activity) |
| `COOKIE_SECURE` | `false` | Set `true` once served over https |
| `SEED_ADMIN_NAME` / `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` | `Admin` / `admin@example.com` / `admin12345` | The admin created by migration 0002 |
| `SEED_STUDENT_PASSWORD` | `student123` | Password of every student in `seed/students.csv` |
| `SEED_DIR` | `seed` | Folder with the seed files, relative to the working directory |

## Endpoints

Logging in sets an HttpOnly `lb_session` cookie; send it back on later requests. Errors are `{"detail": "..."}`.

| Method and path | Who | Body | Success | Errors |
|---|---|---|---|---|
| `POST /api/auth/register` | anyone | `{name, email, password}` (8+ chars) | 201 user; logs in as a new admin | 409 email taken, 422 |
| `POST /api/auth/login` | anyone | `{email, password}` | 200 user | 401 |
| `POST /api/auth/logout` | anyone | — | 204 | — |
| `GET /api/auth/me` | logged in | — | 200 user | 401 |
| `GET /api/auth/sessions` | logged in | — | 200 your sessions, newest first | 401 |
| `DELETE /api/auth/sessions/{id}` | logged in | — | 204; logs out that session (yours only) | 404 |
| `DELETE /api/auth/sessions` | logged in | — | 204; logs out all your other sessions | 401 |
| `GET /api/admin/students` | admin | — | 200 list of students, newest first | 401, 403 |
| `POST /api/admin/students` | admin | `{name, email, password}` | 201 student | 409 email taken, 422 |
| `DELETE /api/admin/students/{id}` | admin | — | 204; that student is logged out | 404 |

A user is `{id, email, name, role}` with `role` either `admin` or `student`; a student is `{id, name, email}`; a
session is `{id, created_at, user_agent, ip, current}`, where `current` marks the session making the request.

Try it with curl (`--json` sets the JSON content type, which is required; use `example.com` addresses, since
reserved domains like `.test` are rejected):

```bash
curl -c jar --json '{"name":"Admin","email":"admin@example.com","password":"adminpass1"}' localhost:8080/api/auth/register
curl -b jar localhost:8080/api/auth/me
```
