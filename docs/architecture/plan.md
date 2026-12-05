# Prototype plan: onboarding → gap assessment → roadmap → practice → mastery → chat

Scope: wire `data/bank`, the roadmap engine (`api.roadmap`), the practical grader (`apps/grader` + `apps/executor`)
and chat memory (`api.memory`) into `apps/api` + `apps/web`.

Decisions already taken with the team: goal is picked from cards (no LLM in onboarding); all four grader
engines run in compose.

**Status (2026-11-27):** ✅ done and checked · 🟡 built, but partly done or not fully tested · ⬜ not done.

## 1. Architecture in one picture ✅

```
web (React) ──► api (FastAPI) ──┬── Postgres: users, profiles, learner settings, events, plans, attempts, proposals
                                ├── api.roadmap (pure functions): build_plan / replan / verify / fit_options
                                ├── bank (read-only files): index.json, MCQ question+answer yaml
                                ├── api.memory: per-student memory, LiteLLM chat loop
                                └── HTTP ──► grader-api ──► coordinator + executor-{cpp,dwsim,freecad,openfoam}
```

What the LLM does and what it doesn't (the brief asks us to justify this):

| Deterministic | LLM (LiteLLM, env-configured) |
|---|---|
| Roadmap building, fit check, replan, compress, verify (`api.roadmap`) | Chat replies and explanations of plan/mastery |
| MCQ grading (bank `answer.yaml`), practical grading (`apps/grader`) | Turning a chat request into a tool call that *proposes* a change |
| Mastery (BKT per topic), goal gap (F-065), credit/rule checks | Memory consolidation (`api.memory`) |
| Applying a change (only after the student accepts the exact preview) | Optional grader feedback text |

The LLM never writes the plan and never applies a change by itself (strategy principle 6, handoff F-078).

## 2. Data model (new Alembic migrations, 0007+) ✅

| Table | Purpose |
|---|---|
| `users.onboarded_at` (new column) | Null ⇒ student is sent to `/onboarding` on login |
| `learner_settings` | One row per student: `goal_variant_id`, `hard_date`, `mode` (full/compress), `include_semester` (bool), `weekday_minutes int[7]` (Mon–Sun), `breaks jsonb` (date ranges), `extra_tasks jsonb`, `onboarding_draft jsonb` |
| `learner_events` | Append-only engine events (`score`, `finished`, `started`, `claim`) + `at`, `source`. Engine state is recomputed from these, like CGPA is today |
| `plans` | Versioned roadmaps: `version`, `plan jsonb`, `fingerprint`, `reason`, `created_at`. Latest accepted = current |
| `attempts` | Every answer: `question_id`, `kind` (mcq/practical), `topic_id`, `correct`/`score`, `grader_token`, `response_ms`, `context` (diagnostic/practice/checkpoint) |
| `proposals` | Chat-proposed changes: `base_plan_version`, `change jsonb`, `preview_plan jsonb`, `hash`, `status` (pending/accepted/rejected/stale) |

✅ All in `0007_create_learning.py`, plus `chat_sessions`, `chat_messages`, `elective_choices`, `self_rating` and a
demo `clock_offset_days`.

Topic mastery is **derived on read** from `attempts` + grades (same approach as CGPA), not stored.

