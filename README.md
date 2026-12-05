<p align="center"><img src="apps/web/public/brand/horizontal-light.svg" alt="Kibo" width="280" /></p>

<h1 align="center">Kibo</h1>

## Repository structure

Apps under `apps/`, and the data they share (seed files and the question bank) under `data/`.

```text
adobe-mid/
├── apps/
│   ├── api/                       # Backend (FastAPI + uv) — :8080
│   ├── web/                       # Frontend (React + Vite) — :5173
│   ├── grader/                    # Practical grader: api + coordinator (own services, internal only)
│   └── executor/                  # Sandboxed C++/Python (+ SQL, notebooks)/DWSIM/FreeCAD/OpenFOAM runners for the grader
├── data/                          # not in git (stored in S3 / Hugging Face); download before running
│   ├── seed/                      # Accounts, student records; roadmap/ is the knowledge base (also the course catalogue)
│   └── bank/                      # Question bank as plain files (questions/), plus one template per grader (templates/)
├── docs/                          # Brief, references, plan.md, and the research report (research-report/, LaTeX)
└── docker-compose.yml             # the whole app (see below)
```

## Getting started

Needs Docker Desktop running, and the `data/` folder (seed files and question bank). `data/` is not in git: it is
stored separately (S3 or Hugging Face), so download it into `data/` at the repo root first. The api, its tests, the
database migrations and the executor image builds all read from it.

### Run everything in Docker

```bash
cp .env.example .env         # the only env file; set LLM_MODEL, LLM_API_KEY, LLM_API_BASE for the chat
docker compose up --build    # web on :5173, api on :8080, Adminer on :8088
```

The stack: Postgres, Redis, the api and web, the grader (its api, coordinator, Redis and one executor each for C++, Python (which also runs SQL and notebooks), DWSIM, FreeCAD and OpenFOAM; the questions come from `data/kb/questions`: the api loads them into Postgres, the grader reads the same files and unpacks its practicals at startup),
and Adminer on http://localhost:8088 (server `db`, user, password and database `buddy`). The first build is slow: the FreeCAD and
OpenFOAM executors download large toolchains while building (the finished images are about 1.6 GB for the grader
and 1.4 GB for the api). Add `-d` to run it in the background; `docker compose down` stops it.

`make reset` wipes every volume and starts again from the seed files: accounts, roadmaps, answers and chat memory.

**LLM.** Every model call goes through LiteLLM, configured only by `LLM_MODEL`, `LLM_API_KEY` and `LLM_API_BASE`
(nothing is hard-coded). Tested with `openai.gpt-oss-120b-1:0` on an OpenAI-compatible endpoint. Without them
the chat, written-answer grading and the grader's written feedback are off; everything else works.

### Develop with hot reload

```bash
cp .env.example .env   # if not done yet: the same root file serves Docker, the api and the web app
make install   # pnpm install + uv sync
make dev       # starts Postgres + Redis, then web on :5173 and api on :8080 (Ctrl+C stops web and api)
```

The practical grader only runs in Docker: `make grader` starts it on 127.0.0.1:8090 for the
api on the host. `make web` or `make api` starts just one. `make up` starts only the Postgres and Redis containers; `make down` stops
all containers. Don't run `make dev` while the full Docker stack is up: both use ports 5173 and 8080.

### Using the app

Either way, open **http://localhost:5173** (use `localhost`, not `127.0.0.1`: the API only accepts that origin, and the
login cookie is tied to the hostname):

The database starts with these seeded accounts (synthetic people). The api loads them from `data/seed` into a new,
empty database (`api/seed.py`); `make seed` empties the dev database and loads them again.

| Role | Email | Password |
|---|---|---|
| Admin | `admin@mycollege.edu` (from `.env`: `SEED_ADMIN_*`) | `admin12345` |
| Students | the 212 in `data/seed/public/users.csv`, e.g. `nikhil.kulkarni@mycollege.edu` | `student123` (`SEED_STUDENT_PASSWORD`) |

Admins can also create more admins at `/register` (open to anyone for now) and add or delete students on the
Students page (`/admin`). A student's name there opens their profile and academic record, where the admin edits
the profile and records courses, grades, elective choices and retakes. Students log in at `/login` and see
their own record, read-only, at `/profile`.

