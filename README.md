<p align="center"><img src="apps/web/public/brand/horizontal-light.svg" alt="Kibo" width="280" /></p>

<h1 align="center">Kibo</h1>

Kibo is a personalised learning buddy for college students. A student picks a domain (AI & ML, software
engineering, chemical engineering, business & finance) and a career goal. Kibo then builds a week-by-week
roadmap that fits around their semester and exams. It tests what they can really do with checks, practicals and
mock interviews, and replans as the evidence comes in. Rules decide; the language model only writes words, and
every change it suggests is a preview the student accepts or rejects.

## Architecture

### Runtime

The browser talks to the api. The api holds every rule: the roadmap engine, mastery, checks, the buddy chat and
Interview Studio. Postgres keeps the facts and every accepted plan version; Redis keeps login sessions. Code, SQL
and engineering submissions go to a separate grader, which runs them in sandboxed executors with no network. The
language model is reached through LiteLLM. Study Together video calls run on our own LiveKit server.

```mermaid
flowchart LR
  B["Browser<br/>web · React 19 + Vite · :5173"]
  subgraph API["api · FastAPI · :8080"]
    direction TB
    R["Routes"]
    ENG["Roadmap engine<br/>pure function + verifier"]
    MAS["Mastery and checks<br/>evidence, BKT"]
    CHAT["Buddy chat<br/>tools → previews"]
    IS["Interview Studio"]
    PRO["Proactive loop<br/>every 15 min"]
    R --> ENG
    R --> MAS --> ENG
    R --> CHAT --> ENG
    R --> IS
  end
  subgraph GR["grader · internal only"]
    direction TB
    GA["grader-api + coordinator"]
    GRD[("grader Redis")]
    EX["executors · no network<br/>C++ · Python, SQL, notebooks<br/>DWSIM · FreeCAD · OpenFOAM"]
    GA --> GRD
    GA --> EX
  end
  PG[("Postgres<br/>facts · plans · proposals<br/>questions · buddy memory")]
  RD[("Redis<br/>sessions · quizzes")]
  KB[["data/kb<br/>domains · catalogue · calendar<br/>question bank"]]
  LLM(["LLM via LiteLLM<br/>words only"])
  LK["LiveKit<br/>Study Together calls"]

  B -- "/api · lb_session cookie" --> R
  B <-->|WebRTC| LK
  R <--> PG
  R <--> RD
  ENG -. "reads at startup" .-> KB
  R -- "submissions" --> GA
  GA -. "unpacks practicals at startup" .-> KB
  CHAT & IS & PRO --> LLM
  PRO --> PG
  R -- "tokens · webhooks" --> LK
```

### The evidence loop

Each fact is written once. Mastery, the student's state and the roadmap are worked out again on every read, so a
rule change, a reset or an admin correction is just a recompute. The only output that is stored is the plan
version the student accepts.

```mermaid
flowchart LR
  DO["Student answers,<br/>finishes a module,<br/>sets hours or a goal"] --> F[("attempts · learner_events<br/>learner_settings · student_courses")]
  F --> C["Which answers count"] --> S["Student state<br/>BKT · pace · spread"]
  S --> M["Mastery<br/>topic · skill · goal"]
  S --> RM["Roadmap engine<br/>order · schedule · fit · compress"]
  RM --> V{"Verifier"}
  V -- "passes" --> P["Preview<br/>one line per change"]
  V -- "fails" --> X["Rejected, never saved"]
  P -- "student accepts" --> PL[("plans<br/>accepted versions")]
  CH["Buddy chat or the bell"] -- "change request" --> RM
```

### Where the content comes from

The knowledge base and the question bank are built offline, checked by code, and committed under `data/`.

```mermaid
flowchart LR
  subgraph OFF["Offline tools in this repo"]
    direction TB
    G2M["goals-to-modules/<br/>skill-prerequisite graph per domain"]
    QA["questions-generator/part-a<br/>question bank builder"]
    QB["questions-generator/part-b<br/>SQL story cases"]
    QC["questions-generator/part-c<br/>Interview Studio items"]
  end
  G2M -- "skills · prerequisites · resource map" --> QA
  G2M -- "skill_graph_to_seed.py<br/>goals_to_seed.py" --> DOM["data/kb/domains/#lt;domain#gt;/<br/>skills · topics · modules<br/>prerequisites · tracks · goals"]
  QA -- "questions_to_seed.py" --> Q["data/kb/questions/#lt;domain#gt;.jsonl"]
  QB -- "append_practicals.py<br/>append_written.py" --> Q
  QC -- "append_interview.py" --> QI["data/kb/questions/interview/"]
  DOM --> APP["api: roadmap engine"]
  Q --> DB[("Postgres questions")]
  QI --> DB
  Q --> GRA["grader: practicals"]
```