The profile the engine needs is assembled from Postgres (`students` + `student_courses` + `learner_settings`)
in one function `engine_profile(user_id)`. Admin edits to grades therefore change the next plan straight away
(the brief's "edits trigger re-processing").

## 3. Engine changes (`api.roadmap`) ✅

Small, tested additions. Each keeps `verify` in step.

1. ✅ **Per-weekday minutes.** `hours.weekday_minutes: [mon..sun]` in `daycap.py`. When it's absent, fall back to
   `teaching_day_minutes`/`free_day_minutes`. Exam and recess rules still decide the semester/goal split.
2. ✅ **Breaks.** `profile.breaks: [{from, to}]` sets those days to 0 minutes.
3. ✅ **College courses on/off.** `profile.include_semester: false` makes the semester share 0 (all minutes go to the goal).
4. ✅ **Extra tasks.** `profile.extra_tasks: [{id, topic_id, title, minutes, after_module?}]` are placed as goal work.
   "Add more tests" in chat uses this. Time is respected and `verify` checks it.
5. ✅ **Calendar / clock.** The calendar covers 2025-26 only, and today is 2026-11-27. The API passes
   `APP_TODAY` (env, default `2025-08-04`) to the engine as "today" for the demo. Without the 2026-27
   calendar there is no correct alternative. Confirmed.

The engine is `api.roadmap`, with its knowledge base in `data/knowledge_base/`.
`load_kb` runs once at startup.

Engine tests: 117 pass. One already failed before these changes: `test_seed_catalogue_matches_the_published_credit_totals`,
because of space-padded CSV headers.

## 4. Question bank in the API ✅

- ✅ Mount `data/bank/questions` read-only into the api and grader.
- ✅ At startup, load `index.json` and every MCQ's `question.yaml`/`answer.yaml` into memory, keyed by topic.
  Answers never leave the server.
- ✅ **DSA gap:** the 8 `dsa.*` engine topics have no generated questions. The CSES set in `data/bank/dsa`
  used its own topic names. Fix: map them (`graphs→dsa.graphs`, `dynamic-programming→dsa.dynamic_programming`, …)
  and add them as C++ challenges.
  Optionally write about 10 DSA MCQs per topic so the diagnostic can cover DSA without coding.
  Done: 131 CSES problems exported as C++ challenges, plus 64 DSA MCQs (8 per topic).
- 🟡 Practicals (cpp/dwsim/freecad/cfd) go to the grader. The same bank folder is its `CHALLENGES_DIR`.
  The grader refuses to start if any `challenge.yaml` is invalid, so a broken file shows on the next start.
  All 411 practicals load, but there is no CI check yet.

## 5. Onboarding (first login only, students) ✅

`RequireAuth` sends a student with `onboarded_at = null` to `/onboarding`. Answers are saved to
`onboarding_draft` after each step, so a refresh resumes where the student left off.

| Step | What the student sees | Feeds |
|---|---|---|
| 1. Your record | Programme, semester, CGPA and backlogs (read-only, from what the admin entered). "Something wrong? Tell your admin." | context |
| 2. Goal | 3 cards: Entry-level SDE, Backend SDE, Chemical core graduate trainee, each showing its MUST skills | `goal_variant_id` |
| 3. College courses | "Plan this semester's courses into my roadmap?" Yes/No, with the term's courses and credits listed | `include_semester` |
| 4. Weekly time | 7 sliders, Mon–Sun (prefill 3 h weekdays, 5 h weekend), live weekly total | `weekday_minutes` |
| 5. Target date | See below | `hard_date`, `mode` |
| 6. Self-rating (optional) | Per goal skill: "new / some / confident". Weak evidence: it only picks where the diagnostic starts (strategy tier 3) | diagnostic start |
| 7. Gap assessment | Adaptive MCQ diagnostic, see §6 | `score` events |
| 8. Your gap + roadmap | Per-skill gap and the first week of the plan. "Start" sets `onboarded_at` | plan v1 |

**How the target date is asked.** It uses what the engine already returns. The student picks a date, or a
preset (end of this semester / end of next semester / end of degree). The API runs `build_plan(mode=full)` and
`fit_options`, and the screen shows one of:
- **Fits**: "Finishes on 3 Dec, 265 h spare before your date."
- **Doesn't fit**: "Short by 83 h. Choose one: add 150 min/day · move the date to 7 Dec · keep the date and
  trim optional topics (compress: 23 SHOULD/COULD modules shortened or dropped, all MUST modules kept)."
  The choice sets `mode` or updates the hours/date.

Step 5 runs before the diagnostic, so it uses grade evidence only. After step 7 the plan is rebuilt with the
scores. If the scores change whether it fits, step 8 says so.

✅ All 8 steps built and clicked through in a browser. A refresh resumes the onboarding.

## 6. Gap assessment (diagnostic) ✅

- **Scope:** topics of the goal's skills, at or below the required level, not already shown by a grade.
- **Adaptive per skill:** start at the topic matching the self-rating, using topic `order`/`level`. 2–3 MCQs
  per topic, BKT update per answer (F-005: p0 = .20, slip .10, guess .20, learn .10). Move up a topic on
  READY-ish (p ≥ .8), stop the skill on LOW at that level (p < .4). Hard cap of about 20–25 questions in all,
  aiming for about 10 minutes. Answers faster than 2 s are ignored, per F-005.
- **Output:** one `score` event per tested topic: `{topic_id, level, score = correct share, source: "diagnostic"}`.
  The engine then skips proven topics (≥ .8) and inserts prerequisite reviews for weak ones (< .5). This is
  existing engine behaviour.
- The MCQ statements contain numbers and code, so they're rendered as markdown.

✅ Built as planned. One difference: each skill is tested from its first topic and stops at the first weak one, and
"new" skips the skill. Up to 24 questions; topics already shown by a grade are skipped.

**Replaced on 29 November 2026** (see `docs/personalisation/README.md`). The check now adapts by topic: each skill
starts at the topic the student's rating points to, three correct of three is a pass, a pass moves deeper and a miss
moves back, and the skills take turns. No rating skips a skill. Every answer is saved as an attempt, and the engine
reads one `answer` event per counted answer (a first attempt, not rushed) in place of a score per topic. A pass makes
the topic provisional: its first module is skipped and the rest stay to confirm it.

## 7. After onboarding: pages ✅

| Route | Content |
|---|---|
| ✅ `/` Today | Today's entries from the current plan (semester blocks, goal modules, tests), "mark done" with time spent → `finished` event; plan status (fits / at risk), banner when work is missed with **Shift** / **Compress** from `replan` |
| ✅ `/roadmap` | The existing island map (at `/roadmap/map`) (`pages/recommended-plan`), fed by `GET /api/me/plan` instead of the static JSON; plus a calendar/day list and the version history with each version's `changes` ("why it changed") |
| ✅ `/practice/:topic` | MCQ sets (graded in API, explanation shown after answering) and practicals: statement, starter files, upload → the grader → polled result with per-test verdicts / criteria. Each graded attempt becomes a `score` event at the topic's level |
| ✅ `/mastery` | See below |
| ✅ Chat | Drawer available on every student page (see §8) |

**Mastery page** ("what I know vs what my goal needs"), one row per goal skill:
- Required level (goal) vs level shown (engine state), shown as a bar with a target tick.
- Class (MUST/SHOULD/COULD) and the weighted gap G (F-065), banded SMALL / MODERATE / LARGE. Missing evidence
  shows as **UNKNOWN**, not zero.
- Expand a skill to see its topics: BKT p and band (LOW / DEVELOPING / READY), and the evidence with its source
  ("grade B in CH2-03", "diagnostic 2/3", "practical 85%"). This keeps "completed the course" apart from
  "demonstrated the level".
- A "what's left for the goal" list (remaining modules with hours) and a "practise this" link per weak topic.

**Changed on 29 November 2026** (see `docs/personalisation/README.md`). Mastery now has three levels. A topic has one
estimate from its counted answers and one of six states, each shown with its reason. A skill has four rules (coverage,
prerequisites, retention, transfer). The goal has its own checks, with timed sets as evidence (`/practice/set/:id`).
A graded attempt no longer becomes a score at the topic's level: one `score` row per sitting is kept for the history.

Also built:
- ✅ Written interview answers, graded by the LLM against their rubric.
- ✅ A "your results change your roadmap" preview on Today.
- ✅ A demo clock that moves one student's date forward.
- ✅ Admin edits to grades rebuild the roadmap.
- ✅ The island map (`/roadmap/map`) follows the live roadmap: done stops in the order they were finished,
  "you are here" on the first unfinished stop, added tests as stops, and "Mark done", "Practise" and "Start the
  test" on each stop. It reloads when the roadmap changes and when the tab comes back into view. Logged-in
  students who open `/recommended-plan` are sent to their own map.
- ✅ C++ editor on C++ tasks (CodeMirror, autosaved in the browser). **Run samples** (Ctrl/⌘+Enter) shows each
  sample's input, expected output and the student's output, and is logged as a `run` attempt that never counts
  as evidence. **Submit** is the full graded run and counts. Uploading a file still works.
- ✅ Semester islands on the map, shown when college courses are in the roadmap. There is one island for this
  term and one marked "next"; you switch with the chips above the title. Each course is a region with a
  self-study stop (progress from blocks marked done) and one optional practice stop per topic it teaches.
  Courses with no mapped topics say so. Exam dates are listed in the header.
- ✅ Semester self-study blocks can be marked Done or undone on Today. They are stored as `course_block`
  events, which never go to the engine (migration 0009).
- ✅ Optional practice suggestions on the islands and on a Today card, ranked by need (BKT), exam proximity and
  staleness, with one more suggestion in the week before an exam. Topics already READY are left out. Each has
  "Start" and "Add to my plan"; the latter is the usual preview card, through `POST /api/me/proposals`.

🟡 The missed-work Shift/Compress banner uses the engine's tested `replan`, but I haven't clicked it through
in the app yet.

## 8. Chat: LiteLLM + long-term memory (`api.memory`) ✅

**Env** (root `.env.example`, also passed to the grader coordinator):
`LLM_MODEL`, `LLM_API_KEY`, `LLM_API_BASE`, named as in the brief. They're mapped onto the memory's
`Settings(base_url=…)`. No model name is hard-coded; the tested model is written in the README.

**Memory:**
- ✅ Memory lives in Postgres, schema `memory` (migration 0011), keyed by `user_id` with a cascade from `users`.
  `api.memory.pg_store.PgStore` is the store; it runs on the request's connection. (It started as one SQLite
  file per student and moved, so it shows in Adminer and is covered by `make reset` and database backups.)
