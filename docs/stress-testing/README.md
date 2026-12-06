# Stress testing: plan

**Status: partly built (6 Dec 2026).** The code is in `apps/stress/` (how to run it: its README). S0, L1--L4, M1,
F2, F3, R1 and R2 are built and were run; the results are in the last section. L5--L8, G1, F1, F4--F6, R3--R5, E1,
E2 and B1 are not built yet.

## Why

Section XX of the end-term report (Engineering Quality, `docs/final-report/main.tex`) argues from the design and the
unit tests: streaming replies, a stateless api, row and advisory locks, the app working with the model off. None of
it is measured. This plan measures it, on purpose and on one laptop, so the report can say "at N students at once,
95% of turns finished in X ms" and "two accepts at the same moment never both apply", and so we find the limits
before a judge does.

## Ground rules

- **Never against the dev database or the deployed server.** Everything runs on a throwaway stack (a separate
  compose project on other ports) that is wiped afterwards. The api's tests already use throwaway servers the same
  way (`apps/api/tests/conftest.py`).
- **No real model and no tokens.** A fake, OpenAI-compatible model server stands in for the provider, so a run is
  free, repeatable and measures our code, not the provider. The provider's own speed is a setting of the fake
  (a fixed delay), never part of what we report as ours.
- **Laptop numbers, stated as such.** Every result records the machine, the commit and the settings. The report
  says "measured on one laptop", never "in production".
- **Load in k6, correctness in Python.** k6 drives HTTP load and gives percentiles. Checks that need to look in the
  database afterwards (did both accepts apply?) are short Python scripts, because k6 cannot query Postgres.
- **No Grafana.** k6's own summary (`--summary-export`) and its built-in HTML report (`K6_WEB_DASHBOARD=true`) are
  enough; charts for the report are drawn from the JSON summaries in the report's own TikZ style.

## What the code already tells us

These are the things most likely to set the limits. Each one is a hypothesis the tests confirm or rule out.

| # | What | Where | Why it matters |
| --- | --- | --- | --- |
| H1 | The api image runs **one** uvicorn process (`CMD ... uvicorn api.main:app`), with no `--workers` | `apps/api/Dockerfile` | Section XX says the api "runs as several processes". Either we test with several and say how they were started, or the sentence changes |
| H2 | Every request opens a **new Postgres connection**; there is no pool | `api/db.py`, `connect()` | Connection set-up on every request adds latency, and Postgres allows 100 connections by default, so many requests at once can fail with "too many connections" |
| H3 | Most routes are plain `def`, so FastAPI runs them in its thread pool (40 threads by default per process) | `api/routes/*` | About 40 requests at a time per process; the rest wait in a queue |
| H4 | A chat turn runs in its own thread and **holds one database connection for the whole turn**, model wait included | `api/chat.py`, `turn()` | With a slow model, open chats use up connections. The likeliest first failure under chat load |
| H5 | Consolidation starts a daemon thread per finished conversation | `api/chat.py`, `consolidate_async` | A burst of "New conversation" taps starts many threads and model calls at once |
| H6 | The bell's round runs over every active student under one advisory lock, every 15 minutes | `api/proactive.py`, `run_round` | Its duration with 212 students must stay well under 15 minutes |
| H7 | The MCP server allows 60 calls a minute per token, counted in Redis per minute window | `api/mcp_server.py`, `over_rate` | The 61st call must get 429 with `Retry-After` |

## The stack under test

- **Compose project `kibo-stress`**, from the repo's `docker-compose.yml` plus an override file in `apps/stress/`:
  its own Postgres and Redis volumes, the api on `127.0.0.1:18080`, the grader and executors as normal, no web,
  no LiveKit, `BUDDY_LOOP=false` (the bell is tested on its own, in B1). Postgres gets `max_connections` and
  `shared_buffers` written down in the result, since H2 depends on them.
