# Data control: admin edits that the buddy picks up at once

**Built** (migration `0050_data_control`, `api/reprocess.py`, `api/routes/admin_data.py`, `api/routes/admin_courses.py`,
the admin pages `/admin/students/:id`, `/admin/courses` and `/admin/changes`, and `tests/test_data_control.py`).
Section 8 says where the build differs from the plan below. The end-term guidelines (`docs/reference/endterm-submission-guidelines.pdf`, 1.1 Working Prototype) ask
for:

> **Data control:** an admin page or documented API to view and edit student profiles, scores and course data,
> plus a bundled database viewer (e.g. Adminer). Any edit must trigger re-processing so the buddy reflects it
> immediately.

The next item, **New content**, asks that a course added through the admin page be processed on its own and never
fail silently when it fits no skill. It uses the same pipeline, so it is phase 4 here.

This page covers what we had, what was missing, the design that fills the gap, and the work in phases. Sections 2 to
5 are the plan as written; section 8 is what was built.

## 1. The requirement, split up

| # | Requirement | Where it comes from |
| --- | --- | --- |
| R1 | View and edit **student profiles** | "view and edit student profiles" |
| R2 | View and edit **scores** | "scores" |
| R3 | View and edit **course data** | "course data" |
| R4 | A **database viewer** bundled in compose | "plus a bundled database viewer" |
| R5 | **Every** edit triggers re-processing, whatever path it came through | "Any edit must trigger re-processing" |
| R6 | The buddy (chat, bell, pages, MCP) shows the new data **at once** | "so the buddy reflects it immediately" |
| R7 | An **admin page or a documented API** | "an admin page or documented API" |

R5 says *any* edit, and an edit made in Adminer (R4) is an edit too. So re-processing can't live only in the
admin routes. It has to be triggered from the database itself (see 3.2).

## 2. What we have today