- Settings are built in code from the api's settings.
- The memory holds the soft memory (preferences, decisions, past conversations), consolidated when a chat
  session ends or after 15 min idle (background task).
- The hard facts the brief says must never be lost are injected fresh every turn from Postgres as a
  `<learner_state>` block: goal, hard date, weekly hours, plan status and next 3 items, top gaps, last 5
  evidence events. They never depend on the LLM remembering them.
- Calls are synchronous, so they run in a threadpool. The reply streams to the browser over SSE.

**Tools given to the model.** Read tools run immediately. Write tools only create a **proposal**.

| Tool | Kind | What happens |
|---|---|---|
| ✅ `get_plan`, `get_mastery`, `explain_module(module_id)`, `find_topic`, `list_goals`, `list_electives`, `get_record`, `get_term_courses`, `get_course`, `get_calendar`, `get_progress`, `cgpa_what_if` | read | answers "why this?", "what's next?", "how am I doing?" |
| ✅ `change_goal(variant_id)` | write | rebuild with the new goal |
| ✅ `change_deadline(date, mode?)` | write | rebuild; if it doesn't fit, the preview carries the engine's fit options |
| ✅ `set_hours(weekday_minutes)` | write | rebuild |
| ✅ `add_break(from, to, reason)` | write | rebuild with those days at 0 minutes; shows the finish-date shift |
| 🟡 `add_test(topic_id, count)` | write | adds `extra_tasks`: a checkpoint MCQ quiz only (a practical test isn't built); also `remove_test`, `remove_break` |
| ✅ `set_college_courses(on)` / `choose_elective(slot, course)` | write | rebuild; credit check shown from `rule_checks` |
| ✅ `claim_known(topic_id)` | write | per the strategy, a self-claim triggers a 3-question verification quiz instead of skipping blindly |
| ✅ `replan(option=shift/compress)` | write | uses `replan()` |

**Proposal flow (F-078).** ✅ Tested: break, hours, test, impossible deadline (with alternatives), stale
preview refused, accept from the card in the UI.
1. A write tool builds the candidate plan with the engine and runs `verify`.
2. It stores a `proposal` (hash + `base_plan_version`) and returns a diff summary to the model.
3. The UI renders a **preview card**: what changes, new finish date, anything cut, and why.
4. **Accept** applies it only if the current plan version still equals `base_plan_version`; otherwise the
   proposal is marked stale and rebuilt.
5. 🟡 **Reject** is stored on the proposal, but it isn't written into long-term memory yet.
6. If a request isn't possible (e.g. MUST modules don't fit), the engine's reason and best valid option are
   returned instead, as the brief requires.

