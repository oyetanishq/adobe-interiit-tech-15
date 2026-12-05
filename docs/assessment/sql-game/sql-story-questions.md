# SQL story questions: replacing the SQL items that aren't graded as SQL

Status: **built** (5 Dec 2026). Planned 3 Dec; section 0 says what was built and where it differs from the plan,
which is kept below as written.

> **Update, 4 Dec 2026 (docs/roadmap/shared-skills.md):** the two SQL topics are now one shared topic,
> `core_data.sql_querying`, for every domain. AI-ML's SQL questions and SDE's query-writing questions moved to it;
> SDE keeps "Database systems and internals" (CS186) for indexes, transactions and storage. Both cases were built
> anyway, on `core_data.sql_querying`: 18 chapters, three per level from each case.

## 0. As built

**Content.** Two cases on `core_data.sql_querying`, 9 chapters each, all `software: sql` practicals graded by
the existing SQL runner and `sql.result` rubric:

| Case | Ids | Story |
|---|---|---|
| The Leaderboard Leak | `sql-core-sql-querying-l{1,2,3}-01..03` | the Monsoon Cup: T-117 "Gradient Descent" jumps to first; Kabir Menon opened `labels_private.csv` from home and submitted 30 minutes later |
| The Placement Leak | `sql-core-sql-querying-l{1,2,3}-04..06` | `results.pdf` opened before 10:00 on results day; student coordinator Varun Pillai, and Sahil Verma's Zentro offer without a round 3 |

Each chapter maps to one of the topic's four course modules (Intro to SQL 1/2, 2/2, Advanced SQL 1/2, 2/2) by
level. Written debriefs set in the same worlds replace the old `manual-*` SQL items (`cases/*/written.json`,
each with `story.after_chapter`).

