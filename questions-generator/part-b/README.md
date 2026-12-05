# SQL story case generator

Builds the SQL practicals that run as detective cases: each case is a story told over 9 chapters, and each chapter
is one SQL query that finds the next clue (docs/sql-game/sql-story-questions.md). Today there are two cases,
`leaderboard_leak` (AI-ML) and `placement_leak` (SDE), so 18 practicals plus their written debriefs.

Every chapter is checked before a task folder is written. The reference query must run on both datasets, every
trap query must give a different result, and the query must use the chapter's concepts. `e2e` then runs the built
folders through the grader's own loader, the executor's SQL kernel and the grader's facts.

## Inputs and outputs

```
part-b/
├── cases/                          input, in git: one folder per case, written by hand
│   └── <case>/
│       ├── case.yaml               id, title, topic, intro, what each table and column means
│       ├── world.py                build(variant): the planted facts (same in both datasets) and the noise (different)
│       ├── chapters/NN.yaml        one practical each: story, task, output columns, reference SQL, traps, hints, concepts
│       └── written.json            the debriefs (written items), in append_written.py's format
├── stories.py                      the command line: check, build, show, sql, dump, grade, e2e
├── lib/                            world.py (tables, seeded names and times), validate.py, build.py, e2e.py
└── out/                            output, gitignored: written by `stories.py build`, one folder per chapter
    └── sql-core-sql-querying-lN-NN/
        ├── statement.md            the case so far, the story, the task, the columns, each table's types and 3 rows
        ├── question.yaml           the bank record, with `story`: the case, the chapter's text, its clue, hints and traps
        ├── challenge.yaml          for the grader: submission format, engine, grading and rubric
        ├── datasets/{sample,hidden}/<table>.csv
        ├── expected/{sample,hidden}.csv
        ├── starter/<table>.csv     the sample data the student sees
        ├── reference/solution.sql
        └── editorial.md
```

`cases/` is small and written by hand, so it stays in git; `out/` is rebuilt from it at any time. The folders in
`out/` go into the seed (`data/kb/questions/`, stored outside git with the rest of `/data`) through
`apps/api/scripts/append_practicals.py`, and `written.json` through `append_written.py`.

## Run

The code imports `api.stories` and loads `apps/grader` and `apps/executor`, so it runs with the API's environment.
From this folder:

```sh
uv run --project ../../apps/api python stories.py check [CASE ...] [--chapter N ...]   # validate, write nothing
uv run --project ../../apps/api python stories.py build [CASE ...]                     # validate, then write out/<id>/
uv run --project ../../apps/api python stories.py e2e                                  # out/ through the real grading code
uv run --project ../../apps/api python stories.py show CASE N                          # a chapter's reference result on both datasets
uv run --project ../../apps/api python stories.py sql CASE VARIANT "SELECT ..."        # run a query on a case's data
uv run --project ../../apps/api python stories.py dump CASE VARIANT DIR                # write a dataset's CSVs to DIR
uv run --project ../../apps/api python stories.py grade DIR                            # grade DIR/<question id>.sql on both datasets
```

Then append to the seed, from `apps/api` (after `questions_to_seed.py`, as for every append):

```sh
uv run python scripts/append_practicals.py ../../questions-generator/part-b/out/sql-core-*
uv run python scripts/append_written.py ../../questions-generator/part-b/cases/*/written.json
```

The validator's tests are in `apps/api/tests/test_sql_story_validator.py`.
