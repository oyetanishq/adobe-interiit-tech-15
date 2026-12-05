# Question bank: one JSON seed, stored in the database, used by the API and the grader

## In short

Questions live in **`data/knowledge_base/questions/<domain>.jsonl`**, one complete question per line. That file is the only
source. Two things are made from it:

```
question generator out/  ──(scripts/questions_to_seed.py)──▶  data/knowledge_base/questions/*.jsonl
                                                                   │
                          ┌────────────────────────────────────────┴──────────────────────────┐
              API startup: api.questions.sync                          grader startup: grader_core.seed
                          ▼                                                                    ▼
                Postgres `questions` table                         challenge folders in a private temp folder
     (the API reads this: statement, options, answers)          (the grader's own copy; it makes no outside calls)
```

## Decisions

1. **The seed is JSON, and each record is complete.** Besides what a student sees (title, statement, options,
   level, languages), a record holds what stays on the server (the MCQ answer and explanation, a written task's
   marking guide). A practical also holds `grading`: the **grading rules** (`challenge`: rubric, time and memory
   limits, submission formats) and **every file the grader needs** (test cases, datasets, expected outputs,
   reference and starter files). Text files are kept as text; anything else as base64.
2. **The API reads the database.** At startup `api.questions.sync` writes the seed into the `questions` table,
   only the rows whose content hash changed, and removes questions the seed no longer has. A missing seed folder
   changes nothing. `api.bank` reads the table, so every feature (quizzes, module checks, the skill check, timed
   sets, mastery) uses it unchanged.
3. **The grader reads the same seed files.** It runs locked down and makes no outside calls, so it gets no
   database access. It is given the seed folder (compose mounts `data/knowledge_base/questions` at `/questions`; on Cloud Run
   `deploy/cloudrun/Dockerfile.bank` copies it into the image) and, at startup, unpacks each practical's rules and
   files into the challenge folders it grades from, in a private temporary folder (`grader_core/seed.py`).
4. **Versions keep the two in step.** Each record has a content hash; the converter gives a changed question
   version + 1 and keeps the version of an unchanged one. The grader reports the version of its copy, and the API
   refuses to grade against a different one ("This task was updated…") instead of grading the wrong task.
5. **The engine stays free of the database.** Which topics have a hands-on task is read from the seed files.
   With `QUESTIONS_SOURCE=seed` the bank also reads the files directly; the tests use that when they run
   without a database.

## What is in it now (2 Dec 2026)

2,127 approved questions from the question generator: 1,638 multiple-choice, 194 written, 295 practicals. They
cover 137 topics (AI-ML 76, SDE 21, Chemical 20, CBF 20), about 16 each. Every one matches a roadmap topic.
Questions turn on by themselves where they exist: module checks, quizzes, hands-on tasks and the onboarding skill
check. Topics without questions keep "mark it done", and Mastery shows no Practise button for them.

**Added 3 Dec 2026:** 1,082 AI-ML multiple-choice questions written from topic and module titles
(`scripts/append_questions.py`), so every AI-ML topic has at least 8 per level (eigendecomposition level 3 has
7). 485 carry a `module_id`. Each one was answered blind by a separate agent; disagreements were fixed or
dropped. The seed now holds 3,516 items, 2,720 of them MCQs.

**Added 3 Dec 2026:** 120 AI-ML hands-on tasks (70 code, 50 notebook, no manual or written ones) written from topic names and descriptions (`scripts/append_practicals.py`), so every AI-ML topic has at least one practical at each level 1–3. Every reference solution scores 100 in the grader, and a separate agent solved each task from its statement, data and samples alone, also scoring 100; statements were clarified where it hit a gap. The seed now holds 3,636 items, 722 of them practicals.

**Added 3 Dec 2026:** 485 AI-ML written items (`scripts/append_written.py`), written from topic names, descriptions and module titles. Each topic gets one per module, at the top of that module's level band, plus three level-3 re-checks; 205 carry a `module_id` (the rest are re-checks, or modules whose title names no concept). Every item has 2–4 criteria with 2 checks each and three example answers (strong, middle, weak) with the checks each earns. A separate agent marked the examples blind, without labels or found lists; 39 items where it disagreed were reworded and marked blind again until they agreed. AI-ML now has 589 written items, at least 3 at level 3 in every topic. The seed now holds 4,121 items.

**Changed 4 Dec 2026 (docs/roadmap/shared-skills.md):** 84 questions moved to two shared topics in a new file,
`data/knowledge_base/questions/core.jsonl`: `core_programming.python_basics` and `core_data.sql_querying` (50 MCQs, 24
written, 10 practicals). They come from AI-ML's SQL topic, SDE's two beginner Python topics, the basics part of
AI-ML's P4E topic, and SDE's query-writing SQL items. Each moved record has a new hash and version, so restart the
grader. `scripts/apply_shared_topics.py` does the move and is idempotent; `questions_to_seed.py` runs it after a
rebuild, so the generator's per-domain tags don't bring the old topics back.