**Safety:**
- The system prompt scopes the model to study planning.
- Tool arguments are validated against the KB: an unknown topic, goal or course is rejected.
- Bank answers are never in context.
- LiteLLM uses a timeout and 2 retries. If the LLM is down, the chat shows an error and every other page keeps
  working, because nothing else depends on it.

✅ Memory consolidation checked against the configured model: facts and preferences become notes, and the profile updates.

## 9. Compose and ops 🟡

- 🟡 **Add services:** `grader-api` (published on 127.0.0.1:8090 only, for `make dev`), `grader-coordinator`, `executor-cpp`,
  `executor-dwsim`, `executor-freecad`, `executor-openfoam`, `grader-redis` (its own instance, because the grader
  needs AOF/noeviction and ours is memory-only), volumes `grader-jobs` and `grader-data`, built from `apps/grader` and `apps/executor`.
  The grader has no web container of its own. A C++ submission was graded end to end in compose. The DWSIM, FreeCAD and OpenFOAM
  executors are wired in, but I haven't built or run them here.
- 🟡 **Image budget:** about 1.6 GB grader + about 0.5 GB ours, under the 5 GB cap. Measured: the api image is
  1.38 GB (mostly LiteLLM), web 63 MB, so about 4 GB in total. FreeCAD and OpenFOAM have
  heavy *build* stages (about 3.4 GB conda), so the first build is slow. The README should say so.