- **The fake model** (`apps/stress/fakellm/`): a small Python server with `/v1/chat/completions`, streaming and
  not, that the api reaches through `LLM_API_BASE=http://fakellm:9000/v1`, `LLM_MODEL=fake`, `LLM_API_KEY=x`
  (LiteLLM calls it `openai/fake`). It reads the request and answers in the shape the app expects:
  - a buddy turn that mentions hours gets a `set_hours` tool call first, then a short streamed reply after the
    tool result; any other turn gets a short streamed reply;
  - a JSON-mode call (feelings check, consolidation, profile, marking) gets a small valid JSON object;
  - knobs per run, from env or a header: `DELAY_MS` before the first token, `TOKENS_PER_S`, and a failure mode
    (`none`, `refuse` = connection refused, `timeout` = never answers, `bad_json`, `cut_off` = `finish_reason:
    length`, `http_500`).
- **Users:** the 212 seeded students, password from `SEED_STUDENT_PASSWORD`. Each k6 virtual user logs in once in
  `setup()` / its first iteration and keeps its `lb_session` cookie. A login storm is its own test (L6), not a side
  effect of every test.
- **Reset between runs:** `make -C apps/stress reset` wipes the stack's volumes and reseeds, so every run starts
  from the same data.

## The tests

Each test has an id that the scripts, the result files and the report use.

### Load (k6)

| Id | Test | Shape | Measures | Pass |
| --- | --- | --- | --- | --- |
| S0 | Smoke | 1 user, 1 minute, every scenario below once | Everything answers 2xx with the right shape | 0 errors |
| L1 | Page loads | Ramp 10 → 50 → 100 → 200 users; each loads Today, the plan, the dashboard, the chat history, as the web app does on open | p50/p95/p99 per endpoint, requests per second, error rate | p95 < 300 ms at 50 users; errors < 0.1% |
| L2 | Chat turns, instant model | Ramp 5 → 20 → 50 → 100 users sending a message every 10–20 s; fake model `DELAY_MS=0` | Time to first event (`timings.waiting`), time to `done`, our own overhead per turn | p95 to first event < 500 ms at 20 users; every stream ends in `done` |
| L3 | Chat turns, realistic model | As L2 with `DELAY_MS=1500`, `TOKENS_PER_S=60` | Same, plus database connections in use (H4) | No "too many connections"; the page-load latency of L1, run alongside, rises < 2× |
| L4 | Tool turn to accept | Each user: a message that makes `set_hours`, wait for `proposal`, accept it, load the plan | Whole flow time; proposals accepted vs stale | Every accept is `accepted` or a clear `stale`; no 500 |
| L5 | Mixed day | 70% page loads, 15% practice (quiz start + MCQ answers), 10% chat, 5% plan changes; 100 users, 15 minutes | The headline numbers for the report | Same as L1 and L2 |
| L6 | Login storm | 200 logins in 10 s | Login p95 (password hashing is meant to be slow) | No errors; p95 written down, not judged |
| L7 | Soak | L5 at 50 users for 60 minutes | Memory of the api process, open connections, thread count, latency drift | No growth trend; p95 in the last 10 minutes within 20% of the first 10 |
| L8 | Spike | 10 users, jump to 200 for 60 s, back to 10 | Errors during the spike, time to recover | Back to baseline p95 within 60 s |
| M1 | MCP rate limit | One token, 80 calls in 30 s | Status codes | Calls 1–60 succeed, 61–80 get 429 with `Retry-After: 60` |
| G1 | Grader queue | 5 → 20 practical submissions at once (`POST /api/me/questions/{qid}/submit`, then poll the attempt) for the C++ and Python executors | Time to graded, jobs per minute, failures | No lost job; every attempt ends `graded` or `failed` with a reason |

L1, L2 and L5 run twice: with the image as it is (one process, H1) and with `--workers 4`, so the report can state
both.

### Correctness under concurrency (Python)