The detailed diagrams (topic states, the skill check, building the roadmap, chat proposals, the proactive buddy,
a student's day and week) are in [docs/architecture/architecture-diagrams.md](docs/architecture/architecture-diagrams.md).
The illustrated explainer is `docs/architecture/how-it-works.html`.

**Deployment.** `deploy/cloudrun/` builds every image and deploys them as one Cloud Run service: web (nginx, which
also proxies `/api`), api, Postgres, Redis, the grader and the five executors as containers of that service. LiveKit
runs on its own VM. The deploy is usually run by hand from the GitHub Actions workflow.

## Repository structure

```text
adobe-interiit-tech-15/
├── apps/
│   ├── api/                       # Backend (FastAPI + uv) — :8080. Roadmap engine in src/api/roadmap/
│   ├── web/                       # Frontend (React 19 + Vite) — :5173
│   ├── grader/                    # Practical grader: api + coordinator (own services, internal only)
│   └── executor/                  # Sandboxed C++/Python (+ SQL, notebooks)/DWSIM/FreeCAD/OpenFOAM runners for the grader
├── data/                          # Seed data and knowledge base, in git
│   ├── seed/                      # What goes into the database: accounts, student records (public/, memory/)
│   └── kb/                        # Knowledge base (domains, course catalogue, calendar) and the question bank (questions/)
├── goals-to-modules/              # Offline: builds each domain's skill-prerequisite graph and career goals
├── questions-generator/           # Offline: part-a question bank, part-b SQL story cases, part-c interview items
├── deploy/cloudrun/               # Build and deploy to Cloud Run
├── docs/                          # Design docs by topic (see docs/README.md) and the research report
├── docker-compose.yml             # the whole app (see below)
└── Makefile                       # dev, reset, seed, grader, migrations
```

## Getting started

Needs Docker Desktop running. The `data/` folder (seed files and question bank) comes with the clone; the api, its
tests, the database migrations and the executor image builds all read from it.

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

1. **Onboarding.** Confirm the academic record, pick a direction (AI & machine learning, Software engineering,
   Chemical engineering, Business & finance) and a career goal in it, such as *Data scientist* or *Backend
   developer* ([docs/roadmap/career-goals.md](docs/roadmap/career-goals.md)). Then choose whether to plan this
   semester's courses too, set study time for each weekday, and pick a target date. The date is checked live: the screen says whether everything fits, and if not, offers more
   minutes a day, the earliest date that fits, or keeping the date and trimming optional work.
2. **Skill check.** Up to 24 multiple-choice questions that adapt by topic: each skill starts at the topic the
   student's own rating points to, a pass moves deeper and a miss moves back. Three correct of three on a topic
   makes it provisional: its first module is skipped and the rest stay to confirm it. It can be skipped and taken
   later from the dashboard, or taken again (`/skill-check`); it never repeats a question.
3. **Dashboard** (`/`). Today's work, mark it done, missed-work replans (shift or compress), and "your recent
   results change your roadmap" previews. The app runs on the real date ([docs/roadmap/one-clock.md](docs/roadmap/one-clock.md)).
4. **My Journey** (`/journey`). The roadmap week by week, the tracks added on top of the goal, what was trimmed,
   and every version with why it changed. Around exams the roadmap pauses
   ([docs/roadmap/exam-pause.md](docs/roadmap/exam-pause.md)).
5. **Mastery** (`/mastery`). Three levels. Each topic has one estimate and one of six states (unknown, provisional,
   learning, mastered, stuck, needs refresh) with the reason behind it. Each skill has four rules. The goal has
   its own list of checks, with timed sets (a coding mock, a mock-interview set, a timed quiz) as its evidence.
   "Completed" (modules done) is kept apart from "demonstrated" (what the answers support). The rules are in
   [`docs/personalisation`](docs/personalisation/README.md).
6. **Practice** (`/practice`). Every question in the bank, with search and filters: topic quizzes, practicals
   checked by the grader, SQL story cases in the case room, and written answers graded three times by the LLM
   against their rubric. Only a first attempt at a question counts as evidence; a repeat, a rushed answer or a
   question seen as a worked example is saved as practice
   ([docs/assessment/practice-library.md](docs/assessment/practice-library.md)).
7. **Buddy** (the chat button on every page, and **My Buddy**). It answers from the roadmap, mastery and long-term
   memory, and can change the goal, date, weekday hours, breaks, tests, college courses and electives, or replan.
   Every change comes as a preview card that the student accepts or rejects; nothing changes without that. It also
   speaks first, through the bell ([docs/community/proactive-buddy.md](docs/community/proactive-buddy.md)).
8. **Academics.** The **Calendar** (`/calendar`) and **Semester Planning** (`/semester`): college courses,
   electives and how they share time with the roadmap
   ([docs/roadmap/semester-and-roadmap.md](docs/roadmap/semester-and-roadmap.md)).
9. **Beyond classes.** **Interview Studio** (`/interview-studio`): mock interviews with graded technical rounds
   ([docs/assessment/ai-interviewer.md](docs/assessment/ai-interviewer.md)). **Opportunities** (`/opportunities`).
   **Study Circles** (`/study-circles`): small groups from the same college, with group video calls
   ([docs/community/study-circles.md](docs/community/study-circles.md)).

### Where the data lives

| Data | Where |
|---|---|
| Accounts (admins and students) | Postgres, table `users`. The schema is Alembic migrations in `apps/api/src/api/migrations/versions/`; the seed is one CSV per table in `data/seed/<schema>/` (`public`, `memory`), loaded by `api/seed.py`. |
| Course catalogue | Postgres: `departments`, `programmes`, `courses`, `grade_scale`. Seeded from `data/seed/public/departments.csv` and `programmes.csv`, and from the knowledge base's `courses.csv`, `open_electives.json` and `rules.json` in `data/kb/`, so there is one copy of the catalogue. |
| Student profiles | Postgres: `students` (roll number, programme, admission year, current semester, honours) and `student_courses` (one row per attempt at a course: semester taken, elective slot filled, grade). Seeded from `data/seed/public/students.csv` and `student_courses.csv`. |
| CGPA, SGPA, credits, backlogs | Not stored. The API works them out from `student_courses` on every read, so an edit shows straight away. |
| Login sessions | Redis: `session:<sid>` (user id, login time, browser, IP) and `user_sessions:<user id>` (that user's sids), expiring after 7 days. `sid` is the SHA-256 of the cookie token. Kept in memory only, so restarting Redis logs everyone out. |
| Knowledge base (domains: skills, topics, modules, prerequisites, tracks; the course catalogue, calendar, timetable, rules) | Files in `data/kb/`, read by the api at startup; never stored in the database |
| Question bank | JSON in `data/kb/questions/`, loaded into the `questions` table; the grader gets folders made from it (docs/assessment/question-bank.md). MCQ answers never leave the api. |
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

## Documentation

The design docs are in [`docs/`](docs/README.md), grouped by topic. Each feature doc is the plan, followed by
what was built.

| Folder | What is in it |
| --- | --- |
| [docs/architecture](docs/architecture/) | Architecture diagrams, the how-it-works page, the user journey, the first prototype plan |
| [docs/roadmap](docs/roadmap/) | Domains and tracks, career goals, shared skills, semester planning, exam pause, restarts, the clock |
| [docs/assessment](docs/assessment/) | The question bank, mastery checks, Practice, SQL story cases, Interview Studio |
| [docs/community](docs/community/) | Study Circles, Study Together video calls, the proactive buddy |
| [docs/personalisation](docs/personalisation/README.md) | The mastery model and its rules, trade-offs and adaptation, the strategy report |
| [docs/research-report](docs/research-report/README.md) | The research report, the requirements checklist and research notes |
| [docs/reference](docs/reference/) | The problem statement and other outside inputs |

Each app has its own README too: [api](apps/api/README.md), [grader](apps/grader/README.md),
[executor](apps/executor/README.md), and the roadmap engine's [rules](apps/api/src/api/roadmap/README.md).