- ✅ **API image:** the roadmap engine and chat memory are part of the api source, so the image needs no extra build contexts. The bank is plain files in
  `data/bank/questions`, mounted read-only.
- ✅ **Adminer** service for the "bundled database viewer" requirement.
- ✅ **Reset:** `make reset` runs `docker compose down -v && up`, which reseeds everything from files.
- ✅ **Grader settings:** `RATELIMIT_ENABLED=false`; results expire after 24 h, so the API copies each result into
  `attempts` once it completes.

## 10. Build order

| Phase | Deliverable | Done when | Status |
|---|---|---|---|
| 0 Plumbing | engine + memory in the api, bank loader, LLM env, migrations 0007+ | API starts in compose with the bank loaded | ✅ |
| 1 Engine | weekday minutes, breaks, include_semester, extra_tasks, with tests | `uv run pytest` green, `verify` covers new rules | ✅ 18 new tests (one older failure, see §3) |
| 2 Onboarding | steps 1–6 + plan v1 + fit preview | new student → plan in under 2 min | ✅ |
| 3 Diagnostic | adaptive MCQ + BKT + score events | weak vs strong answers give visibly different plans | ✅ |
| 4 Today + Roadmap | plan API, map fed by API, mark done, missed-work Shift/Compress | 3 missed days → shift/compress offered | 🟡 built; missed-days flow not clicked through |
| 5 Practice | MCQ practice, grader submit/poll, DSA topic map | a C++ and a DWSIM submission graded end to end | 🟡 C++ ✅, DWSIM not run |
| 6 Mastery | mastery page | each skill shows required vs shown with evidence source | ✅ |
| 7 Chat | memory per student, tools, proposal cards | "I have exams 10–15 Dec, pause" → previewed break → accept → new version | ✅ |
| 8 Demo | 2–3 dissimilar goals (SDE, Backend, Chemical core) scripted, README data guide | demo runs from `docker compose up` | 🟡 README ✅; demo script and full 4-executor `up` not done |

## 11. Open items / risks

- ✅ **`APP_TODAY`** (§3.5): the demo runs on the 2025-26 calendar dates unless the 2026-27 calendar gets
  collected. Confirmed; default `2025-08-04`, set in `.env`.
- **Only 3 goal variants.** The brief asks for "2–3 dissimilar goals", and SDE vs chemical core qualifies.
  Higher studies / UPSC would need new variants and modules.
- **Seed data is still marked draft** (modules for the non-DSA topics are placeholders). Fine for the demo, but
  it shouldn't be presented as reviewed.
- ✅ **DSA diagnostic** depends on the CSES topic mapping (§4). Done.
- **Grader C++ sandbox limits** only work on Linux hosts (fine in Docker on amd64).