The 212 students are B.Tech Chemical (the only programme in the catalogue so far). 200 are in the three batches with a
finished semester behind them (semesters 3, 5 and 7, roll numbers S1001 to S1200). Twelve more are in semester 4
(S1201 to S1212, e.g. `kavya.hegde@mycollege.edu`): semesters 1 to 3 graded and semester 4's flexi course
registered, with CGPAs from 6.25 to 9.21 on both sides of the 8.0 that minors and double majors need (Kavya 8.02,
`siddharth.rawat` 7.97), one active backlog (`ritika.saxena`) and one cleared retake (`harshvardhan.rathore`). Their
Minors & double majors tab opens once semester 4 ends (api/pathways.py). Each has the record of every
semester they finished (failed courses taken again the next semester) and this semester's electives, and has
reviewed at least three courses they passed (Semester Planning's course details are worked out from these). The
first 20 (S1001 to S1020) also have six weeks of use: a goal across the four domains, a roadmap, quizzes and
checks with their mastery, check-ins, buddy conversations and what the buddy remembers about them, calendar items,
and five Study Circles with posts, shared links, and a past video call (transcript and summary) and a coming one each.
For example `nikhil.kulkarni@mycollege.edu` (AI-ML), `tanvi.deshpande@mycollege.edu` (placements DSA),
`harsh.agarwal@mycollege.edu` (finance), `kavya.reddy@mycollege.edu` (chemical design). The four who joined three
days ago (`ayesha.siddiqui`, `dev.menon`, `yash.tiwari`, `rahul.mishra`) show a newcomer; the other 192 have not
onboarded yet.

### The student journey

A student's **first login** goes to onboarding (`/onboarding`), then into the app:

1. **Onboarding.** Confirm the academic record, pick a goal (Entry-level SDE, Backend SDE or Chemical core
   graduate trainee), choose whether to plan this semester's courses too, set study time for each weekday, and pick
   a target date. The date is checked live: the screen says whether everything fits, and if not, offers more
   minutes a day, the earliest date that fits, or keeping the date and trimming optional work.
2. **Skill check.** Up to 24 multiple-choice questions that adapt by topic: each skill starts at the topic the
   student's own rating points to, a pass moves deeper and a miss moves back. Three correct of three on a topic
   makes it provisional: its first module is skipped and the rest stay to confirm it. It can be skipped and taken
   later from the dashboard, or taken again (`/skill-check`); it never repeats a question.
3. **Today** (`/`). Today's work, mark it done, missed-work replans (shift or compress), and "your recent
   results change your roadmap" previews. The **demo clock** buttons move this student's date forward, to
   simulate a journey.
4. **Roadmap** (`/roadmap`). A week-by-week calendar, what was trimmed, credit checks, and every version with why it
   changed. **Open the map** draws it as the island map.
5. **Mastery** (`/mastery`). Three levels. Each topic has one estimate and one of six states (unknown, provisional,
   learning, mastered, stuck, needs refresh) with the reason behind it. Each skill has four rules. The goal has
   its own list of checks, with timed sets (a coding mock, a mock-interview set, a timed quiz) as its evidence.
   "Completed" (modules done) is kept apart from "demonstrated" (what the answers support). The rules are in
   [`docs/personalisation`](docs/personalisation/README.md).
6. **Practice** (`/practice`). Topic quizzes, practicals checked by the grader, and written interview answers graded
   three times by the LLM against their rubric. Only a first attempt at a question counts as evidence; a repeat, a
   rushed answer or a question seen as a worked example is saved as practice.
7. **Buddy** (the chat button on every page). It answers from the roadmap, mastery and long-term memory, and can
   change the goal, date, weekday hours, breaks, tests, college courses and electives, or replan. Every change
   comes as a preview card that the student accepts or rejects; nothing changes without that.

### Where the data lives

| Data | Where |
|---|---|
| Accounts (admins and students) | Postgres, table `users`. The schema is Alembic migrations in `apps/api/src/api/migrations/versions/`; the seed is one CSV per table in `data/seed/<schema>/` (`public`, `memory`), loaded by `api/seed.py`. |
| Course catalogue | Postgres: `departments`, `programmes`, `courses`, `grade_scale`. Seeded from `data/seed/public/departments.csv` and `programmes.csv`, and from the knowledge base's `courses.csv`, `open_electives.json` and `rules.json` in `data/kb/`, so there is one copy of the catalogue. |
| Student profiles | Postgres: `students` (roll number, programme, admission year, current semester, honours) and `student_courses` (one row per attempt at a course: semester taken, elective slot filled, grade). Seeded from `data/seed/public/students.csv` and `student_courses.csv`. |
| CGPA, SGPA, credits, backlogs | Not stored. The API works them out from `student_courses` on every read, so an edit shows straight away. |
| Login sessions | Redis: `session:<sid>` (user id, login time, browser, IP) and `user_sessions:<user id>` (that user's sids), expiring after 7 days. `sid` is the SHA-256 of the cookie token. Kept in memory only, so restarting Redis logs everyone out. |
| Knowledge base (domains: skills, topics, modules, prerequisites, tracks; the course catalogue, calendar, timetable, rules) | Files in `data/kb/`, read by the api at startup; never stored in the database |
| Question bank | JSON in `data/kb/questions/`, loaded into the `questions` table; the grader gets folders made from it (docs/question-bank.md). MCQ answers never leave the api. |
| Onboarding answers and study settings | Postgres `learner_settings`: goal, target date, mode, weekday minutes, breaks, added tests, college courses on or off, elective picks |
| Evidence | Postgres `learner_events` (append-only scores, finished work, claims) and `attempts` (every answer and submission, with grader results copied in). Mastery and the engine's state are recomputed from them on every read. |
| Roadmaps | Postgres `plans`: every accepted version with its reason and change list. An admin edit to a student's record rebuilds it straight away. |
| Chat | Postgres `chat_sessions`, `chat_messages` and `proposals` (each previewed change and the student's decision); long-term memory (`api.memory`) in the Postgres `memory` schema: `notes` (people, facts, preferences, decisions, workstreams) with `note_facts`, `note_aliases` and `note_links`, plus `profiles`, `transcripts` and the change history (`events`, `note_revisions`, `profile_revisions`), all keyed by `user_id` |
| Quizzes in progress | Redis `quiz:<id>`, one day |
| Practical submissions | The grader's own Redis and the `grader-jobs` volume, kept 24 hours |
| In the browser | Only the HttpOnly `lb_session` cookie holding the token |

The API applies any pending migrations when it starts. `docker compose down` keeps the accounts;
`docker compose down -v` wipes everything, and the next API start recreates the tables and seed accounts.

### Database migrations

```bash
make migration m="add courses"   # new numbered file in apps/api/src/api/migrations/versions/ (write raw SQL in it)
make migrate                     # apply pending migrations (the API also does this on startup)
cd apps/api && uv run alembic downgrade -1   # undo the last one; `uv run alembic history` lists them
```