| Id | Test | How | Pass |
| --- | --- | --- | --- |
| R1 | Two accepts at once | Make one proposal; fire 50 `POST /api/me/proposals/{id}` `{accept: true}` at the same moment from 50 threads; then read `plans` | Exactly one new plan version; the other 49 get the same result or 409; the plan fingerprint matches a fresh build |
| R2 | Accept vs another change | Make two proposals from the same plan version; accept both at the same moment | One applies; the other turns `stale`; never both |
| R3 | Memory writes at once | For one student, finish 5 conversations at once (`POST /api/me/chat/new` after a turn in each) so 5 consolidations race | Every commit lands whole or stops with "Memory changed while preparing this update"; no fact lost or duplicated; `memory.events` has one row per applied commit |
| R4 | Accept while the student answers | One thread accepts a plan change while another submits check answers that change mastery | Either order gives a plan that passes the verifier; no 500 |
| R5 | Bell round twice | Start `run_round()` in two processes at once | Only one runs (the other returns 0); no student gets two notifications |

Each script exits non-zero on a failed check and writes its result as JSON.

### The engine and the bell without HTTP (Python)

| Id | Test | How | Pass |
| --- | --- | --- | --- |
| E1 | Plan build time | `build_plan` + verify for every seeded student, 5 times each, in one process | p50/p95/max written down; all verify clean |
| E2 | Rebuild after a change | For each student, apply each change kind once (hours, deadline, add a test, skip) and rebuild | Same, per change kind |
| B1 | Bell round | `run_round()` once over all 212 students with the fake model | Duration well under 15 minutes; notifications within the per-day caps |

### The model off or failing (k6 + checks)

| Id | Fake model mode | Expected, from the code | Pass |
| --- | --- | --- | --- |
| F1 | No `LLM_MODEL` | `POST /api/me/chat` → 503; plans, practice, MCQ, hands-on grading work | L1 and an MCQ quiz pass unchanged |
| F2 | `refuse` | The stream ends with `error`: "…Your roadmap is unaffected; try again." | No 500; no plan change; the user message is kept |
| F3 | `timeout` | The turn ends after `LLM_TIMEOUT_S` with the same error | The api stays responsive for others meanwhile (L1 p95 < 2× baseline) |
| F4 | `bad_json` | Written marking shows a visible error; consolidation retries once, then skips and the transcript stays unread | Nothing written to `memory.*` |
| F5 | `cut_off` | The reply is retried once with twice the room | One retry in the fake's log |
| F6 | `http_500` on 30% of calls | Calls made through `llm.litellm_kwargs()` retry twice (`num_retries=2`); the chat stream and memory calls do not set it, so a failed turn shows the error of F2 | Write down the error rate users see per call kind; decide whether the chat should retry too |

## Layout of `apps/stress/`

```text
apps/stress/
├── README.md                 how to run it; links back here
├── Makefile                  up, reset, down, smoke, load, races, engine, outage, report
├── compose.stress.yml        the override: project name, ports, fake model, loop off
├── fakellm/                  the fake OpenAI-compatible model (Python, one file + Dockerfile)
├── k6/
│   ├── lib/                  login and cookie, SSE parsing, the seeded user list, shared thresholds
│   └── scenarios/            s0_smoke.js, l1_pages.js, l2_chat.js, l4_accept.js, l5_mixed.js, l6_login.js,
│                             l7_soak.js, l8_spike.js, m1_mcp.js, g1_grader.js, f_outage.js
├── races/                    r1_double_accept.py … r5_bell_twice.py (uv run, httpx + psycopg)
├── engine/                   e1_build_time.py, e2_rebuild.py, b1_bell_round.py (import the api package)
├── collect.py                reads every summary JSON into results/summary.csv and the report's figure data
└── results/                  <date>-<commit>/ per run: k6 summaries, race results, machine info (raw HTML reports git-ignored)
```

`make -C apps/stress load` runs S0 then L1–L5; the soak, spike and grader tests run only by name, since they take
long or need the executors.

## SSE in k6

k6's `http.post` waits for the whole response, so for a chat turn it gives time to first byte
(`res.timings.waiting`, which is the first event) and total time, and the body holds every event to check in
order (`text`…, `proposal`?, `done`). That is all L2–L4 need. If we later want the time between tokens, the
`xk6-sse` extension can replace it; not needed for the report.

## What goes into the report

A short "Measured under load" table at the end of Section XX, one row per claim it backs:

| Claim in Section XX | Test | Number to report |
| --- | --- | --- |
| Replies stream; each turn on its own thread | L2, L3 | p95 to first event at 20 and 50 users |
| Stateless api, several processes | L1, L5 (1 vs 4 workers) | requests per second and p95 at 100 users |
| Plan rebuild is in-memory code | E1, E2 | p95 build + verify, ms |
| Plan accepts take a row lock | R1, R2 | 50 racing accepts → 1 plan version |
| Memory writes take a per-student lock | R3 | 5 racing consolidations → no lost fact |
| The app keeps working without the model | F1–F3 | page and quiz p95 unchanged with the model off |
| MCP limited to 60 calls a minute | M1 | the 61st call refused |

Plus, if space allows, one small chart: p95 latency against users at once, for page loads and chat turns. Any
sentence in Section XX a result contradicts (H1 first) is changed to match the measurement.

## Order of work

1. Compose override, fake model, `reset`; S0 passes. (half a day)
2. L1, L2, L4 and R1, R2: the headline numbers. (half a day)
3. F1–F3 and M1. (2 hours)
4. E1, B1 and R3. (2 hours)
5. L5 with 1 and 4 workers; `collect.py`; the table in Section XX. (2 hours)
6. Only if there is time: L7, L8, G1, F4–F6, R4, R5.

Steps 1–5 are enough for the report. Any fix the tests show is needed (most likely a connection pool for H2, or
releasing the connection during the model wait for H4) is a separate change with its own before-and-after run.

## As built so far: first results (6 Dec 2026)

Run on an Apple M3 MacBook (8 cores, 16 GB; Docker with 8 cores and 8 GB), commit `ee029fe`, Postgres
`max_connections` 100, the api image as shipped (one uvicorn process) unless the row says 4. Other projects' containers
were running on the same machine. Every level ran for 45--60 s after a 15 s ramp, warmed up first.