| Area | Built | Gap |
| --- | --- | --- |
| Student account and academic profile | `apps/api/src/api/routes/admin.py`: create, edit, delete a student. Web: `apps/web/src/pages/admin/` | none for the fields it has |
| College course grades (`student_courses`) | Add an attempt, set or clear a grade, remove the latest attempt | none |
| Re-processing after a record edit | `admin._changed` → `_propose_record_update`: older `record_changed` previews go stale, the plan is rebuilt, and when it differs a proposal is stored with a bell card (F-078: the roadmap is not replaced behind the student's back) | runs only when the edit goes through these routes |
| Learner settings (goal, target date, hours, breaks) | Student-side only | admins can't view them |
| **Scores** (`attempts`, `learner_events` of type `score`, `checks`, `assessment_sets`) | Written by the student's own flows | **no admin view, no correction, no void, no way to inject a simulated score** |
| **Course data** (`courses.csv`, `course_topics.csv`, `course_links.json`, `open_electives.json`) | Read from files into `engine.kb()` (an `lru_cache`, loaded once at startup). The `courses` table only mirrors `courses.csv` for foreign keys | **no edit path at all.** Changing a file needs a rebuild and a restart, and the `courses` table and the KB can drift apart |
| Database viewer | Adminer on `:8088` (`docker-compose.yml`) | edits made there trigger nothing |
| Documented API | FastAPI's OpenAPI at `:8080/docs` | the admin routes have no write-up yet |
| What the buddy reads | `chat.state_parts` recomputes the record, mastery and plan on every message. MCP reads are live too | long-term memory notes may still state the old fact (for example "CGPA 7.4") |
| What an open page shows | The bell polls every 60 s (`notification-bell.tsx`, `POLL_MS`) | other pages keep showing old data until the student navigates |

### Caches that hold data across requests

Most of the app works things out on read, so most of the re-processing needed is cache invalidation.

| Cache | File | Lifetime | Holds |
| --- | --- | --- | --- |
| `engine.kb()` | `api/engine.py` | process | skills, topics, modules, **courses, course topics**, calendar, goals |
| `course_insights._links` | `api/course_insights.py` | process | course prerequisites and unlocks (`course_links.json`) |
| `bank.bank()` and the library index | `api/bank.py`, `api/library.py` | process (`bank.reload()`) | the question bank |
| `difficulty._cache` | `api/difficulty.py` | 300 s | measured item difficulty, from attempts |
| `answers._medians` | `api/answers.py` | TTL (`forget_medians()`) | median response time per question, from attempts |
| `circles:skills:{uid}` | Redis, `api/circles.py` | TTL | a student's skills for Study Circles |
| `studio._catalogue`, `opportunities._catalogue` | `api/routes/` | process | seed files, not editable here |

### What re-processing means here

The README's rule is "written once, worked out on read". So re-processing is not one big batch job. It has three
parts:

1. **Worked out on read: nothing to do.** The record (`record.py`), mastery and BKT state (`mastery.py`,
   `roadmap/state.py`), what the chat is sent (`chat.state_parts`), MCP reads.
2. **Caches: drop them.** The table above.
3. **Stored outputs built from the data: redo them.** Pending proposals (now out of date), the rebuilt roadmap
   (offered as a proposal), bell cards, and a note the buddy can quote ("your grade in CH3-02 was corrected").

## 3. Design

### 3.1 The whole picture

```mermaid
flowchart LR
  subgraph IN["Where an edit comes from"]
    AP["Admin pages<br/>/admin/*"]
    API["Admin API<br/>/api/admin/* · OpenAPI"]
    ADM["Adminer :8088<br/>raw SQL edits"]
  end
  subgraph PG["Postgres"]
    T[("watched tables<br/>students · student_courses<br/>attempts · learner_events<br/>learner_settings<br/>courses · course_topics · course_links")]
    TR{{"row triggers<br/>data_change()"}}
    OB[("data_changes<br/>outbox + audit")]
    GEN[("catalogue_meta<br/>generation")]
    T --> TR --> OB
    TR -. "pg_notify('data_changed')" .-> L
  end
  subgraph RP["api · reprocessor"]
    L["listener thread<br/>LISTEN + sweep every 10 s"]
    D["dispatch by entity"]
    J1["student jobs<br/>stale previews · rebuild proposal<br/>bell card · redis keys · data_version"]
    J2["catalogue jobs<br/>validate KB · bump generation<br/>find affected students"]
    L --> D
    D --> J1
    D --> J2
    J2 -- "each affected student" --> J1
  end
  AP --> API --> T
  API -- "same request: process now" --> D
  ADM --> T
  J2 --> GEN
  subgraph OUT["What the student sees"]
    CH["Buddy chat<br/>state_parts each turn"]
    BELL["Bell + proposal"]
    PAGE["Open pages<br/>refetch on data_version"]
    MCP["MCP reads"]
  end
  J1 --> BELL
  J1 --> PAGE
  GEN -. "kb() reloads on next request" .-> CH
  T -. "read live" .-> CH
  T -. "read live" .-> MCP
```

### 3.2 One outbox, filled by triggers

A new table `data_changes` records every change to the data an admin can edit. It is both the **audit trail**
(who changed what, the row before and after) and the **job queue** for re-processing.

```mermaid
erDiagram
  users ||--o{ data_changes : "student_id (nullable)"
  users ||--o{ data_changes : "actor_id (nullable)"
  data_changes {
    bigint id PK
    text entity "student · course_row · attempt · score_event · settings · course · course_topic · course_link"
    text entity_id
    bigint student_id "null for catalogue rows"
    text op "insert · update · delete"
    jsonb before
    jsonb after
    text source "admin_api · adminer · seed · reset"
    bigint actor_id "the admin, when known"
    text reason "optional, from the admin form"
    text status "pending · processing · done · failed · skipped"
    jsonb result "what was redone"
    text error
    timestamptz created_at
    timestamptz processed_at
  }
  catalogue_meta {
    int id PK "always 1"
    bigint generation
    timestamptz changed_at
  }
```

**How a row gets there.** A plpgsql trigger `data_change()` runs `AFTER INSERT OR UPDATE OR DELETE ... FOR EACH ROW` on
the watched tables. It reads three session settings the api sets with `SET LOCAL` in the admin transaction:
`kibo.source`, `kibo.actor_id`, `kibo.reason`. When none are set, the source is `adminer`. The trigger writes the
row and calls `pg_notify('data_changed', id)`.

**What not to record.** Students write `attempts`, `learner_events` and `learner_settings` all day, and those
writes are already handled by their own flows. On these three tables the trigger skips a write unless it is an
`UPDATE` or `DELETE` that the student's own flow didn't make (`kibo.source` is not `student`), or an `INSERT` with
`source = 'admin'`. The student flows set `kibo.source = 'student'` in one place: a `StudentDb` dependency
next to `CurrentStudent` (`api/security.py`). `Db` (`api/db.py`) doesn't know the user today. The seed loader sets `kibo.source = 'seed'`, and those rows are marked
`skipped` at once.

**Why triggers and not only route code.** Rule R5 covers Adminer. Triggers also catch a future route that forgets
to call the reprocessor, and they give one audit trail whatever the entry point.

### 3.3 Two ways in, one reprocessor

```mermaid
stateDiagram-v2
  [*] --> pending: trigger writes the row
  pending --> processing: claimed (FOR UPDATE SKIP LOCKED)
  pending --> skipped: source = seed / no-op update
  processing --> done: every job ran
  processing --> failed: a job raised
  failed --> pending: retry (up to 3, backoff)
  failed --> [*]: shown on /admin/changes
  done --> [*]
  skipped --> [*]
```

- **Admin API path (in the request).** After the write and before it returns, the route calls
  `reprocess.run_pending(db, change_ids)` on the same connection. The admin's response is the student **after**
  re-processing (as `_changed` already does), so the admin page can say "Roadmap update offered to the student".
- **Everything else (in the background).** A listener thread in the api (started in `main.lifespan` beside
  `proactive.start_loop`) `LISTEN`s on `data_changed`. It also sweeps `status = 'pending'` every 10 s, in case a
  notification was lost while the api was down. Rows are claimed with `FOR UPDATE SKIP LOCKED`, so two api
  processes never redo the same change.
- Several changes to one student in one transaction (an Adminer script editing five grades) are **grouped by
  `student_id`**. They lead to one rebuild and one bell card, not five.

### 3.4 What each change redoes

```mermaid
flowchart TB
  C["data_changes row"] --> K{"entity"}
  K -- "student · course_row" --> S1["record changed"]
  K -- "attempt · score_event" --> S2["evidence changed"]
  K -- "settings" --> S3["settings changed"]
  K -- "course · course_topic · course_link" --> CAT["catalogue changed"]

  S2 --> X1["drop difficulty._cache<br/>answers.forget_medians()"]
  S1 & S2 & S3 --> P["per student"]
  X1 --> P

  CAT --> V{"load_kb() with the new rows<br/>passes validation?"}
  V -- "no" --> F["status failed · KBError code<br/>last good KB stays live<br/>shown on /admin/changes"]
  V -- "yes" --> G["catalogue_meta.generation += 1<br/>drop course_insights._links"]
  G --> AFF["affected students:<br/>course in their record or elective choices,<br/>in their current plan,<br/>or a future course of their programme"]
  AFF --> P

  subgraph P["per-student job · reprocess.student(uid, reason)"]
    direction TB
    P1["previews of this kind → stale<br/>tools.supersede + dismiss their bell cards"]
    P2["engine.build → differs from current plan?"]
    P3["store proposal + bell card<br/>family 'record' / 'data'"]
    P4["redis: delete circles:skills:uid"]
    P5["students.data_version += 1"]
    P1 --> P2
    P2 -- "yes" --> P3
    P2 -- "no" --> P4
    P3 --> P4 --> P5
  end
```

The per-student job generalises today's `admin._propose_record_update` into `api/reprocess.py`. It keeps the same
F-078 rule: the roadmap is never replaced without the student's yes. The **buddy** still reflects the edit
**at once**: the record, mastery, the gap, recent scores and every chat answer are worked out on read. Only the
week-by-week plan waits for the student to accept it. Section 6 has this as an open decision.

### 3.5 The buddy reflects it at once

| Surface | How it sees the edit | Delay |
| --- | --- | --- |
| Buddy chat | `state_parts` is rebuilt on every message. Add `recent_admin_changes` (the student's `data_changes` from the last 14 days, as plain lines such as "CH3-02 grade corrected B → A, Dec 6"). The system prompt adds: *`<learner_state>` is current; when memory disagrees, `<learner_state>` wins.* | next message |
| Bell | A proposal card from the per-student job | the next poll, at most 60 s |
| Open pages | The bell's poll (`GET /api/me/notifications`) also returns `data_version`. When it changes, the web refetches the current page's data and shows a toast: "Your record was updated" | the next poll, at most 60 s. 10 s while a page is visible, if that is not fast enough |
| Mastery, Transcript, Journey | Worked out on read | next load |
| MCP | Reads are live | next call |
| Long-term memory | Not rewritten: the memory rules allow only consolidation, `remember_this`/`forget_this` and the student's own edits. The prompt rule above makes the fresh state win | next message |

```mermaid
sequenceDiagram
  autonumber
  actor A as Admin
  participant W as Admin page
  participant R as api /api/admin
  participant PG as Postgres
  participant RP as reprocess.py
  participant E as engine
  participant S as Student's browser
  participant B as Buddy chat

  A->>W: correct CH3-02 grade B → A
  W->>R: PATCH /students/42/courses/311 {grade, reason}
  R->>PG: SET LOCAL kibo.source='admin_api', actor, reason
  R->>PG: UPDATE student_courses
  PG-->>PG: trigger → data_changes #901 (before/after) + NOTIFY
  R->>RP: run_pending([901])
  RP->>PG: supersede old record_changed previews
  RP->>E: build(42)
  E-->>RP: new plan (differs)
  RP->>PG: proposal + bell card, data_version += 1, #901 done
  R-->>W: student profile (new CGPA) + "roadmap update offered"
  S->>R: bell poll
  R-->>S: new card, data_version changed → refetch, toast
  S->>B: "what's my CGPA now?"
  B->>PG: state_parts (record worked out on read, recent_admin_changes)
  B-->>S: "7.9: your CH3-02 grade was corrected to A today"
```

```mermaid
sequenceDiagram
  autonumber
  actor A as Admin
  participant AD as Adminer
  participant PG as Postgres
  participant L as listener thread
  participant RP as reprocess.py

  A->>AD: UPDATE attempts SET score = 0.9 WHERE id = 7781
  AD->>PG: (no kibo.* settings)
  PG-->>PG: trigger → data_changes #902 source='adminer' + NOTIFY
  PG-->>L: notification 902
  L->>PG: claim #902 FOR UPDATE SKIP LOCKED
  L->>RP: run(#902)
  RP->>RP: forget medians, drop difficulty cache
  RP->>PG: rebuild → proposal + bell, data_version += 1, done
  Note over L,PG: if the notification is lost, the 10 s sweep picks #902 up
```

### 3.6 Course data moves into Postgres

Today the KB reads course data from files baked into the image, so the running app can't edit it. Plan:

- **Tables.** Keep `courses` and add the guideline's catalogue fields: `department_id`, `description`,
  `objectives text[]`, `mode` (`offline`/`online`), `mapping_status` (`mapped`/`unmapped`/`pending`) and
  `updated_at`. Add `course_topics (course_id, topic_id, level, status, note)` and
  `course_links (course_id, needs_course_id)`. The seed loads all three from the files, as it already does for
  `courses` (`seed.FROM_KB`). The files stay the seed and the reset point.
- **The KB reads them.** `load_kb(seed_dir, catalogue=None)` takes an optional dict of course, course-topic and
  link rows. When it is given, those rows replace `courses.csv`, `course_topics.csv` and `course_links.json`. The
  file loader stays for the offline tools and the tests.
- **One generation number.** `engine.kb()` stops being a bare `lru_cache`. It keeps `(generation, KB)` and reloads
  when `catalogue_meta.generation` moves. The generation is read once per request by a small middleware (one
  indexed `SELECT`). The listener thread also clears the cache when it sees a catalogue change, so background jobs
  pick it up too. A reset bumps the generation, so `seed --reset` run from the CLI also refreshes a running api.
- **Validate before commit.** The admin route builds a candidate KB from the rows as they would be after the edit,
  inside the transaction. On a `KBError` (unknown topic, a slot with no options, a cycle in the links) it rolls
  back and returns `422` with the error code. An Adminer edit can't be stopped this way. Its change is marked
  `failed`, the last good KB stays live, and `/admin/changes` shows the error in red.

```mermaid
sequenceDiagram
  autonumber
  actor A as Admin
  participant R as api /api/admin/courses
  participant PG as Postgres
  participant KB as load_kb (candidate)
  participant RP as reprocess.py

  A->>R: PUT /courses/CH5-DE1-B {topics, prerequisites, credits}
  R->>PG: BEGIN · write courses / course_topics / course_links
  R->>KB: build from the rows in this transaction
  alt KBError
    KB-->>R: BAD_TOPIC: …
    R->>PG: ROLLBACK
    R-->>A: 422 with the code and message
  else valid
    R->>PG: generation += 1 · COMMIT
    R->>RP: run_pending(changes)
    RP->>PG: affected students (record, elective choices, plans, programme)
    loop each affected student
      RP->>RP: reprocess.student(uid, "course_changed")
    end
    R-->>A: course + "N students' roadmaps re-checked, M updates offered"
  end
```

## 4. Admin API and pages

All routes sit under `/api/admin` behind `require_admin` and appear in OpenAPI at `/docs`. The reason for a change
goes in an optional `X-Change-Reason` header (URL-encoded, up to 500 characters) and is stored on the change.
**Bold** routes are new. As built, the settings change is `POST /students/{id}/settings/propose` (section 8).

| Area | Routes | Page |
| --- | --- | --- |
| Students (R1) | `GET/POST /students`, `GET/PUT/DELETE /students/{id}`, course-row routes (built) | `/admin`, `/admin/students/:id` (built) |
| Learner settings (R1) | **`GET /students/{id}/settings`**. **`PUT /students/{id}/settings`** sends the change to the student as a preview, through the same proposal path as chat changes, never applied directly | a "Plan settings" card on the student page |
| Scores (R2) | **`GET /students/{id}/scores`** (attempts with question, topic, kind, context, score, status, at; score events; checks; timed sets). **`PATCH /students/{id}/attempts/{aid}`** `{score, correct}`. **`POST /students/{id}/attempts/{aid}/void`** and **`/restore`**. **`POST /students/{id}/scores`**: a simulated score (a topic quiz or mid-sem result), stored as attempts and a `score` event with `source = 'admin'` | a "Scores" tab on the student page: a table, inline correction, void, and "Add a simulated result" |
| Courses (R3) | **`GET /courses`**, **`GET/PUT /courses/{id}`**, **`POST /courses`** (phase 4), **`PUT /courses/{id}/topics`**, **`PUT /courses/{id}/prerequisites`** | **`/admin/courses`**: list with filters (programme, semester, kind, mapping status); **`/admin/courses/:id`**: the form, a topic picker with levels 1 to 4 (the roadmap's module levels), and a prerequisite picker. **`POST /courses/suggest-topics`** tags a new course |
| Changes (R5) | **`GET /changes`** (filters: student, entity, status, source), **`POST /changes/{id}/retry`** | **`/admin/changes`**: who, what, before → after, status, what was redone, errors |
| Viewer (R4) | Adminer (built) | a link from the admin header, with the login hint |

**Voiding instead of deleting a score.** Add `attempts.voided_at`, `voided_by` and `void_reason`. The evidence the
engine counts comes through `answers.all_answers` / `answers.events`, so a `WHERE voided_at IS NULL` there
removes a voided answer from mastery and BKT. Ten modules query `attempts` directly (`library`, `tools`,
`difficulty`, `diagnostic`, `answers`, `sets`, `interview/run`, `routes/practice`, `routes/learner_model`,
`routes/checks`), and each one gets the filter. The simplest way is a `live_attempts` view that they all read.
The row stays for the audit, and restoring it is one click.

**Simulated scores, for the adaptation demo.** The guidelines' "Demonstrating adaptation" asks to show "the same
persona's plan after a strong versus a weak mid-semester quiz". `POST /students/{id}/scores` lets an admin enter
that quiz without logging in as the student. The resulting proposal is the before and after the demo shows.

## 5. Work in phases

Migrations continue from `0049`.

### Phase 1: the pipeline (R5, R6), with student profiles and grades on it

| Task | Files |
| --- | --- |
| Migration `0050_data_changes`: the `data_changes` and `catalogue_meta` tables, the `data_change()` trigger on `students`, `student_courses`, `learner_settings`, `attempts`, `learner_events`, plus `students.data_version` | `api/migrations/versions/0050_data_changes.py` |
| `SET LOCAL kibo.*` in student and admin DB dependencies, and in the seed loader | `api/db.py`, `api/security.py`, `api/seed.py` |
| `api/reprocess.py`: `run_pending`, `student(uid, reason)` (generalised from `admin._propose_record_update`), grouping by student, `failed` with retry | new, `routes/admin.py` |
| Listener thread: `LISTEN`, a 10 s sweep, an advisory lock | `api/reprocess.py`, `api/main.py` |
| `recent_admin_changes` in `state_parts`, and the prompt rule that fresh state beats memory | `api/chat.py` |
| `data_version` in the notifications poll; refetch and a toast in the web | `routes/notifications.py`, `components/fork/notification-bell.tsx`, `lib/api.ts` |
| `/admin/changes` page and routes | `routes/admin.py`, `apps/web/src/pages/admin/changes.tsx` |
| Reset: truncate `data_changes`, bump the generation | `api/seed.py` |

### Phase 2: scores (R2)

| Task | Files |
| --- | --- |
| Migration `0051_attempt_void`: `voided_at`, `voided_by`, `void_reason` | migrations |
| A `live_attempts` view, and every direct reader of `attempts` switched to it (10 modules, see section 4) | `api/answers.py`, `api/difficulty.py`, `api/tools.py`, … |
| Score routes: list, correct, void, restore, simulated result | `routes/admin.py`, `schemas.py` |
| Reprocess for `attempt`/`score_event`: drop the medians and difficulty caches, then the student job | `api/reprocess.py` |
| Scores tab on the student page | `apps/web/src/pages/admin/student.tsx`, new `scores.tsx` |
| Learner settings card (read, and a change sent as a preview) | `routes/admin.py`, `apps/web/src/pages/admin/student.tsx` |

### Phase 3: course data (R3)

| Task | Files |
| --- | --- |
| Migration `0052_catalogue_tables`: new columns on `courses`; the `course_topics` and `course_links` tables; triggers on all three | migrations |
| The seed loads `course_topics` and `course_links` from the files (`FROM_KB`) | `api/seed.py`, `api/seedfiles.py` |
| `load_kb(..., catalogue=rows)`, and a generation-aware `engine.kb()` with its middleware | `api/roadmap/kb.py`, `api/engine.py`, `api/main.py` |
| `course_insights._links` reads the table and follows the generation | `api/course_insights.py` |
| Course routes with KB validation inside the transaction | `routes/admin.py` |
| Finding the affected students, and a per-student job for each | `api/reprocess.py` |
| `/admin/courses` list and form | `apps/web/src/pages/admin/courses.tsx`, `course.tsx` |

### Phase 4: a new course, processed on its own (the "New content" deliverable)

```mermaid
flowchart TB
  N["POST /api/admin/courses<br/>code, title, dept, credits, semester,<br/>syllabus, objectives, type, mode, prerequisites"] --> T1["Tag against the skill taxonomy<br/>code first: token overlap of syllabus + objectives<br/>with topic names and module titles"]
  T1 --> T2["LLM via LiteLLM (optional)<br/>suggests topic ids, quoting the syllabus line"]
  T2 --> T3["code keeps only ids that exist<br/>and quotes found in the syllabus"]
  T3 --> Q{"any topic fits?"}
  Q -- "yes" --> M["admin confirms in the topic picker<br/>mapping_status = mapped<br/>course_topics + course_links rows"]
  Q -- "no" --> U["mapping_status = unmapped<br/>banner on /admin/courses: 'fits no skill'<br/>offered: map by hand, or propose a new topic"]
  M --> R["only this course: validate KB, generation += 1,<br/>affected students re-checked"]
  U --> R2["course is in the catalogue,<br/>counts in credits, adds no roadmap work<br/>listed in data_changes.result as unmapped"]
```

- Code decides, as in the rest of the app: the model may suggest topic ids, but only ids that exist, backed by a
  quote found in the syllabus, are kept, and the admin confirms.
- **Unmapped never fails silently.** The course is saved, marked `unmapped`, counted on the admin home page, and
  the change's `result` says why. "Extend the taxonomy" means a new topic under an existing skill, kept out of plans until it has
  modules. Check that the engine handles a topic with no modules before building this.
- **Embeddings.** The app has none today (memory search is token matching, `api/memory/search.py`). There is
  nothing to update, and the report should say so. If embeddings are added later, they become one more
  per-course job here.

## 6. Decisions and open questions

1. **Apply or propose?** We propose (F-078), and the buddy's words and numbers change at once. If the judges read
   "reflects it immediately" as the roadmap itself changing, add `ADMIN_EDIT_PLAN=propose|apply` (default
   `propose`). `apply` stores the rebuild as a new plan version with the reason "updated by an admin".
2. **Admin sign-up is open** (`routes/auth.py`, and the compose comment). Data control makes admins far more
   powerful: close sign-up (`ADMIN_SIGNUP=false` by default) before the demo.
3. **Adminer edits to other tables** (for example `plans` or `memory.*`) are not watched. The admin page says
   which tables are, and `/admin/changes` shows only those. Whether to watch more can wait until someone needs it.
4. **Several api processes.** Compose runs one uvicorn process today. The generation check and `SKIP LOCKED` keep
   things correct if that changes.
5. **Course changes and question bank items**: questions point at topic ids, not course ids, so a course edit never
   invalidates the bank. Retiring a topic is out of scope.

## 7. Done when

- [x] Correcting a grade on `/admin/students/:id` changes the CGPA in that response. The student's next chat
      message cites the new value, and a bell card offers the roadmap update within one poll.
- [x] The same edit made in Adminer leads to the same card and the same chat answer, within one poll, with
      `source = adminer` on `/admin/changes`.
- [x] Voiding a passed attempt moves the topic's mastery back on the next Mastery load. Restoring it moves it
      forward again.
- [ ] A simulated weak and a simulated strong mid-sem quiz for one persona give two different roadmap previews.
- [x] Adding a topic to a course's mapping changes the plans of the students taking it. The edit shows once on
      `/admin/changes` with the count of students re-checked.
- [x] A course edit that breaks the KB gets a `422` from the API, and the app keeps running on the last good KB.
- [x] A new course that fits no skill is saved as `unmapped` and shown as such. Nothing fails silently.
- [ ] `python -m api.seed --reset` restores the original catalogue and record, and the running api serves it
      without a restart.
- [x] Tests: `tests/test_data_control.py` covers the trigger (each source), grouping, retry, the KB generation
      reload, voiding through `answers`, and course validation. The existing `test_record.py` and
      `test_plan_consent.py` still pass.

The two open boxes are built but not yet checked by hand: the strong and weak quizzes side by side (each
`POST /students/{id}/scores` gives its own preview), and `--reset` reaching a running api (it bumps the catalogue
generation, which the running api reloads on).

## 8. As built: where it differs from the plan

| Plan | As built | Why |
| --- | --- | --- |
| Three migrations (0050 to 0052), one per phase | One migration, `0050_data_control`: the outbox and triggers, `catalogue_meta`, `users.data_version`, voiding, the course columns, `course_topics` and `course_links` | the phases were built together. A database that already has courses gets `course_topics` and `course_links` from the files during the upgrade |
| `courses.department_id` referencing `departments` | `courses.department` is text | `departments` holds only the student's own department; open electives come from many |
| Topic levels 1 to 3 | Levels 1 to 5 in the database, 1 to 4 offered in the form | a course teaches a topic's modules up to a module level, and the catalogue already uses level 4 |
| Watched tables: the student's record, evidence, settings, and the catalogue | Also `users` (name, email), with `password_hash` removed from `before` and `after`. A change to the password alone is not recorded | a profile edit changes `users` too |
| `PUT /students/{id}/settings` | `POST /students/{id}/settings/propose` with `{tool: set_hours or change_deadline, args}` | it never writes the settings, so a `PUT` would mislead. It goes through `tools.propose`, as a chat change does |
| A reason field in each request body | The `X-Change-Reason` header | one dependency (`admin_session`) sets `kibo.source`, `kibo.actor_id` and `kibo.reason` for every admin route |
| The bell polls every 60 s | Every 30 s. It also returns `data_version` and `last_change`; an open page (dashboard, journey, mastery and the others in `lib/data-version.ts`) reloads when the version goes up, and a toast says "Updated by your admin: ..." | "reflects it immediately" |
| Ten modules filter voided answers | 17 reads in 11 modules use the `live_attempts` view. Reads by id and writes still use `attempts` | |
| An Adminer link in the admin header | On `/admin/changes`, to `localhost:8088` (on EC2, through the SSH tunnel in `deploy/ec2/README.md`) | where an Adminer edit then shows up |
| — | Deleting a student logs one change (`users`, `delete`), not one per row the cascade removes | |
| — | Each catalogue change is checked by building a candidate KB before commit. A course that fits no topic is saved with `mapping_status = 'unmapped'` and a note, shown on `/admin/courses` | the "New content" deliverable |
| — | A course is added as "what it is": core, one of its programme's elective types (open, department, humanities, flexi core, read from the slots in the catalogue), or another kind. An elective ticks the semesters' slots it can fill (all of them to start), and takes its first slot's semester. The API refuses an elective with no slot, or a slot of another programme (`422`) | an elective is recommended only through its slots: they put it on the student's Acads page and in the buddy's elective advice, scored on its topics |
| — | Tagging a new course: words first (a topic needs two shared words, its whole name, or a name word and two description words, so "Classical Music" doesn't match "Classical NLP"), then the model picks among those and must quote the course text for each pick | the model can't invent a topic, and a course that fits nothing says so |

**Settings.** `DATA_CHANGES_LOOP` (default `true`, in `.env.example` and `docker-compose.yml`) runs the listener
thread. The tests turn it off and call `reprocess.drain()` themselves.

**Still open** (section 6): admin sign-up is still open (`routes/auth.py`), and propose versus apply is still
propose.