Removed: `code-aiml-sql-databases-l1-01`, `-l2-01`, `-l3-01`, `notebook-aiml-sql-databases-l2-01`,
`sql-sde-databases-and-sql-l1-01`, `-l2-01` (the INSERT that couldn't pass), `-l2-02`, and the 8 `manual-*`
items listed in 3.3.

**Layout** (`questions-generator/part-b/`):

```
stories.py                  check | build | show CASE N | sql CASE VARIANT "SELECT…" | dump | grade DIR | e2e
lib/world.py                Table, a seeded Rng (fictional names, moments, IPs)
lib/validate.py             the checks in 5.2, plus alternates (below) and a date-sniffing guard
lib/build.py                statement.md (case so far, story, task, columns, tables with types and 3 rows),
                            question.yaml (with `story`), challenge.yaml, datasets/, expected/, starter/
lib/e2e.py                  the built folders through the grader's own loader, the executor's sql_kernel.py
                            and sql_facts, without Docker
cases/<case>/case.yaml      title, intro, table and column meanings
cases/<case>/world.py       build(variant): the planted facts (same in both) and the noise (different)
cases/<case>/chapters/NN.yaml
cases/<case>/written.json   the debriefs, in append_written.py's format
out/                        built task folders (gitignored)
```

**Where it differs from the plan:**

- **No migration.** The `questions` table keeps the whole record (minus grading) as JSON, so `story` rides
  along. `bank.public()` sends only `STORY_PUBLIC` (`case_id`, `case_title`, `chapter`, `chapters`,
  `after_chapter`, and since the case room also `story_md`, `task_md`, `columns`, `ordered_rows`, `tables`,
  `concepts`, `concept_label`, all already in the statement): never the hints, the clue, the traps or the
  case's people and verdict. (The case room later added one table, `story_hints`: see below.)
- **API:** `GET /api/me/practice/cases` (`api/stories.py`): each case's chapters in order with the student's
  state (new, tried, solved = a graded attempt at full marks), the clue of each solved chapter, the debriefs
  and the next chapter. The topic's task list also carries each item's `story`.
- **Hints (phase 5) are code only.** After a graded run or submit of a chapter that isn't full marks, the
  attempt response carries `story_help`: a diagnosis worked out from the *sample* comparison the student
  already sees (missing or extra columns, too many rows with repeats, too few, none, NULLs). No model, no
  reference, no hidden data. **Since the case room (sql-case-room.md) hints are on demand**, not one per miss:
  `POST /api/me/questions/{qid}/hint` reveals the next one and stores it in `story_hints` (migration 0046), so
  the task page and the room share one count; `story_help` is `{diagnosis, nudge, hints}`, where `nudge` names a
  known trap when the sample result is exactly that trap's (fingerprint built offline, checked by `e2e`).
- **Alternates.** The blind solve (5.4.4) reached full marks on all 18, but listed places a different fair
  reading could have failed on hidden data (an upper date bound, `a - b > 0.15` vs `a > b + 0.15`, the first
  vs every submission in a window, an offer later revoked, LEFT vs INNER where no row is lost). Each chapter
  can list `alternates`: other fair readings that must score full marks on both variants. Where they didn't,
  the task text was tightened.
- **DuckDB's CSV sniffer reads `10.5.4` as a date.** Network prefixes in the worlds have a middle part over 31,
  and the validator rejects any DATE/TIME column whose values aren't ISO dates.
- **Grader check without Docker.** 5.4.2–3 run through `stories.py e2e`: the grader's `load_challenge` on each
  built folder, the executor's `sql_kernel.py` in a fresh process per dataset, and `sql_facts`. Every reference
  gets every fact, every trap loses `sql.rows`, every alternate gets full marks. Only the queue and the
  container are skipped.

**Web.** `/practice/cases` (`pages/practice/cases.tsx`): the cases as folders. A case is played in the case
room, `/practice/cases/:caseId` (`pages/case-room`, full window: see sql-case-room.md).
`pages/practice/question.tsx`: a "Case file N of 9" strip with the chapters as dots and a link to the same file
in the room; hints one at a time on request; after a full-marks submit, the clue and a **Next case file**
button; after a miss, the diagnosis (and the known slip, if it is one) under the result. The topic's task list
links to the cases.

**Rebuild and re-append** (after `questions_to_seed.py`, as for every append):

```
cd questions-generator/part-b
uv run --project ../../apps/api python stories.py check      # validator, both cases
uv run --project ../../apps/api python stories.py build      # writes out/
uv run --project ../../apps/api python stories.py e2e        # grader code path
cd ../../apps/api
uv run python scripts/append_practicals.py ../../questions-generator/part-b/out/sql-core-*
uv run python scripts/append_written.py ../../questions-generator/part-b/cases/leaderboard_leak/written.json
uv run python scripts/append_written.py ../../questions-generator/part-b/cases/placement_leak/written.json
```

## In short

The SQL topics in the bank are mostly tested *around* SQL, not *with* it. A student asked to "add the missing
ON clause" writes a Python program that prints the answer. A student asked to "combine books and authors" fills
in a pandas notebook. Neither of them runs a query. Yet the grader already has a proper SQL runner: DuckDB in
the locked-down Python executor, a sample dataset the student sees, a hidden one they don't, and the
`sql.result` rubric (`apps/grader/core/src/grader_core/facts/sql.py`). Only three items use it, and one of them
can never pass (see 1.2).

This plan replaces those items with **story-based SQL practicals**. Each topic gets one investigation (a "case")
told in chapters. Every chapter is a normal `software: sql` practical: one SELECT, graded by the existing runner
on the sample and hidden data, with no model involved in the score. The story makes the practice feel like
DataLemur's SQL game or SQL Murder Mystery. Our own additions are a hidden dataset, so a hard-coded answer
fails, and **trap queries**, which prove that each chapter really tests its concept.

```
 world spec + plot (we write)  ──▶  gen_world.py (seeded)  ──▶  sample/ and hidden/ CSVs
                                                                        │
 chapter drafts (LLM, offline) ──▶  validate_story.py  ◀────────────────┘
                                     ├─ reference SQL runs on both, result is small and non-empty
                                     ├─ every trap query gives a DIFFERENT result
                                     ├─ the query uses the target concept (parsed, not guessed)
                                     └─ writes expected/*.csv + the task folders
                                                   │
                         append_practicals.py ─────┴──▶ data/knowledge_base/questions/<domain>.jsonl
                                                   │
                         grader grades every reference = 100;  a blind agent solves each chapter = 100
```

The language model only helps us *write* chapters, offline, before anything is committed. At runtime nothing
changes: the grader still makes no outside calls, and the score still comes from comparing results.

---

## 1. What is in the bank now

### 1.1 SQL topic inventory

| Topic | Kind | Graded by | Items | Problem |
|---|---|---|---|---|
| `aiml_python_data.sql_databases` | practical, `code` | Python program vs stdin/stdout tests | `code-aiml-sql-databases-l1-01`, `-l2-01`, `-l3-01` | The student writes Python that *prints* a column name, a fixed query or window-function output "by hand". No SQL is run. |
| | practical, `notebook` | notebook values | `notebook-aiml-sql-databases-l2-01` | An INNER JOIN done in pandas. |
| | written, `manual` | model ticks checks, code counts | `manual-aiml-sql-databases-l1-01`, `-l2-01`, `-l3-01` … `-l3-05` (7) | These are fine as rung-2 "explain" items, but they aren't connected to anything the student has queried. |
| | mcq | code | 24 | Keep (rung 1). |
| `sde_systems_and_databases.databases_and_sql` | practical, `sql` | **SQL runner** | `sql-sde-databases-and-sql-l1-01`, `-l2-01`, `-l2-02` | All three use CS50's one-table `favorites` dataset and test very little. |
| | written, `manual` | model | `manual-sde-databases-and-sql-l3-01` | About the same `favorites` table. |
| | mcq | code | 12 | Keep. |

### 1.2 A bug found while planning

`sql-sde-databases-and-sql-l2-01` ("Add a new favorite entry") asks for an **INSERT**, and its reference solution
is an INSERT. The graded SQL runner refuses anything other than one SELECT
(`apps/executor/engines/python/sql_kernel.py`: *"Only a SELECT query is allowed here"*). So no answer can ever
score more than 0 on it, including the reference. It is removed in phase 1 whatever else happens.

If we want to test writes later, the honest shape is "write the INSERT/UPDATE; we then run a fixed
`SELECT … ` and compare". That needs a small runner change (run the student's DML, then a checker query from
the challenge). It is listed under *Later*, not in this plan.