| Test | Students at once | Requests/s | Median | p95 | Errors / result |
| --- | --- | --- | --- | --- | --- |
| L1 page loads, 1 process | 10 | 21 | 152 ms | 624 ms | 0% |
| | 50 | 40 | 2.80 s | 5.34 s | 31% |
| | 100 | 37 | 6.25 s | 14.4 s | 38% |
| | 200 | 34 | 15.5 s | 28.8 s | 33% |
| L1 page loads, 4 processes | 10 | 25 | 31 ms | 75 ms | 0% |
| | 50 | 81 | 279 ms | 2.35 s | 6% |
| | 100 | 130 | 650 ms | 2.80 s | 42% |
| | 200 | 55 | 7.06 s | 19.3 s | 57% |
| L2 chat turn, instant model (our own time) | 5 / 20 / 50 / 100 | | 134 / 134 / 122 / 167 ms | 478 / 720 / 438 ms / 5.16 s | 0% |
| L3 chat turn, realistic model (~2.2 s of it the model's) | 5 / 20 / 50 / 100 | | 2.44 / 2.41 / 2.39 / 2.44 s | 2.59 / 2.44 / 2.50 / 4.56 s | 0% |
| L4 change of hours → preview → accept → roadmap | 1 | | 372 ms | 1.21 s | 0 errors |
| | 20 | | 3.06 s | 7.90 s | 0 errors |
| M1 MCP, 80 calls in a minute | 1 token | | | | 60 served, 20 refused with 429 and `Retry-After: 60`: **pass** |
| R1 one proposal, 50 accepts at once (5 rounds) | | | | | each round 1 accepted, 49 refused (409), 1 new plan version: **pass** |
| R2 two proposals on one version, accepted at once (10 rounds) | | | | | each round 1 accepted, 1 stale, 1 new plan version: **pass** |
| F2 model refuses connections | 5 chatting + 10 loading pages | | turn 5.2 s | 10.2 s | 38 of 38 turns end with "Your roadmap is unaffected; try again"; pages 0 errors: **pass** |
| F3 model never answers | 5 + 10 | | | | **fail**: no turn ended within k6's 180 s limit (below) |

What the numbers say, against the hypotheses:

- **H2 (no connection pool) is the first limit.** From 50 students loading pages at once, Postgres refuses
  connections ("sorry, too many clients already"): 13,147 times in the first L1 run, 5,931 with 4 processes. A
  connection pool in `api/db.py` (with a limit below `max_connections`, divided by the processes) is the fix to try
  first.
- **H1 (one process) is the second.** One process tops out near 40 requests a second for page loads, because the
  routes are Python and run under one interpreter lock. Four processes give a 75 ms p95 at 10 students (624 ms
  with one) and about three times the requests a second, until the connection limit is reached. Section XX's
  "runs as several processes" is true only if the deployment starts more than one; the image starts one.
- **Our own overhead on a chat turn is small.** With an instant model a turn takes a median 120--170 ms at up to 100
  students; with a realistic model the turn is the model's time plus about 0.2 s up to 50 students at once.
- **Plan changes cost CPU.** One change-and-accept flow is a median 372 ms alone and 3 s with 20 students at once
  on one process (building, checking and diffing the plan twice).
- **The locks hold.** 50 simultaneous accepts of one proposal and 20 pairs of competing proposals never produced a
  second plan version or a 500.
- **A failing model doesn't hurt others.** With the model refusing, page loads kept a 2.9 s p95 against 2.6 s with
  a healthy model in the same mix.
- **A hanging model is not bounded (new finding).** Every call made through `api/memory/llm.py` (the chat stream,
  the feelings check, consolidation, the profile, the bell, interview hints and reading, call summaries) is sent
  without a timeout; `LLM_TIMEOUT_S` reaches only the calls built with `llm.litellm_kwargs()`. So a provider that
  accepts the connection and never answers holds the turn, its thread and its database connection until the model
  library's own default. Passing `timeout=` in `_base_kwargs` would bound it.

Test problems found and fixed on the way: k6 clears cookies after each iteration (`noCookiesReset`), a 5 s pause
races uvicorn's 5 s keep-alive, the first requests after a restart are slow (warm-up), and an `impossible` preview
(the change can't meet the goal) is a correct answer, not an error.

## The fixes (6 Dec 2026)

- **Connection pool** (`api/db.py`, `psycopg-pool`): one pool per api process, `DB_POOL_SIZE` connections (30 by
  default; 20 each with 4 processes), `DB_POOL_TIMEOUT_S` (30 s) to wait for one, then a 503 "Kibo is busy"
  (`api/main.py`). Before a connection goes back, `RESET ALL`, `UNLISTEN *` and `pg_advisory_unlock_all()` undo what
  the last request set for its session (an admin's `kibo.source`, the listener, the bell's lock).
- **A stall the pool exposed.** With the pool in place, 50 students at once stalled the api: p95 60 s, 14 requests a
  second. Postgres showed all 30 connections idle, held by requests that had run the login check and were waiting
  for a thread to run their route, while all 40 threads of FastAPI's shared pool were taken by requests waiting for
  a connection. `get_db` is now an async dependency that takes and returns connections on thread limits of its own,
  so a request waiting for a connection holds no thread. After it: 78 requests a second, p95 2.1 s, no errors at 50.
- **Model timeout** (`api/memory/llm.py`, `api/llm.py`): every call through the memory layer now passes
  `LLM_TIMEOUT_S` (60 s). The timeout alone wasn't enough: one turn against a hung provider still took 363 s, because
  the provider's client retried each call twice and `stream_turn` retried once more (6 x 60 s). These calls now pass
  `max_retries=0`, and our own single retry skips a timed-out call: the turn ends after 61 s with the usual error.
- **Releasing a request's connection when the route returns** (`Db` with `scope="function"`). A `yield` dependency
  normally lasts until the response is sent, so a streamed chat turn held its request's connection for the model's
  whole reply on top of the turn's own: with a realistic model, 100 students chatting ran the pool dry (6% errors,
  p95 65 s). After it: no errors, p95 6.3 s.

All 830 api test cases pass with the changes. The rerun's numbers are in Table VIII of the end-term report
(`docs/final-report/main.tex`, `tab:load`).
