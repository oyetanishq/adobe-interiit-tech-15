# api

Kibo backend (FastAPI, managed with uv) — :8080

Needs Postgres and Redis: run `make up` at the repo root first (or just `make dev`, which does it for you).
On startup the API runs `alembic upgrade head` (`src/api/migrate.py`), which creates the tables, then loads the
seed into a database with no accounts yet (`src/api/seed.py`). Migrations are hand-written raw SQL in
`src/api/migrations/versions/` (there are no ORM models, so no autogenerate). `data/` at the repo root has two
folders: `data/seed/<schema>/<table>.csv`, one CSV per table of what the database starts with (`public` and the
buddy's `memory`), and `data/knowledge_base/`, what the app reads as files and never stores (the domains, the course catalogue,
calendar, timetable and rules, the question bank, opportunities). The courses and grade scale tables are filled from
`data/knowledge_base` (`src/api/seedfiles.py`), so there is one copy. `uv run python -m api.seed --reset` (`make seed`) empties
every seeded table and loads the seed again. The CLI
uses `alembic.ini`, e.g. `uv run alembic history`.

```bash
cp ../../.env.example ../../.env   # the repo-root .env is the only env file
uv sync
uv run fastapi dev src/api/main.py --port 8080   # dev server with reload
uv run api                                       # or: run via the project script
```

Interactive docs at <http://localhost:8080/docs>.

```bash
uv run pytest   # no database needed: the academic-record rules, checked on the seed students
```

## Settings

Read from the environment, then the repo-root `.env` (see the root `.env.example`). The defaults match `docker-compose.yml`, so most need no setting.

| Variable | Default | Meaning |
|---|---|---|
| `CORS_ORIGINS` | `["http://localhost:5173"]` | Exact web-app origins allowed to call the API with the session cookie. `*` is refused. |
| `DATABASE_URL` | `postgresql://buddy:buddy@127.0.0.1:5432/buddy` | Postgres |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` | Redis (sessions) |
| `SESSION_TTL_SECONDS` | `604800` | How long a login lasts (7 days, not extended by activity) |
| `COOKIE_SECURE` | `false` | Set `true` once served over https |
| `SEED_ADMIN_NAME` / `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` | `Admin` / `admin@mycollege.edu` / `admin12345` | The admin the seed creates (`api/seed.py`) |
| `SEED_STUDENT_PASSWORD` | `student123` | Password of every seeded student (`data/seed/public/users.csv`) |
| `SEED_DIR` | `data/seed` | What the database starts with, one CSV per table (defaults are resolved from the repo root, so any working directory works) |
| `KB_DIR` | `data/knowledge_base` | The knowledge base and other files the app reads and never stores (opportunities, studio) |
| `QUESTIONS_DIR` | `data/knowledge_base/questions` | The question bank (docs/assessment/question-bank.md) |
| `INTERVIEW_DIR` | `<QUESTIONS_DIR>/interview` | Interview Studio's seed: HR, format and template items, and the technology names (docs/assessment/ai-interviewer.md) |
| `CATALOGUE_DIR` | `data/knowledge_base` | Folder with `courses.csv` and `rules.json` (the grade scale): the roadmap engine's knowledge base, one copy |
| `ENGINE_SEED_DIR` | `data/knowledge_base` | The roadmap engine's knowledge base (skills, topics, modules, goals, calendar, policy) |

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
| `GET /api/me/profile` | student | — | 200 your own student profile | 401, 404 for an admin |
| `GET /api/admin/catalogue` | admin | — | 200 `{programmes, grades, courses}` for the admin forms | 401, 403 |
| `GET /api/admin/students` | admin | — | 200 list of students, newest first, each with CGPA and backlog counts | 401, 403 |
| `POST /api/admin/students` | admin | `{name, email, password}` plus the profile fields | 201 student profile | 409 email or roll number taken, 422 |
| `GET /api/admin/students/{id}` | admin | — | 200 student profile | 404 |
| `PUT /api/admin/students/{id}` | admin | `{name}` plus the profile fields | 200 student profile; creates the profile of an account that has none | 404, 409, 422 |
| `DELETE /api/admin/students/{id}` | admin | — | 204; the profile and course rows go too, and the student is logged out | 404 |
| `POST /api/admin/students/{id}/courses` | admin | `{course_id, semester, slot_id?, grade?}` | 201 student profile; records the next attempt at that course | 404, 409, 422 |
| `PATCH /api/admin/students/{id}/courses/{row_id}` | admin | `{grade}` (`null` clears it) | 200 student profile | 404, 422 |
| `DELETE /api/admin/students/{id}/courses/{row_id}` | admin | — | 200 student profile; only the latest attempt at a course can go | 404, 409 |

A user is `{id, email, name, role}` with `role` either `admin` or `student`; a session is
`{id, created_at, user_agent, ip, current}`, where `current` marks the session making the request.

### Student profiles

The profile fields are what an admin enters: `{roll_no, programme_id, admission_year, current_semester, honours}`.
`admission_year` is the batch and never changes; `current_semester` is where the student actually is, so a year
back shows as the gap between the two. The department comes from the programme.

A student profile is `{id, name, email, profile, record}`. `record` holds everything worked out from the
student's course rows (`src/api/record.py`), none of it stored: `cgpa`, `credits_earned`, `active_backlogs`,
`total_backlogs`, `year`, `expected_semester`, `semesters_behind`, `ungraded`, and `semesters`, each with its
`sgpa`, registered `credits` and course lines. Both `profile` and `record` are `null` for an account that has no
profile yet. Every call that changes a student returns the whole profile again.

The rules, which match the roadmap engine's (`tests/test_engine_parity.py` checks this on the seed students):

- A course row is one attempt, and a course's outcome is its latest graded attempt. So a retake's grade replaces
  the fail in CGPA, while the semester it was failed in keeps the fail in its SGPA. This is an assumption; check it
  against the institute's rules, along with the grade scale in `rules.json`, which is also marked as assumed.
- A backlog is a course with a failed attempt. It is active until a later attempt passes.
- Activity courses stay out of credits, SGPA and CGPA. Pass/fail grades (S, X) stay out of SGPA and CGPA.
- An elective is recorded as the option taken, with the slot it fills. An open elective, whose options are not in
  the catalogue, is recorded as the slot itself.
- `expected_semester` counts odd semesters from July to December and even ones from January to June.

Try it with curl (`--json` sets the JSON content type, which is required; use `mycollege.edu` addresses like every account, since
reserved domains like `.test` are rejected):

```bash
curl -c jar --json '{"name":"Admin","email":"admin@mycollege.edu","password":"adminpass1"}' localhost:8080/api/auth/register
curl -b jar localhost:8080/api/auth/me
```