**Changed 5 Dec 2026 (docs/assessment/sql-game/sql-story-questions.md):** `core_data.sql_querying`'s practicals are now 18 SQL
story chapters, two cases of nine ("The Leaderboard Leak", "The Placement Leak"), 6 per level, each a
`software: sql` practical graded by the SQL runner on a sample and a hidden dataset. They replace 7 items that
didn't run SQL or couldn't pass (3 Python programs, 1 notebook, CS50's 3 `favorites` queries including an INSERT
the SELECT-only runner always refused). The 8 written SQL items (7 core, 1 SDE `databases_and_sql`) were rewritten
as debriefs set in the same cases, same concepts and levels. Chapter records carry a `story` object (case,
chapter, clue, hints) that the case board and hints use; students never receive the clue or hints before
solving. Sources are in `questions-generator/part-b/` (in git); rebuild and re-append with the commands in
that doc's section 0. Every reference gets full marks through the grader's own loader, runner and facts, every
trap query loses the rows marks, a blind agent solved all 18 from the statements alone, and a blind marker
agreed with the written items' example marks. The seed now holds 4,132 items, 733 of them practicals.

**Added 5 Dec 2026 (docs/assessment/practice-library.md):** the Practice page lists every item, with search and filters. MCQs
the student hasn't met are listed but asked only in a check; met ones can be reviewed and answered again as practice.

**Added 6 Dec 2026 (docs/sim-practicals/README.md):** 18 Chemical practicals for the three graders that had none,
two per level each: 6 DWSIM flowsheets (`chemical_simulation.steady_state_flowsheet_simulation`), 6 FreeCAD parts
(`chemical_design.equipment_cad`, a new topic on the design track) and 6 OpenFOAM cases
(`chemical_cfd.cfd_setup_openfoam`, `chemical_cfd.cfd_flow_cases`). Built by `questions-generator/part-d/`: every
reference scores 100 in the real engine, and each task has a wrong answer that loses the marks it should. The
reference files go into the seed as base64. The seed now holds 4,150 items. Restart the grader.

**Gap:** AI-ML is nearly complete (Foundations 9 of 12 topics). The other domains' Foundations tracks are thin:
SDE 3 of 14, CBF 2 of 9, Chemical 2 of 15. Generating for those next would make the skill check and the module
checks cover the start of every roadmap.

## How to

| Task | Command |
|---|---|
| New or changed questions from the generator | `cd apps/api && uv run python scripts/questions_to_seed.py` (writes `data/knowledge_base/questions/` and `report.md`) |
| Load them into the database | restart the api (it syncs at startup) |
| Give the local grader the new questions | `make grader` (restarts it; it reads the seed at startup) |
| Deploy | Commit and push `data/`, then the deploy workflow (the grader image gets its folders at build) |

Edit the seed through the converter, not by hand: each record's hash and version come from it.

**Questions written outside the generator.** `apps/api/scripts/append_questions.py --topic <topic_id> FILE.json`
appends MCQs written from a topic's name, description and module titles (no lesson content) straight to
`data/knowledge_base/questions/<domain>.jsonl`. It checks each one (4 distinct options, one answer, level 1–3, a
`module_id` of that topic, no repeated title), spreads the answers over A–D, gives the next free id and writes
the hash. These records carry `module_id` (or null) and `sources: ["written …"]`. **Caution:** running
`questions_to_seed.py` rebuilds `<domain>.jsonl` from the generator's bank, so it drops them; re-append after it.

`apps/api/scripts/append_practicals.py TASK_DIR…` does the same for hands-on tasks in the generator's bank layout (`question.yaml`, `challenge.yaml`, statement, cases or data, reference). It checks ids, topic and module, difficulty, that rubric marks sum to 100, that every tolerance check has a tolerance, and that no file has CRLF line endings; `--remove ID…` takes tasks out again. Restart the grader afterwards so it picks them up.

`apps/api/scripts/append_written.py FILE.json… [--dry-run]` appends written items (title, task, criteria with checks, three marked examples) as `manual-<domain>-<topic>-l<level>-NN` records. It checks topic and module, 2–4 criteria with exactly 2 checks each, that the strong example earns every check, the middle some and the weak at most a quarter, and that the title is new in its topic; it writes nothing if any item fails. `--remove ID…` takes items out.

**Levels.** A question's `level` (1–3) is difficulty inside its topic. Which levels a quiz may ask comes from
the module's position in its topic (`api/question_levels.py`, docs/assessment/mastery-checks.md §2.2), not the module's
own level, which is the topic's depth in the domain.

## Files

- `apps/api/scripts/questions_to_seed.py`: bank folders (the generator's layout) → seed JSON, versions, report
- `apps/api/scripts/append_questions.py`: MCQs written outside the generator → appended to the seed
- `apps/api/scripts/append_practicals.py`: hands-on tasks written outside the generator → appended to the seed
- `apps/api/scripts/append_written.py`: written items written outside the generator → appended to the seed
- `apps/api/src/api/question_levels.py`: which levels a quiz may ask, and the seeded pick
- `apps/api/src/api/questions.py`: `records`, `sync` (seed → table)
- `apps/grader/core/src/grader_core/seed.py`: the grader's reader (seed → its challenge folders)
- `apps/api/src/api/bank.py`: the bank the API uses, read from the table
- `apps/api/src/api/library.py`: the Practice page's list of every question, its search and filters (docs/assessment/practice-library.md)
- `apps/api/src/api/grader.py`: `check_version` before every graded submission
- `apps/api/src/api/migrations/versions/0032_questions.py`: the table
- `apps/api/tests/test_question_seed.py`: the seed is complete, the grader loads it, versions, sync, version check