### 1.3 What already exists and is reused unchanged

- **Runner:** `sql_kernel.py`. Fresh in-memory DuckDB per dataset group, CSVs loaded as tables, then file, URL
  and extension access is turned off and the configuration locked. One SELECT only.
- **Comparison:** `facts/tables.py`. Column names are compared ignoring case, column order is ignored unless
  `ordered_columns` is set, row order is ignored unless `ordered_rows` is set, and numbers are compared with
  tolerance. Hidden-data failures say *that* the result is wrong, never what the right answer is.
- **Dataset groups:** `sample` (shown, and loaded in the editor's Run) and `hidden` (grading only).
  `DATASET_GROUPS = ("sample", "hidden")`, max 4 MB of data per job.
- **Rubric:** `sql.runs` 10, `sql.columns` 20, `sql.rows` 70 (fraction of groups).
- **Authoring:** `apps/api/scripts/append_practicals.py TASK_DIR…`, with `--remove ID…`, and
  `append_written.py`. Both already check ids, topic and module, and rubric marks.
- **Web:** `pages/practice/question.tsx` already has a SQL editor, a Run on the sample data, and a "matches
  the sample" chip.
- **Feedback:** `grader_core/feedback.py` already writes model explanations that never carry marks. Story hints
  build on it (phase 5).

So the work is mostly **content and a thin story layer**, not new grading.

---

## 2. Decisions

1. **Every chapter is an ordinary SQL practical.** It has the same record shape, the same rubric and the same
   grader. The mastery ladder, the question-level picker, retries and evidence all work unchanged. The story is
   metadata on top.
2. **What gets replaced:**
   - **All `code` and `notebook` practicals in SQL topics** become story chapters (`software: sql`).
   - **The three CS50 `sql` items** are removed. The story chapters cover the same concepts with more depth.
   - **Written items stay written, but move into the story.** Rung 2 (EXPLAIN) needs written items, and a SQL
     result can't show that a student can explain something. So each `manual-*` SQL item is rewritten as a
     story-set written item ("Your count in chapter 4 came out 3× too high. Explain why the join did that and
     how you'd fix it"), and still marked by `grade_written`. That replaces the "manual" items without losing
     rung 2.
   - **MCQs are unchanged.**
3. **Chapters must stand alone.** The picker serves items by level band and not in story order, and a
   student may meet chapter 6 first. So each chapter's statement opens with a short **"Case so far"** box that
   gives the facts earlier chapters would have found. Facts pass from one chapter to the next as **fixed
   planted values** (ids, dates, names that are the same in both datasets), **never** as the student's own
   earlier answer. That keeps grading deterministic. Playing in order on the Cases page is the "game" view;
   the bank view still works.
4. **The hidden dataset is the same world with different noise.** The generator plants the story facts the
   same way in both datasets. The background rows (seeded random), the counts and the decoys differ, and the
   hidden set gets extra edge cases. So a query that hard-codes the sample's answer gets the hidden data wrong.
5. **Every chapter has trap queries.** Each one is the most likely wrong answer for that concept (INNER instead
   of LEFT JOIN, COUNT without DISTINCT, `<=` instead of `<` on a boundary, `= NULL`, a missing PARTITION BY).
   A chapter is only valid if **every trap gives a different result from the reference on at least one
   dataset**, and preferably on the sample too, so the student can see the difference while practising. If a
   trap passes, the chapter doesn't test its concept, and the validator rejects it.
6. **Generation is offline and committed.** Story sources live in git under
   `questions-generator/part-b/`, because `/data` is gitignored and the seed is built from these files.
   The model drafts chapter text and queries, code validates them, and a person reviews before anything is
   appended. No model call happens at runtime for any of this.
7. **The SQL dialect is DuckDB**, because that's what the runner uses. Chapters stay inside standard SQL that
   DuckDB and Postgres share (no `QUALIFY`, no DuckDB-only functions in reference answers), so the practice
   carries over to interviews. Statements say "DuckDB (standard SQL)".
8. **Output columns are always named in the statement** ("return `name, offers`"). The comparison checks column
   names, and a student shouldn't lose 20 marks for calling a column `cnt`.

---

## 3. The two cases

One case per SQL topic. Each has 9 chapters, three at each question level, so every level band has new rung-3
items. Each chapter is mapped to a roadmap module so module checks pick it up.

### 3.1 AI-ML: "The Leaderboard Leak" (`aiml_python_data.sql_databases`)

The institute's ML club runs an internal Kaggle-style competition. On the last day, one team jumps from 40th to
1st with a near-perfect score. Someone leaked the private test labels. You're the analyst on the club's
database.

**Tables (6):**
```
teams(team_id, team_name, created_at)
members(student_id, team_id, name, branch, year)
submissions(sub_id, team_id, submitted_at, public_score, private_score, model_type)   -- ~6k rows
files(file_id, path, owner_id, kind)                                                  -- 'labels_private.csv' lives here
access_log(log_id, student_id, file_id, accessed_at, ip)                              -- ~8k rows
lab_ips(ip_prefix, lab_name)                                                          -- which IPs are which lab
```

| Ch | Lvl | Story beat | Concept | Module | Trap queries that must fail |
|---|---|---|---|---|---|
| 1 | 1 | List the teams created in the final week. | SELECT, WHERE on dates | Intro to SQL 1/2 | `>=` vs `>` on the boundary day |
| 2 | 1 | Top 10 submissions by private score. | ORDER BY, LIMIT (`ordered_rows`) | Intro 1/2 | ordering by public score; no LIMIT |
| 3 | 1 | How many submissions did each model type get? | GROUP BY, COUNT | Intro 2/2 | `COUNT(model_type)` with NULL model types planted |
| 4 | 2 | Which teams' private score beat their public score by more than 0.15 on the last day? | GROUP BY + HAVING, MAX | Intro 2/2 | filtering in WHERE before aggregating |
| 5 | 2 | Who opened `labels_private.csv` at all? (name, team) | 3-table INNER JOIN | Advanced 1/2 | joining on the wrong key (`owner_id`); missing DISTINCT (planted repeat opens) |
| 6 | 2 | Which members of the suspect team **never** submitted? | LEFT JOIN … IS NULL / NOT EXISTS | Advanced 1/2 | INNER JOIN; `NOT IN` with a NULL planted in the subquery |
| 7 | 3 | Each team's jump: rank on the day before vs. the final day. | Window: RANK + PARTITION BY | Advanced 2/2 | ROW_NUMBER with planted ties; missing PARTITION BY |
| 8 | 3 | For each access to the labels file, the gap since that student's previous access to any file. | LAG, window over time | Advanced 2/2 | LAG without PARTITION BY; ordering by `log_id` (planted out-of-order ids) |
| 9 | 3 | Finale: the one student who opened the labels from a non-lab IP, then submitted within 30 minutes, and their team's score jump. | CTEs combining everything | Advanced 2/2 | prefix match without a join to `lab_ips`; a 30-minute window off by one |

### 3.2 SDE: "The Placement Leak" (`sde_systems_and_databases.databases_and_sql`)

Offer letters reached students before results day. You're the placement cell's new analyst.

**Tables (7):**
```
students(student_id, name, branch, cgpa, hostel)
companies(company_id, name, sector, ctc_lpa)
applications(student_id, company_id, round, status, applied_at)   -- has planted duplicate rows
interviews(interview_id, student_id, company_id, panel_id, slot_at)
panels(panel_id, staff_id, room)
staff(staff_id, name, role, dept)                                  -- one dept is NULL (planted)
access_log(user_id, resource, accessed_at, ip)                     -- ~10k rows
```

| Ch | Lvl | Story beat | Concept | Module | Traps |
|---|---|---|---|---|---|
| 1 | 1 | Companies offering above 20 LPA. | WHERE, ORDER BY | CS186 1/4 | `>=` with a planted exact 20.0 |
| 2 | 1 | Number of distinct students who applied to those companies. | IN-subquery, COUNT DISTINCT | CS186 1/4 | COUNT without DISTINCT (planted duplicates) |
| 3 | 1 | Applications per branch, highest first. | GROUP BY, ORDER BY | CS186 2/4 | ordering by branch name |
| 4 | 2 | Who opened `results.pdf` before 09:00 on results day? | timestamp filter, JOIN | CS186 2/4 | `<=` at a planted 09:00:00 |
| 5 | 2 | Which of them are staff, with their dept (include staff with no dept)? | LEFT JOIN, NULL | CS186 2/4 | INNER JOIN drops the NULL-dept staff member |
| 6 | 2 | The staff member who opened it from a hostel IP. | correlated / EXISTS subquery | CS186 3/4 | `LIKE` on the wrong prefix |
| 7 | 3 | Was that the suspect's first-ever open of the file? Show each open with its order number. | ROW_NUMBER / PARTITION BY | CS186 3/4 | no PARTITION BY |
| 8 | 3 | Students the suspect's panels interviewed that week, with their interview count. | multi-JOIN, CTE | CS186 4/4 | missing panels→staff join (wrong suspect) |
| 9 | 3 | Finale: the student who received an offer on results day without finishing the final round. | CTE + anti-join + window | CS186 4/4 | checking only the last round row |

### 3.3 Written items rewritten into the cases (rung 2)

The old `manual-*` items cover good concepts. Each one keeps its concept and level but moves into its case's
world, so the student explains something they've just queried. AI-ML (7):

| Old item | Concept kept | New story framing |
|---|---|---|
| `manual-aiml-sql-databases-l1-01` | WHERE vs HAVING | Ch 4: why can't the score-jump filter go in WHERE? |
| `-l2-01` | join fan-out inflating SUM | A teammate's total submissions came out 3× too high after joining `members`. Why? |
| `-l3-01` | LEFT JOIN justification | Why ch 6 needs LEFT JOIN to find members with no submissions. |
| `-l3-02` | ROW_NUMBER vs correlated subquery at scale | Latest submission per team on 50M rows: which, and why? |
| `-l3-03` | SQL built with f-strings (injection) | The club's leaderboard script builds `WHERE team_name = '{name}'`. Critique it. |
| `-l3-04` | NULL in arithmetic and predicates | Predict three results when `model_type` and `private_score` have NULLs. |
| `-l3-05` | slow-query fix (index, filter early) | The leaderboard page's query takes 40 s on `access_log`. Fix it. |

SDE (1): `manual-sde-databases-and-sql-l3-01` (index justification) becomes "Should `access_log` have an index on
`(resource, accessed_at)` for ch 4's query?".

Each is written in `append_written.py`'s format: 2–4 criteria with 2 checks each, and three marked examples
(strong, middle, weak) with a blind second-marker pass. That's the same bar as the 485 AI-ML written items.

### 3.4 Counts after the change

| Topic | Practicals before | after | Written before | after |
|---|---|---|---|---|
| AI-ML SQL | 4 (3 code, 1 notebook, 0 SQL) | **9 SQL** (3 per level) | 7 | 7 (rewritten) |
| SDE SQL | 3 SQL (1 can't pass) | **9 SQL** (3 per level) | 1 | 1 (rewritten) |

---

## 4. Files and layout

```
questions-generator/part-b/
  README.md                       how to add a case
  lib/
    world.py                      seeded generators: people, timestamps, IPs, noise; plant() and decoy() helpers
    validate.py                   runs reference + traps in DuckDB on both datasets; concept checks; size limits
    build.py                      writes task folders in append_practicals' layout
  leaderboard_leak/               the AI-ML case
    case.yaml                     id, title, topic, intro, recap per chapter, cast
    world.py                      schema + what gets planted (same in both datasets) + per-dataset noise and decoys
    chapters/
      01.yaml … 09.yaml           level, module_id, objective, cognitive_action, story_md, task_md,
                                  output columns, reference.sql, traps[], hints[], concept, ordered_rows
    written/*.json                rung-2 items for append_written.py
  placement_leak/                 the SDE case, same shape
  out/                            generated task folders (gitignored; rebuilt by build.py)
```

**A chapter file:**
```yaml
id: sql-aiml-sql-databases-l2-04          # the next free id per level; folder name = id
chapter: 6
level: 2
module_id: aiml_python_data.sql_databases.course_advanced_sql_part_1_of_2
objective: Find rows with no match using LEFT JOIN … IS NULL
cognitive_action: apply
concept: anti_join                         # checked by validate.py (see 5.2)
title: "Case file 6: The silent members"
story_md: |
  Team **Gradient Descent** jumped 39 places overnight. Five people are on that team…
task_md: |
  Return `name, branch` for every member of team_id **T-117** who has never made a submission.
columns: [name, branch]
ordered_rows: false
reference: |
  SELECT m.name, m.branch
  FROM members m
  LEFT JOIN submissions s ON s.team_id = m.team_id AND s.student_id = m.student_id
  WHERE m.team_id = 'T-117' AND s.sub_id IS NULL
traps:
  - why: INNER JOIN can't find missing rows
    sql: SELECT m.name, m.branch FROM members m JOIN submissions s ON … WHERE m.team_id='T-117'
  - why: NOT IN with a NULL in the subquery returns nothing
    sql: SELECT name, branch FROM members WHERE team_id='T-117' AND student_id NOT IN (SELECT student_id FROM submissions)
hints:                                     # shown one at a time after a wrong run (phase 5), never the answer
  - Start from members, because you're looking for people, not submissions.
  - Which join keeps a member even when there's nothing to match?
```

Each chapter's statement is built as: **Case so far** (from `case.yaml`'s recap for that chapter), then
`story_md`, then the **task**, then the **tables** (schema with types and 3 sample rows each, generated from the
sample data), then **"Return exactly these columns: …"**.

---

## 5. Generating and checking

### 5.1 The world generator (`world.py`, deterministic)

- `build(seed, variant)` returns `{table: rows}`. `variant` is `"sample"` or `"hidden"`. The seed is fixed per
  case and per variant, so the same CSVs come out every time.
- **Planted rows** are the facts of the story: the suspect, the 08:47 access, the team's jump. They're inserted
  the same way in both variants, so the statements can name them.
- **Noise:** realistic background rows from the seeded random generator, with different amounts and values
  per variant.
- **Decoys:** each chapter's traps get the planted rows they need to fail. The hidden variant gets extra
  ones (another boundary row, another NULL, another tie).
- **Size limits:** under 300 KB of CSV per variant, so the whole case stays far below the 4 MB per job.
  The sample data is the same data the student sees in the editor.

### 5.2 The validator (`validate.py`)

For each chapter, on both variants, in DuckDB with the same lockdown settings as the runner:

1. **The reference runs** and returns 1–50 rows (the finale may return exactly 1), with the declared columns.
2. **Answers differ between variants.** The hidden result is not the sample result, so a hard-coded answer
   fails.
3. **Every trap fails.** Each trap's result differs from the reference on at least one variant, and on the
   sample for at least half the traps, so the student can see the mistake while practising.
4. **The concept is really used.** The reference query is parsed (DuckDB's `json_serialize_sql`, or `sqlglot`
   as a dev dependency) and must contain its concept's node: a window function with `PARTITION BY`, a LEFT
   JOIN, `HAVING`, a CTE, and so on. A level-3 chapter whose reference is just a plain GROUP BY is rejected.
5. **The query is portable.** The reference also runs under `sqlglot`'s Postgres dialect round-trip, which
   catches DuckDB-only syntax.
6. **The statement is consistent.** Every table and column named in `task_md` exists, and every planted
   value it names (ids, dates) appears in both variants.

Any failure prints the chapter, the check and the differing rows, and exits non-zero. `build.py` writes task
folders only when everything passes.

### 5.3 Drafting chapters with the model (offline)

The plot outline (sections 3.1 and 3.2) is ours. For each chapter, the model gets the schema, the
"case so far", the concept and level, and the planted facts. It drafts `story_md`, `task_md`, the reference
query, 2–3 traps and 2 hints. This is a loop:

```
draft ──▶ validate.py ──fail (error text + differing rows)──▶ redraft  (max 4 rounds, then a person fixes it)
                │
               pass ──▶ human review in the PR (story reads well, the task is unambiguous)
```

When a trap passes, the usual fix is a decoy row in `world.py`, not a different query. The model can propose
one, but `validate.py` is still the only judge. This can run as a small LangGraph graph or as a plain Python
loop. A loop is enough for 18 chapters.

### 5.4 Checks before appending (the same bar as the earlier appends)

1. `append_practicals.py --dry-run` passes: ids, topic and module, difficulty, rubric 100, no CRLF.
2. `make grader`, then grade every reference solution through the real grader: **all 100**.
3. **Every trap through the real grader scores below 100**, which confirms 5.2 in the real runner.
4. **Blind solve:** a separate agent gets only the statement and the sample CSVs (no reference, no traps) and
   solves each chapter. It must reach 100. Where it doesn't, the statement is unclear, so fix the statement,
   not the grader.
5. The written items go through `append_written.py`, with the existing blind second-marker check.

---

## 6. Showing the story

The bank and mastery need nothing new. The story view needs:

- **Seed record:** an optional top-level `story` object on each chapter's record:
  `{"case_id": "leaderboard_leak", "case_title": "The Leaderboard Leak", "chapter": 6, "chapters": 9}`.
  `append_practicals.py` copies it from `question.yaml`. `questions_to_seed.record` passes it through when
  present.
- **API:** the `questions` table gets a nullable `story` JSON column (one migration), filled by
  `api.questions.sync`. `GET /api/practice/cases` lists the cases with each chapter's status for the student
  (not started, tried, solved), taken from their existing attempts. No new tables.
- **Web:**
  - `/practice/cases` is a "case board": the chapters as a row of cards, solved ones showing the clue they
    revealed (from `case.yaml`), and the next one highlighted. Chapters can be opened in any order, but the
    board nudges the student to go in order.
  - `practice/question.tsx`: when `q.story` exists, show a "Case file 6 of 9" header, the "Case so far"
    box, and a **Next chapter** button after a pass. The editor, Run and Submit are unchanged.
  - Topic and Mastery pages: the SQL topic's Practise button can open the case board.
- **Circles (optional):** "case of the week". Members race through the same case, and the circle's websocket
  sends "X solved chapter 4". It reuses the existing attempts, so there's nothing new to grade.

---

## 7. Phases

| Phase | Work | Done when |
|---|---|---|
| **0. Tooling** | `part-b/lib` (`world.py` helpers, `validate.py`, `build.py`) and one throwaway 2-chapter case | validator rejects a planted bad chapter (trap passes, wrong concept, DuckDB-only syntax) |
| **1. Remove** | `append_practicals.py --remove` the 4 AI-ML code/notebook SQL items and the 3 CS50 `sql` items (including the INSERT one that can't pass) | grader restarts clean; topic still has MCQs and written items, so no empty rung errors |
| **2. AI-ML case** | world + 9 chapters + 7 rewritten written items; checks 5.2–5.4 | references 100, traps < 100, blind solve 100, written examples agree |
| **3. SDE case** | same for "The Placement Leak" + 1 written item | same |
| **4. Story view** | `story` field, migration, `/api/practice/cases`, case board, chapter header | a student can play 1→9 in order; picking a chapter from a module check also works |
| **5. Hints** | after a wrong run, code compares the sample result (row count, missing/extra columns, duplicates, NULLs) and picks the matching hint from `hints[]`; optionally `feedback.py` rewords it. Never the reference, never hidden data | hints never quote the reference (test); grading unchanged |
| **6. Docs** | update `docs/assessment/question-bank.md` ("Added …" entry, counts) and `docs/assessment/mastery-checks.md` (rung-3 counts) | |

Phases 1 and 2 should land together, so the AI-ML SQL topic never has an empty rung 3. Phase 1's removal of
the broken INSERT item can land on its own straight away.

## 8. Risks and how they're handled

| Risk | Handling |
|---|---|
| Chapters served out of order don't make sense | "Case so far" in every statement; facts pass as planted values, never as the student's earlier answers |
| A statement is ambiguous, so correct queries fail | Output columns named exactly; blind-solve check; ties broken explicitly in the task ("ties: lower team_id first") wherever `ordered_rows` |
| Float noise in averages | `abs_tol: 0.01` and "round to 2 decimals" in the task |
| A trap only fails on hidden data, so the student can't see why | Validator requires at least half the traps to fail on the sample too |
| Re-running `questions_to_seed.py` drops appended items | Already true for all appends (`question-bank.md`); re-append from `questions-generator/part-b/out/` with one command |
| `/data` holds the built seed | Sources live in `questions-generator/part-b/`; the seed is rebuilt from them and committed with `data/` |
| Story names look like real people | Generated names from a fixed fictional list; no real institute, company or person names |

## 9. Later (not in this plan)

- **DML chapters** (INSERT, UPDATE, DELETE): needs the runner to run the student's statement and then a
  checker SELECT from the challenge. That's also the right way to bring back an "add a row" task.
- **More cases** for other domains' data topics, such as a CBF ledger audit or a Chemical plant-sensor log,
  built with the same `lib/`.
- **Generated variants:** a third dataset seed per retry, so a retried practical isn't the same data. This
  needs `DATASET_GROUPS` to allow more than one hidden group.
