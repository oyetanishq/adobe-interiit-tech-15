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

The database starts with these seeded accounts (synthetic people; change them in `apps/api/.env` and
`apps/api/seed/students.csv`):

| Role | Email | Password |
|---|---|---|
| Admin | `admin@example.com` | `admin12345` |
| Students | the 6 in `apps/api/seed/students.csv`, e.g. `aarav.mehta@example.com` | `student123` |

Admins can also create more admins at `/register` (open to anyone for now) and add or delete students on the
Students page (`/admin`). A student's name there opens their profile and academic record, where the admin edits
the profile and records courses, grades, elective choices and retakes. Students log in at `/login` and see
their own record, read-only, at `/profile`.

The six seeded students are all B.Tech Chemical (the only programme in the catalogue so far) and cover the
cases a record has to handle:

| Roll no. | Student | Case |
|---|---|---|
| S1001 | Aarav Mehta | On track, semester 5. The same record as the roadmap engine's sample student `S001`. |
| S1002 | Diya Raghavan | Honours, high CPI |
| S1003 | Kabir Singh | Semester 3 with one active backlog |
| S1004 | Meera Iyer | A backlog failed in semester 1 and cleared in semester 3 |
| S1005 | Rohan Das | 2023 batch, repeated a year: four backlogs in all, one still active, two semesters behind the batch |
| S1006 | Sana Qureshi | First year, nothing graded yet |

### Where the data lives

| Data | Where |
|---|---|
| Accounts (admins and students) | Postgres, table `users`. Schema and seed accounts are Alembic migrations in `apps/api/src/api/migrations/versions/`; seed files live in `apps/api/seed/`. |
| Course catalogue | Postgres: `departments`, `programmes`, `courses`, `grade_scale`. Seeded from `apps/api/seed/departments.csv` and `programmes.csv`, and from the roadmap engine's `courses.csv` and `rules.json` in `apps/recommendation-model-v1/seed/`, so there is one copy of the catalogue. |
| Student profiles | Postgres: `students` (roll number, programme, admission year, current semester, honours) and `student_courses` (one row per attempt at a course: semester taken, elective slot filled, grade). Seeded from `apps/api/seed/students.csv` and `student_courses.csv`. |
| CPI, SPI, credits, backlogs | Not stored. The API works them out from `student_courses` on every read, so an edit shows straight away. |
| Login sessions | Redis: `session:<sid>` (user id, login time, browser, IP) and `user_sessions:<user id>` (that user's sids), expiring after 7 days. `sid` is the SHA-256 of the cookie token. Kept in memory only, so restarting Redis logs everyone out. |
| In the browser | Only the HttpOnly `lb_session` cookie holding the token |

The API applies any pending migrations when it starts. `docker compose down` keeps the accounts;
`docker compose down -v` wipes everything, and the next API start recreates the tables and seed accounts.

### Database migrations

```bash
make migration m="add courses"   # new numbered file in apps/api/src/api/migrations/versions/ (write raw SQL in it)
make migrate                     # apply pending migrations (the API also does this on startup)
cd apps/api && uv run alembic downgrade -1   # undo the last one; `uv run alembic history` lists them
```

Collect links to learning resources per skill (no model calls; see `apps/data-crawl/README.md`):

```bash
make crawl ARGS="--skill dsa --per-skill 10"       # one skill, 10 links
make crawl GOAL=mechanical_core                    # only the skills one goal uses; omit GOAL for every skill
```
