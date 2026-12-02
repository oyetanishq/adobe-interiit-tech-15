# Question bank: one JSON seed, stored in the database, used by the API and the grader

## In short

Questions live in **`data/seed/questions/<domain>.jsonl`**, one complete question per line. That file is the only
source. Two things are made from it:

```
question generator out/  ──(scripts/questions_to_seed.py)──▶  data/seed/questions/*.jsonl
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
   database access. It is given the seed folder (compose mounts `data/seed/questions` at `/questions`; on Cloud Run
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

**CSES Problem Set** (`cses.jsonl`, from `scripts/cses_to_seed.py`): 307 graded coding practicals in C++ or Python,
in eight SDE "Data structures and algorithms" topics (competitive programming practice 128, number theory 50,
sorting and searching 41, graphs 27, dynamic programming 22, strings 16, trees 15, shortest paths 8). Each has the
CSES examples as sample tests and the 10 smallest official hidden tests. Left out: 76 problems that need their own
checker program, 6 interactive ones, and 11 whose every hidden test is over 256 KB. Statements are CC BY-SA 4.0
and link back to cses.fi.

**Gap:** AI-ML is nearly complete (Foundations 9 of 12 topics). The other domains' Foundations tracks are thin:
SDE 3 of 14, CBF 2 of 9, Chemical 2 of 15. Generating for those next would make the skill check and the module
checks cover the start of every roadmap.

## How to

| Task | Command |
|---|---|
| New or changed questions from the generator | `cd apps/api && uv run python scripts/questions_to_seed.py` (writes `data/seed/questions/` and `report.md`) |
| New or changed CSES problems | `cd apps/api && uv run python scripts/cses_to_seed.py` (reads `../adobe-final-boss/questions-for-kb/bank`, writes `cses.jsonl`) |
| Load them into the database | restart the api (it syncs at startup) |
| Give the local grader the new questions | `make grader` (restarts it; it reads the seed at startup) |
| Deploy | `deploy/cloudrun/upload-data.sh`, then the deploy workflow (the grader image gets its folders at build) |

Edit the seed through the converter, not by hand: each record's hash and version come from it.

## Files

- `apps/api/scripts/questions_to_seed.py`: bank folders (the generator's layout) → seed JSON, versions, report
- `apps/api/scripts/cses_to_seed.py`: the CSES export → graded coding practicals (`cses.jsonl`)
- `apps/api/src/api/questions.py`: `records`, `sync` (seed → table)
- `apps/grader/core/src/grader_core/seed.py`: the grader's reader (seed → its challenge folders)
- `apps/api/src/api/bank.py`: the bank the API uses, read from the table
- `apps/api/src/api/grader.py`: `check_version` before every graded submission
- `apps/api/src/api/migrations/versions/0032_questions.py`: the table
- `apps/api/tests/test_question_seed.py`: the seed is complete, the grader loads it, versions, sync, version check
