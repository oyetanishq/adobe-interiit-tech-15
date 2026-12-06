<p align="center"><img src="apps/web/public/brand/horizontal-light.svg" alt="Kibo" width="280" /></p>

<h1 align="center">Kibo</h1>

Kibo is a personalised learning buddy for college students. A student picks a direction (AI & machine learning,
software engineering, chemical engineering, or business & finance) and a career goal in it, such as *Data
scientist* or *Backend developer*. Kibo builds a week-by-week roadmap that fits around their semester and exams,
tests what they can really do, and replans as the evidence comes in.

One rule runs through the whole system: **code decides, the language model only writes words.** Code chooses
the questions, counts the points, builds and verifies the plan. The model explains, words a nudge, or ticks
the checks of a marking guide, quoting the answer as proof. Every change to a plan, whoever suggests it, is shown
as a preview that the student accepts or rejects.

## What a student can do

| Page | What it does |
| --- | --- |
| **Onboarding** | Confirm the academic record, pick a direction and a career goal, set study time per weekday and a target date. The date is checked live; if the plan doesn't fit, it offers more minutes a day, the earliest date that fits, or trimming optional work. |
| **Skill check** | At most 24 multiple-choice questions that adapt by topic, starting where the student's own rating points. A pass moves deeper, a miss moves back. |
| **Dashboard** | Today's work, missed-work replans (shift or compress), and previews when recent results change the roadmap. |
| **My Journey** | The roadmap week by week, the tracks added on top of the goal (at Basics, Working or Full depth), what was trimmed, and every plan version with the reason it changed. |
| **Mastery** | Three levels: each topic's state and estimate, each skill's four rules, and the goal's readiness list with its timed sets. "Completed" (modules done) is kept apart from "demonstrated" (what the answers support). |
| **Practice** | Every question in the bank, with search and filters: quizzes, written answers, hands-on tasks (code, SQL, notebooks) and SQL detective cases. |
| **My Buddy** | A chat that answers from the roadmap, mastery and long-term memory, and can change the goal, date, hours, breaks, tests, courses and electives. It also speaks first, through the bell. An assistant on the student's own computer can read the same through MCP. |
| **Calendar, Transcript, Semester Planning** | College courses, exams and electives, sharing time with the roadmap. Around exams the roadmap pauses. The Transcript shows the academic record (CGPA, credits, backlogs, every semester's courses), with a review button on each passed course. |
| **Interview Studio** | Mock interviews: resume grill, HR round, job-description interview, opportunity interview and DSA round, with graded technical rounds. |
| **Opportunities** | A catalogue of opportunities, each listing the skills and levels it needs. |
| **Study Circles** | Small groups (3 to 8 students) from the same college: a feed, a skill exchange, shared links, and scheduled group video calls. |

## Architecture

### 1. The system

The browser talks to the api, which holds every rule. Postgres keeps the facts and every accepted plan version;
Redis keeps login sessions and quizzes in progress. Code, SQL and engineering submissions go to a separate grader,
which runs them in sandboxed executors with no network. The model is reached through LiteLLM. Study Together video
calls run on our own LiveKit server.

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
  KB[["data/knowledge_base<br/>domains · catalogue · calendar<br/>question bank"]]
  LLM(["LLM via LiteLLM<br/>words only"])
  LK["LiveKit<br/>Study Together calls"]
  AS["Student's own assistant<br/>any MCP client"]

  B -- "/api · lb_session cookie" --> R
  AS -- "POST /mcp · token<br/>reads · previews only" --> R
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

### 2. Where the content comes from

The knowledge base and the question bank are built offline by tools in this repo, checked by code, and committed
under `data/`. `goals-to-modules` builds each domain's skill-prerequisite graph from course sheets and their text:
skills are nodes, and an edge "A before B" is accepted only on evidence (teaching order across courses,
back-reference quotes, curated judgement). The question generators write items with verified solutions.

```mermaid
flowchart LR
  subgraph OFF["Offline tools in this repo"]
    direction TB
    G2M["goals-to-modules/<br/>skill-prerequisite graph per domain"]
    QA["questions-generator/part-a<br/>question bank builder"]
    QB["questions-generator/part-b<br/>SQL story cases"]
    QC["questions-generator/part-c<br/>Interview Studio items"]
    QD["questions-generator/part-d<br/>DWSIM · FreeCAD · OpenFOAM practicals"]
  end
  G2M -- "skills · prerequisites · resource map" --> QA
  G2M -- "skill_graph_to_seed.py<br/>goals_to_seed.py" --> DOM["data/knowledge_base/domains/#lt;domain#gt;/<br/>skills · topics · modules<br/>prerequisites · tracks · goals"]
  QA -- "questions_to_seed.py" --> Q["data/knowledge_base/questions/#lt;domain#gt;.jsonl"]
  QB -- "append_practicals.py<br/>append_written.py" --> Q
  QD -- "append_practicals.py<br/>run and graded in the engines" --> Q
  QC -- "append_interview.py" --> QI["data/knowledge_base/questions/interview/"]
  DOM --> APP["api: roadmap engine"]
  Q --> DB[("Postgres questions")]
  QI --> DB
  Q --> GRA["grader: practicals"]
```

### 3. The evidence loop: written once, worked out on read

Each fact is written once. Mastery, the student's state and the roadmap are worked out again on every read and
never saved, so a rule change, a reset or an admin correction is just a recompute. The only output that is stored
is the plan version the student accepts.

```mermaid
flowchart TB
  subgraph DO["1 · The student does"]
    direction LR
    A1["Answers a question"]
    A2["Finishes a module"]
    A3["Says I know this"]
    A4["Opens a worked example"]
    A5["Sets goal, hours, breaks"]
  end
  subgraph FACTS["2 · Facts, written once"]
    direction LR
    T1[("attempts")]
    T2[("learner_events")]
    T3[("dashboard_state")]
    T4[("learner_settings<br/>student_courses")]
  end
  subgraph RULES["3 · Worked out on every read, never stored"]
    direction LR
    R1["Which answers count"] --> R2["One event log"] --> R3["Student state<br/>BKT · pace · spread"]
  end
  subgraph OUT["4 · What the student sees"]
    direction LR
    O1["Roadmap"]
    O2["Mastery"]
    O3["Recommendation"]
    O4["Buddy chat and bell"]
  end
  P[("plans<br/>accepted versions only")]
  A1 --> T1
  A2 & A3 --> T2
  A4 --> T3
  A5 --> T4
  T1 --> R1
  T2 & T3 --> R2
  T4 --> R3
  R3 --> O1 & O2 & O3 & O4
  O1 -- "on accept" --> P
```

### 4. One topic: six states

Each topic has one estimate, the chance the student knows it, moved by each counted answer with Bayesian knowledge
tracing (slip 0.10, learn 0.10; guess 0.25 for a multiple-choice question, lower for written and hands-on work).
The state decides what the roadmap does with the topic.

```mermaid
stateDiagram-v2
  direction LR
  state "Needs refresh" as Refresh
  [*] --> Unknown
  Unknown --> Provisional: check 3/3 or strong grade
  Unknown --> Learning: first answer
  Provisional --> Learning: a wrong answer
  Provisional --> Mastered: confirmed
  Learning --> Mastered: last 3 right, p ≥ 0.95
  Learning --> Stuck: 10 answers
  Stuck --> Learning: worked example
  Mastered --> Refresh: 7 / 14 / 28 days
  Refresh --> Mastered: right
  Refresh --> Learning: wrong
  Mastered --> Learning: p under 0.40
```

### 5. The skill check at onboarding

It probes must-have skills on 3 topics, should-have on 2 and could-have on 1, taking turns across skills. Where it
starts depends on the student's own rating; each result moves it halfway up or down. Questions come from a
shuffle seeded per student, so another round never repeats one.

```mermaid
flowchart TD
  S["Next skill's turn<br/>most necessary first"] --> ST["Start topic from the rating<br/>On my own: middle · Can teach: last · lower: first"]
  ST --> Q["Ask a question this student has never met"]
  Q --> RU{"Under 2 seconds?"}
  RU -- "yes, up to 3 times" --> Q
  RU -- no --> R{"Result on this topic"}
  R -- "3 correct" --> PASS["Pass: topic provisional<br/>earlier, easier topics inferred"]
  R -- "a wrong answer takes it under 0.40" --> MISS["Miss: the topic is a gap"]
  R -- "not decided yet" --> Q
  PASS --> UP["Move halfway towards the hardest topic"]
  MISS --> DOWN["Move halfway back towards the first"]
  UP --> END{"24 questions asked<br/>or every skill done?"}
  DOWN --> END
  END -- no --> S
  END -- yes --> PLAN["Build the first roadmap"]
```

### 6. A check: recognise, explain, do

After a module, a check climbs a ladder like a driving test: theory first, then driving with the examiner. Each
rung has its own grader, and only a first, unrushed attempt counts as evidence.

```mermaid
flowchart TD
  S(["Start a check<br/>topic · minutes · seed"]) --> R1["Rung 1 · RECOGNISE<br/>MCQ with P(right) closest to 0.7<br/>marked by code"]
  R1 --> U1["p ← BKT(p, answer)"]
  U1 --> D1{"p < 0.40<br/>after 2+ answers?"}
  D1 -- yes --> STOP["Stop early<br/>review the prerequisite"]
  D1 -- no --> D2{"Last 2 right<br/>and p ≥ 0.60?"}
  D2 -- "no, time left" --> R1
  D2 -- yes --> R2["Rung 2 · EXPLAIN<br/>written answer, 150–300 words"]
  R2 --> A2["Model ticks each check with a quote, 3 times<br/>code verifies the quotes and counts the points"]
  A2 --> D3{"Time for rung 3?"}
  D3 -- yes --> R3["Rung 3 · DO<br/>code · SQL · notebook · CAD"]
  R3 --> A3["Grader runs hidden tests in the sandbox<br/>score = rubric %"]
  A3 --> DONE(["Topic state updated"])
  D3 -- no --> DONE
```

### 7. Building the roadmap

A pure function: knowledge base, profile, event log and today in, a plan out. Every plan passes an independent
verifier before it can be saved.

```mermaid
flowchart TD
  IN["Profile + event log + today"] --> ST["Student state<br/>levels, weak topics, pace, spread"]
  ST --> NEED["Needed modules<br/>up to the goal's level, not done, shown or covered<br/>+ prerequisites + reviews for weak topics"]
  NEED --> W["Weights<br/>MUST at least 75 · SHOULD at least 50 · COULD<br/>a module weighs as much as what depends on it"]
  W --> ORD["Study order<br/>always prerequisites first"]
  ORD --> MIN["Minutes = module minutes × pace"]
  CAP["Daily capacity<br/>college share: 50% teaching · 100% exams and 5 days before<br/>break days: 0"] --> SCH
  MIN --> SCH["Schedule in order<br/>pieces of 30 min or more"]
  SCH --> FIT{"Fits?<br/>spare time ≥ buffer"}
  FIT -- yes --> VER["Verifier"]
  FIT -- no --> OPT["Three ways out<br/>more minutes a day · later date · compress"]
  OPT --> CMP["Compress: exact optimiser<br/>MUST never cut · SHOULD kept before COULD<br/>shorten before drop · prerequisites kept"]
  CMP --> VER
  VER -- passes --> PREV["Preview with a line per change"]
  VER -- fails --> REJ["Rejected, never saved"]
  PREV -- "student accepts" --> SAVE[("New plan version")]
```

### 8. A change from chat: preview, then accept

The chat model can't change the plan. It calls a tool, which builds a preview and stores it as a proposal. Only
the student's click applies it, and only if nothing has moved underneath it in the meantime.

```mermaid
sequenceDiagram
  autonumber
  actor S as Student
  participant B as Buddy chat (LLM)
  participant T as Plan tools
  participant E as Roadmap engine
  participant D as Postgres
  S->>B: I can only do 1 hour on weekdays
  B->>T: set_hours for Monday to Friday
  T->>E: build with the new hours, then verify
  alt fits and passes the checks
    T->>D: proposal, pending, with a hash
  else does not fit or fails a check
    T->>E: fit options and a compressed plan
    T->>D: proposal, impossible, with alternatives
  end
  B-->>S: preview card, before and after
  S->>T: Accept
  T->>D: lock the student, re-check version, hash, rules
  alt nothing changed
    T->>D: save settings and the new plan version
  else the plan moved meanwhile
    T-->>S: proposal is stale, ask again
  end
```

### 9. The proactive buddy

Code decides when to speak and what is true. The model only words the message, and a fixed line is used if the
model is off. A button that would change the plan opens the same preview as chat.

```mermaid
flowchart TD
  L["Every 15 minutes<br/>students active in the last 14 days"] --> TR["Collect triggers"]
  TR --> P["Keep the first in priority order<br/>calendar, goal at risk, missed, mood, stuck, re-check, win"]
  P --> LIM{"Allowed now?"}
  LIM -- "asleep · daily cap reached · under 2 h since the last<br/>same reason before · dismissed in the last 3 days" --> SKIP["Stay quiet"]
  LIM -- yes --> W["Model writes one short line<br/>from facts and memory"]
  W -- "model off or fails" --> FB["Fixed fallback line"]
  W --> BELL["Bell message with buttons"]
  FB --> BELL
  BELL --> CH{"Student taps"}
  CH -- "Shift · Compress · Short set" --> PR["Preview card, same as chat"]
  CH -- "Talk it through" --> CHAT["Opens chat"]
  CH -- "I'm fine · dismiss" --> REST["That kind rests 3 days"]
```

## How it works

**Knowledge base.** Four domains, each a graph of skills, topics and modules: AI & ML (82 topics, 312 modules),
software engineering (79 topics, 496 modules), chemical engineering (99 topics, 446 modules) and business & finance
(79 topics, 202 modules). A shared `core` domain holds the skills several domains need (Python basics, SQL querying),
so a student learns them once. Each domain has 10 or 11 tracks (Classical ML, NLP, Backend, ...) and 3 to 5 career
goals. A goal says which topics it needs, how much each matters (MUST, SHOULD or COULD) and how deep to go;
tracks are add-ons on top of it. Every module links to its learning resources, with the student's favourite
formats first.

**Mastery at three levels.** A *topic* is mastered when the estimate reaches 0.95 with the last three counted
answers right, and is re-checked 7, 14 and 28 days later. A *skill* is mastered when every needed topic is
mastered, nothing it builds on has a gap, re-checks a week or more later were passed, and hands-on work was passed
(or a timed quiz, where the bank has no hands-on task). The *goal* is ready when the gap is small, nothing is
unknown, the must-have skills are mastered, the plan passes the academic rules, and the goal's own timed evidence
is in: a coding mock, a mock-interview set, a timed SQL or mixed set. Missing evidence is shown as "unknown",
never as zero.

**What counts as evidence.** Only the first attempt at a question counts. A repeat, an answer given in under two
seconds, or a question the student saw as a worked example is kept as practice. "I'm not sure yet" counts as a
wrong answer. A college grade of B or better makes a topic provisional, and a later module still confirms it.

**Grading.** Multiple-choice answers are marked by code, and their answers never leave the api. A written answer
is marked against a guide of checks, each worth one point. The model must quote the student's words for every
check it ticks; code verifies the quote and counts the points. This runs three times, and gradings more than one
point apart are shown but not counted. Hands-on tasks run in the grader against hidden tests with a fixed rubric.

**The roadmap engine.** Planning is a pure function, checked by an independent verifier. College time comes first:
half the day's capacity during teaching weeks, all of it in exam weeks and the five days before, none on break
days. A module a college course teaches belongs to that course: it is studied once, as the course's own study
blocks, paced to mid-sems and end-sems. When the plan doesn't fit, compression is an exact optimiser that never
cuts MUST work, keeps SHOULD before COULD, and shortens before it drops. "A lighter day" moves today's optional
work later, and a student back after a break gets a calm welcome-back card with one small first task.

**The buddy.** The chat answers from the roadmap, mastery and a long-term memory of notes (people, facts,
preferences, decisions) kept per student. Its tools can change the goal, date, hours, breaks, tests, courses and
electives, but each change is a proposal: a preview the student accepts, re-checked at the moment of acceptance.
The proactive loop speaks first when a goal is at risk, work was missed, a topic is stuck or a re-check is due.

**Interview Studio.** Five modes: resume grill, HR round, job-description interview, opportunity interview and a
timed DSA round. The model reads a resume or job description into a fixed format, quoting every skill it finds;
code checks the quotes and chooses the questions. Questions come from the question bank, a seed of interview items
(HR, motivation, pitch, situational) and templates whose slots are filled only with words from the resume. Every
item has its marking guide written before any interview runs, so the report is counted by code.

**Question bank.** 4,150 items across the domains: 2,720 multiple-choice questions, 679 written items and 751
hands-on tasks (512 code, 203 notebooks, 18 SQL, and 6 each for DWSIM, FreeCAD and OpenFOAM). The hands-on tasks
include two SQL detective cases told over nine chapters, 307 problems from the CSES Problem Set, and chemical
engineering flowsheets, CAD parts and CFD cases whose references were built and graded in the real engines, each
with a wrong answer that must lose marks. Generated items pass code checks, independent solves and an
automatic review before they ship; items added by agents pass format checks and blind-marked examples. One JSON line
per question in `data/knowledge_base/questions/` is the only source; the api loads it into Postgres and the grader unpacks its
practicals from the same files.

**Study Circles.** Open circles appear in Discover, ranked by how close their goal is to yours and whether their
members can help with what you need. Private circles grow by invitation. Members plan Study Together sessions,
which show in everyone's calendar; the call has chat, screen share, optional in-browser captions and a summary
afterwards.

**Runs on its own.** `docker compose up` starts everything locally: web, api, Postgres, Redis, Adminer, LiveKit,
the grader and its five executors. Nothing calls out of the stack except model calls, through LiteLLM, to the
configured provider: the executors have no network at all, LiteLLM's price map is read from the package, and video
calls go through the LiveKit server in the stack. (`deploy/ec2/` hosts the same stack on one VM, video calls
included; `docker compose up` doesn't use it.)

## Repository structure

```text
adobe-interiit-tech-15/
├── apps/
│   ├── api/                       # Backend (FastAPI + uv) — :8080. Roadmap engine in src/api/roadmap/
│   ├── web/                       # Frontend (React 19 + Vite) — :5173
│   ├── grader/                    # Practical grader: api + coordinator (own services, internal only)
│   ├── executor/                  # Sandboxed C++/Python (+ SQL, notebooks)/DWSIM/FreeCAD/OpenFOAM runners
│   └── stress/                    # k6 load, race and model-outage tests on a throwaway stack with a fake model
├── data/
│   ├── seed/                      # What goes into the database: accounts, student records (public/, memory/)
│   └── knowledge_base/            # Knowledge base (domains, course catalogue, calendar) and the question bank
├── goals-to-modules/              # Offline: each domain's skill-prerequisite graph and career goals
├── questions-generator/           # Offline: part-a question bank, part-b SQL story cases, part-c interview items,
│                                  #   part-d DWSIM/FreeCAD/OpenFOAM practicals
├── deploy/ec2/                    # Our own hosting on one VM: Caddy + docker-compose.yml (deploy/ec2/README.md)
├── docker-compose.yml             # The whole app
└── Makefile                       # dev, reset, seed, grader, migrations
```

## Getting started

Needs Docker with Compose v2 and no GPU. Built and run on linux/arm64 (8 CPU cores). `data/` comes with the clone.

```bash
cp .env.example .env   # set LLM_API_KEY; the model defaults to openai/gpt-5
docker compose up      # web on :5173, api on :8080, Adminer on :8088
```

`docker compose up` needs no arguments. It builds any image that is missing, the api applies its migrations, and
an empty database is loaded from the seed. All images together are 4.3 GB (measured on linux/arm64): the api is
0.9 GB, the grader 0.8 GB and its five executors 1.8 GB. The first start takes longest, because it builds the images and the
FreeCAD and OpenFOAM executors install large toolchains; later starts reuse them. The seed data is 65 MB.

**Reset to the original state:**

```bash
docker compose down -v && docker compose up   # the same as: make reset
```

`down -v` deletes every volume (accounts, answers, roadmaps, chat and memory). On the next start the api loads
`data/seed/` into the new, empty database. `docker compose down` without `-v` stops the stack and keeps the data.

### The model

| | Model |
| --- | --- |
| LLM | `openai/gpt-5`, the default `LLM_MODEL` in `.env.example` |
| Embeddings | None: the buddy's long-term memory is searched by matching words, so `EMBEDDING_MODEL` is not read |

Every model call goes through the LiteLLM library: the buddy chat, written-answer grading, Interview Studio, the
bell's wording, memory notes, and the grader's feedback on practicals. It is configured only by `LLM_MODEL`,
`LLM_API_KEY` and `LLM_API_BASE` (empty for OpenAI; set it for Azure, Bedrock or any OpenAI-compatible endpoint).
No model name, key or endpoint is in the code or the images. Without a key the chat and written-answer grading are
off and the bell uses its fixed lines; everything else works.

The prompts and token budgets were tuned on `gpt-oss-120b`, a reasoning model like GPT-5, through an
OpenAI-compatible endpoint. For GPT-5 we checked against a stand-in endpoint that LiteLLM 1.111.0 sends what GPT-5
accepts: `max_completion_tokens` in place of `max_tokens`, no `temperature` (GPT-5 takes only its default, and
LiteLLM drops ours), JSON replies, tool calls and streaming. Because GPT-5 can't be run at temperature 0, a written
answer that decides mastery is marked twice and a point counts only when both markings give it, each with a quote
that code finds in the answer.

**Develop with hot reload:**

```bash
make install   # pnpm install + uv sync
make dev       # Postgres, Redis, Adminer, LiveKit and the grader in Docker; web on :5173 and api on :8080
```

`make web` or `make api` starts just one; `make seed` empties the dev database and loads the seed again. Don't run
`make dev` while the full Docker stack is up: both use ports 5173 and 8080.

**Tests:** `cd apps/api && uv run pytest` for the api; `cd apps/web && pnpm test` and `npx tsc -b` for the web app.

**Load tests:** `cd apps/stress && make up && make load` starts a separate copy of the stack (its own ports, database
and Redis) with a fake model, so a run costs no tokens and doesn't touch your data. k6 then runs page loads at 10 to
200 students at once, chat turns at 5 to 100, change-and-accept, two accept races, the MCP rate limit and two model
outages; `make down` stops it. It needs k6 and takes about 35 minutes; the plan and results are in
`docs/stress-testing/README.md`. On one laptop, 200 students loading pages at once got a p95 of about 10 s and no
errors, and a model that never answers ends a chat turn with an error after `LLM_TIMEOUT_S` (60 s).

**Scaling the api:** each api process keeps a pool of `DB_POOL_SIZE` Postgres connections (30); when all are busy
for `DB_POOL_TIMEOUT_S` (30 s) a request gets a 503 *Kibo is busy*. Processes × pool size must stay under Postgres's
`max_connections` (100).

**Migrations:** `make migration m="add courses"` creates a numbered file in `apps/api/src/api/migrations/versions/`;
the api applies pending migrations when it starts (`make migrate` does it by hand).

### Using the app

Open **http://localhost:5173** (use `localhost`, not `127.0.0.1`: the login cookie is tied to the hostname).

| Role | Email | Password |
| --- | --- | --- |
| Admin | `admin@mycollege.edu` (from `.env`: `SEED_ADMIN_*`) | `admin12345` |
| Students | the 212 in `data/seed/public/users.csv`, e.g. `nikhil.kulkarni@mycollege.edu` | `student123` |

All 212 seed students are synthetic B.Tech Chemical students with full academic records. The first 20 have six
weeks of use behind them: a goal, a roadmap, checks and their mastery, buddy conversations and memory, calendar
items, and five Study Circles with posts and video calls. Good starting points are
`nikhil.kulkarni@mycollege.edu` (AI-ML), `tanvi.deshpande@mycollege.edu` (placements DSA),
`harsh.agarwal@mycollege.edu` (finance) and `kavya.reddy@mycollege.edu` (chemical design). `ayesha.siddiqui`
joined three days ago and shows a newcomer; most of the others have not onboarded yet, so their first login opens
onboarding.

### Admin and data control

- **Admin page:** http://localhost:5173/admin, as the admin above. Add, edit and remove students, their academic
  profile (programme, semester, roll number) and their recorded courses and grades.
- **Admin API:** the same under `/api/admin/` (`/students`, `/students/{id}`, `/students/{id}/courses`,
  `/catalogue`). Every endpoint is documented at http://localhost:8080/docs.
- **Database viewer:** Adminer at http://localhost:8088. Use system *PostgreSQL*, server `db`, user `buddy`,
  password `buddy`, database `buddy`.
- **What an edit does:** nothing derived is stored. Mastery, CGPA, credits, backlogs and the student's state are
  worked out again on every read, so an edit shows on the next page load. The roadmap is never replaced behind the
  student's back. An edit on the admin page builds a new roadmap and puts it in the student's bell as a preview.
  After an edit made straight in the database, Home offers *Update my roadmap*, with the same preview, on the
  student's next visit.
- **Course data:** the catalogue, academic rules and calendar are files in `data/knowledge_base/`, read when the api starts.
  Edit them and run `docker compose restart api`; for a changed question bank, restart `grader-api` and
  `grader-coordinator` too.

### Kibo in your assistant (MCP)

A student can connect an AI assistant on their own computer (any MCP client) to Kibo. On **Profile → Connected
assistants**, choose *Connect an assistant*: it makes a token and shows the config to paste.

```json
{ "mcpServers": { "kibo": { "url": "http://localhost:8080/mcp", "headers": { "Authorization": "Bearer kibo_pat_…" } } } }
```

The assistant gets My Buddy's read tools (roadmap, mastery, courses, calendar, record). With *may suggest changes*
it also gets the change tools, which only make a preview card: it lands in the bell and nothing changes until the
student accepts it. The endpoint makes no outbound call and calls no model; the api stays on `127.0.0.1`, so web
assistants can't reach it. Design and limits: `docs/mcp/README.md`.

### Seeing adaptation

The same student's roadmap after a strong and after a weak result:

1. Log in as `nikhil.kulkarni@mycollege.edu` (AI-ML, with a roadmap). On **Mastery**, pick a topic still ahead on
   the roadmap and choose *Take a check*.
2. Answer well: the multiple-choice questions right and the written answer at half its marks or more. The topic
   becomes mastered, and **Home** offers *Update my roadmap*: a preview that skips the topic's remaining modules
   and brings the finish date forward, with a reason on every change.
3. Reset (`docker compose down -v && docker compose up`), log in again, take the same check and answer badly. The
   topic is marked weak and keeps all its modules. A review of what it builds on is added unless that is already
   ahead in the plan; when nothing changes, Home offers no update.

Scores can also be set as admin: change a course grade on `/admin` and the student's bell shows the update preview.
Accept a preview and **My Journey** lists the new plan version with the reason it changed. Recorded scenarios
run on the roadmap engine (strong vs weak mid-semester quiz, hours cut, exam weeks, a fast and a struggling learner,
a rejected recommendation, a goal change, impossible requests) are in
`docs/personalisation/tradeoffs_and_adaptation.md`.

## Where the data lives

| Data | Where |
| --- | --- |
| Accounts, student profiles, course records | Postgres (`users`, `students`, `student_courses`), seeded from `data/seed/public/`. CGPA, credits and backlogs are worked out on every read, never stored. |
| Seed data | Plain CSV, JSON and JSONL under `data/`, loaded at startup: students and their records in `data/seed/public/`, the buddy's memory in `data/seed/memory/`, the knowledge base in `data/knowledge_base/` |
| Course catalogue and academic rules | `data/knowledge_base/`: `courses.csv`, `course_topics.csv`, `course_links.json` (prerequisites), `rules.json` (grades, programme rules), `minors.json`, `open_electives.json`, `calendar.json`, `timetable.json`, `policy.json`; read by the api at startup |
| Skill graph, goals and learning resources | `data/knowledge_base/domains/<domain>/`: skills, topics, modules, prerequisites, tracks, goals and `resources.csv`. Built offline by `goals-to-modules/` and converted by `apps/api/scripts/skill_graph_to_seed.py` and `goals_to_seed.py` |
| Sources of collected data | `data/sources.csv`: every source with its URL, an `as_of` date (and whether it is the day the source was collected, checked or recorded), its licence and the publisher's page that states the licence |
| Guidance goals | `data/knowledge_base/guidance/`: UPSC, startup, MS abroad / PhD and MBA / CAT as skill-area checklists with linked resources and outside milestones; no roadmap or mastery |
| Question bank | `data/knowledge_base/questions/*.jsonl`, loaded into the `questions` table and unpacked by the grader |
| Assistant tokens (MCP) | Postgres `mcp_tokens`: a SHA-256 hash of each token, its scope (read, or may suggest changes) and when it was last used; never the token itself |
| Settings | Postgres `learner_settings`: goal, tracks, target date, weekday minutes, breaks, tests, courses, electives |
| Evidence | Postgres `attempts` (every answer and submission) and `learner_events` (append-only), recomputed into mastery on every read |
| Roadmaps | Postgres `plans`: every accepted version with its reason and change list |
| Chat and memory | Postgres `chat_sessions`, `chat_messages`, `proposals`; long-term memory in the `memory` schema |
| Login sessions, quizzes in progress | Redis, 7 days and 1 day; in the browser only the HttpOnly `lb_session` cookie |
| Practical submissions | The grader's own Redis and job volume, kept 24 hours |
