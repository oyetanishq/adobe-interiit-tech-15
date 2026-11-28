# Plan: Python, SQL (DuckDB) and Python notebooks

> **Status (2026-11-28): all four phases are built.**
> - **Phase 2:** 243 of the 251 coding tasks accept Python. Their Python references were translated from the C++ ones by the LLM, and kept only if they passed every hidden test in the Python sandbox. The other 8 (heavy dynamic-programming and graph tasks) stay C++ only: no Python solution ran within 3× the C++ time limit.
> - **Phases 3 and 4:** the bank has one SQL task (`databases_sql.sql_queries`) and one notebook task (`programming.io_files_errors`), copied from `data/bank/templates/sql` and `templates/notebook`. More tasks are a content job, not a code job.
>
> **Where the build differs from the plan below:**
> - **`cpp.tests` has no alias.** Finished results are stored with their report, so old attempts render without it.
> - **SQL queries have no address-space limit.** DuckDB's allocator breaks under one, so DuckDB's own `memory_limit` applies instead, with spilling to disk turned off.
>
> The details are in `apps/executor/README.md`, `apps/grader/README.md` and `data/bank/README.md`.

This plan adds three kinds of coding practice next to C++, in four phases. Each phase ships on its own, and each one builds on the one before it.

| Phase | What students get | New container |
| --- | --- | --- |
| 1. Python executor | Nothing visible yet: a Python sandbox that the grader can use | `executor-python` (Python 3.12 + DuckDB) |
| 2. C++ **or** Python | Every C++ coding task can also be solved in Python | none |
| 3. SQL tasks | Write a SQL query against a small dataset | none (DuckDB runs inside `executor-python`) |
| 4. Notebook tasks | Write Python in notebook cells (pandas, plots) | none (same image) |

The key idea is **one new container that does all three**. DuckDB is a Python library (`pip install duckdb`), not a server, so "run SQL" just means "run a small Python script that opens DuckDB". A notebook is also just Python code split into cells. So we build one Python image well, and phases 3 and 4 only add new *runner scripts* and *grading rules*.

---

## Before you start: how a C++ task is graded today

Read this first, because every phase copies this flow. Follow one submission:

```text
web editor ──► apps/api ──► grader-api ──► /jobs/cpp/inbox/<token>/ ──► executor-cpp
 (question.tsx)  (routes/     (Flask)        (a shared volume)           (no network, runs the code,
                 practice.py)                                             writes model.json)
                                                                               │
web shows the report ◄── apps/api polls ◄── Redis ◄── grader-coordinator ◄────┘
                                                        (compares outputs, applies the rubric)
```

1. **The bank describes the task.** Each question is a folder in `data/bank/questions/<id>/`. Look at the C++ template in `data/bank/templates/cpp/`:
   - `question.yaml`: what the website shows (title, skill, topic, `software: cpp`).
   - `challenge.yaml`: how to grade it: the engine limits (`engine:`), the facts module (`facts: cpp.tests`) and the `rubric:` (marks per criterion).
   - `cases/<group>/N.in` and `N.out`: the test inputs and expected outputs. The `sample` group is shown to students. `basic` is hidden.
2. **The api forwards the code.** `POST /questions/{qid}/code` in `apps/api/src/api/routes/practice.py` sends it to the grader as `solution.cpp`. It refuses anything that isn't `software: cpp`.
3. **The grader api queues a job.** `apps/grader/api/app/routes/submissions.py` checks the upload (`grader_core/validation.py`). It then writes a job folder for the engine named by `software` (`/jobs/cpp/inbox/<token>`). The job holds the code and the **test inputs only**.
4. **The executor runs it.** `apps/executor/executor.py` picks up the job and calls the engine's runner, `apps/executor/engines/cpp/run.py`. The runner compiles, then runs the program once per test, as an unprivileged user with time and memory limits (`sandbox.py`). It writes what happened to `model.json`: the stdout, the time and the status of each test.
5. **The coordinator grades it.** The coordinator turns `model.json` into *facts* (`grader_core/facts/cpp.py`), for example `cpp.compiled = true` and `tests.basic = 14/15`. It then scores the rubric with generic *checks* (`is_true`, `fraction` and so on).

> **The golden rule:** the executor runs untrusted student code, so it **never sees the expected answers**. It only reports what the code printed. The coordinator, which is trusted, does all the comparing. Every phase below has to keep this rule.

Words you will see:

| Word | Meaning |
| --- | --- |
| **engine / software** | Which executor container runs the job (`cpp`, `dwsim`, …). It is also the folder name under `/jobs/`. |
| **runner** | The script in `apps/executor/engines/<engine>/` that actually runs a submission. |
| **model.json** | What the runner measured. It is untrusted data. |
| **facts module** | Code in the coordinator that turns `model.json` into named facts. |
| **check** | A generic rule, such as "this fact is true" or "this fraction of tests passed", that awards marks. |

---

## Phase 1: a Python executor

**Goal:** an `executor-python` container that can run a `.py` file on test inputs, exactly like `executor-cpp` does for C++. No website changes yet.

### What to build

1. **`apps/executor/Dockerfile.python`.** Start from `python:3.12-slim`, and copy how `Dockerfile.cpp` is laid out:
   - Install **pinned** libraries that students may import: `duckdb`, `pandas`, `numpy`. Pin exact versions in a `requirements-python.txt` so grading never changes under students.
   - Create the `sandbox` user (uid 10002), `/jobs` and the same `ENV` block (`EXECUTOR_ENGINE=python`, `ENGINE_CMD=...`, `SANDBOX_USER=sandbox`).
   - Delete what students don't need: pip, `ensurepip`, `idlelib` and the `test` package. This keeps the image small and removes `pip install` as a tool for students.
   - End with a **smoke test**, as `Dockerfile.cpp` does: run `apps/executor/smoke/python/solution.py` on `sample.in` through the real `executor.py`, and assert the status is `ok`.
2. **`apps/executor/engines/python/run.py`.** Copy `engines/cpp/run.py` and remove the compile step. For each test, run `python3 -I -B main.py` with the input as stdin.
   - `-I` (isolated mode) ignores `PYTHONPATH` and the user's site folder, so students can't plant modules.
   - `-B` stops Python from writing `.pyc` files.
   - Do a **syntax check** first, with `python3 -m py_compile main.py` in the sandbox. Report it as `"compiled": true/false` with the error message, so the C++ "Compiles" rubric line still makes sense.
   - Set `OMP_NUM_THREADS=1` and `OPENBLAS_NUM_THREADS=1`, so numpy doesn't start a thread per CPU and hit the process limit.
3. **`docker-compose.yml`.** Add `executor-python` using the shared `<<: *executor` block (no network, read-only, limits). Give it a `/tmp` tmpfs like the C++ one.
4. **Grader.** Add `"python"` to the `Software` list in `grader_core/challenges.py`, and to `APP_NAMES` in `evaluator.py`. The job queue creates one folder per engine. Today it builds that list from the challenges' `software` values (`api/app/__init__.py` and `api/coordinator/main.py`). Phase 2 changes this to "every language any challenge accepts", so `python` gets a folder.

### Why Python needs different time limits

Python runs roughly 10–50× slower than C++ on the same algorithm. If we reuse the C++ time limit of 1 second, correct Python solutions will fail for being slow, not for being wrong. Python also uses more memory per number. So the runner applies a **per-language multiplier**: time × 3 and memory + 128 MB to start with. A challenge can override these (see Phase 2). We tune the numbers by running every reference solution (step 3 of Phase 2) and checking that none of them come close to the limit.

### How to know it works

- `docker compose build executor-python` passes. The smoke test inside the build is the real test.
- A test in the style of `apps/executor/smoke` shows that each of these is reported correctly and doesn't crash the executor:
  - an infinite loop (`while True: pass`) → `time_limit`
  - allocating a huge list → `memory_limit`
  - `import socket; socket.create_connection(("1.1.1.1", 80))` → fails, because there is no network
  - `open("/jobs/...")` → permission denied
- The image size is written down in `apps/executor/README.md` (expect about 250–300 MB).

---

## Phase 2: let students pick C++ or Python

**Goal:** on every coding task, the editor has a **C++ / Python** switch. We reuse the existing 251 C++ tasks: the inputs and outputs are the same, and only the language changes.

### The big decision: one task, many languages

We do **not** copy each C++ question into a Python question. A task's tests (`cases/`) don't care which language produced the output, so one question can accept several languages. We add one field to `challenge.yaml`:

```yaml
software: code            # was: cpp. "code" means "a stdin/stdout coding task"
languages: [cpp, python]  # which languages this task accepts
facts: code.tests         # was: cpp.tests
engine:
  time_limit_s: 1         # the C++ limit; Python gets the multiplier from Phase 1
  memory_mb: 512
  python:                 # optional, per-language override
    time_limit_s: 4
```

The grader then sends the job to the **engine for the chosen language** (`/jobs/cpp/...` or `/jobs/python/...`), not to `software`. The same goes for the job-queue folder list in the grader api and the coordinator: build it from the challenges' `languages`, falling back to `software`.

### What to change, layer by layer

1. **Bank (`data/bank`).**
   - Update the C++ template and write a one-off script that rewrites all 251 `challenge.yaml` files to `software: code` and `languages: [cpp, python]`.
   - Add `reference/solution.py` to the template.
   - For the 251 generated tasks, generate Python reference solutions with an LLM, then **keep only the ones that pass every hidden test**. A task without a passing Python solution keeps `languages: [cpp]` until someone writes one. This way the website never offers Python on a task we haven't proven is solvable in Python within the limit.
2. **Grader core.**
   - Rename the facts module `facts/cpp.py` to `facts/code.py`. Make it read the language from `model.json`, so it says "Compiled with g++ 14" or "Syntax OK (Python 3.12)".
   - Keep the old `cpp.tests` name as an alias, so old results still render.
   - In `validation.py`, accept `.py` files (the same UTF-8 text check as `.cpp`).
3. **Grader api.** `POST /submissions` gets a new optional `language` field. It must be one of the challenge's `languages`, and it defaults to the first one. That language picks the executor folder.
4. **Learning Buddy api.**
   - `routes/practice.py`: `CodeIn` gets `language: "cpp" | "python"`. The `software != "cpp"` guard becomes "software is `code` and the language is allowed". The file is sent as `solution.cpp` or `solution.py`.
   - **Database:** a new Alembic migration adds `attempts.language text` (null for old rows), so we can later show "solved in Python".
   - `bank.py`: `PRACTICAL` gains `code`, and `Question` exposes `languages`.
5. **Web.**
   - `pages/practice/question.tsx`: add a C++ / Python toggle above the editor. The header shows `solution.cpp` or `solution.py`. The upload hint follows the language.
   - `components/code-editor.tsx`: load `@codemirror/lang-python` when Python is picked.
   - Save code per language in the browser, under the key `${q.id}:${language}`, so switching back doesn't lose work.
   - Remember the student's last chosen language as their default.

### How to know it works

- Every task that lists `python` has a reference solution that scores 100/100 through the real stack. Add a script that submits every reference and reports any that don't.
- A wrong Python answer gets "wrong answer" on the right test, exactly like C++.
- Old C++ attempts still show their reports.

---

## Phase 3: SQL tasks (DuckDB)

**Goal:** a new task type in which the student writes **one SQL query**, and we compare its result table with the expected table.

### How it runs

There is no database server. The runner `apps/executor/engines/sql/run.py` runs inside the **same `executor-python` image** and does the following:

1. Starts a fresh **in-memory** DuckDB: `duckdb.connect(":memory:")`, with `SET threads=1` and a memory limit.
2. Loads the task's dataset: the CSV or Parquet files shipped with the question in `data/bank/questions/<id>/dataset/`. These files are inputs, not answers, so the executor may see them.
3. **Locks DuckDB down before running student SQL.** This is the most important step:

   ```sql
   SET enable_external_access = false;  -- no reading or writing files or URLs from SQL
   SET lock_configuration = true;       -- the student can't undo the line above
   ```

   Without this, a query like `SELECT * FROM read_csv('/etc/passwd')` would work.
4. Runs the student's query, then writes the first N rows (for example 1,000) as `columns` and `rows` into `model.json`. If the query fails, it writes the error message instead.

The student's text must be **one `SELECT` (or `WITH … SELECT`) statement**. The runner rejects anything else, using DuckDB's own parser rather than a regex.

### How it's graded

A new facts module, `facts/sql.py`, compares the result with `expected.csv`. The expected file lives with the challenge and stays in the coordinator, per the golden rule. The comparison:

- Column names: compared case-insensitively. Column order is ignored unless the task says otherwise.
- **Row order is ignored, unless** the task says `ordered: true` (for "sort by …" questions).
- Numbers use the same tolerance rules as C++ outputs.

The facts it produces are: `sql.runs` (the query ran without error), `sql.columns_match`, `sql.rows_match` and `sql.row_count`. The rubric then gives, for example, 10 marks for running, 20 for the right columns and 70 for the right rows.

**Hidden tests for SQL:** a query can be "right" on the sample data by accident, for example by hard-coding a value. So, like the C++ `cases/` groups, a task can ship **two datasets**: `sample` (shown) and `hidden`. The runner executes the query once per dataset.

### What else changes

- `data/bank/templates/sql/`: one complete example task, as with the other engines.
- `challenges.py`: add `sql` to `Software`. The job goes to the `python` executor folder but uses the SQL runner (add `runner: sql` to the job params).
- Web: the same editor, with `@codemirror/lang-sql`. The result is shown as a small table: your rows next to the expected sample rows.
- Roadmap: tag the SQL tasks with the database skill and topics in the knowledge base (`data/seed/roadmap`), so they appear on the right roadmap nodes.

### How to know it works

- The template's reference query scores 100.
- `read_csv('/etc/passwd')`, `COPY … TO`, `INSTALL httpfs`, `ATTACH` and `SET enable_external_access = true` are all refused.
- A query that returns ten million rows is cut off at the limit and doesn't run the executor out of memory.

---

## Phase 4: Python notebook tasks

**Goal:** tasks such as "clean this dataset and compute the average delay per airline", answered in notebook-style cells, with pandas available.

### Keep it simple: no Jupyter server

A real Jupyter setup needs a kernel process and a live websocket, which is a lot of moving parts. Instead:

- **In the browser:** show a list of cells, each one a small code editor (the CodeMirror editor we already have), with *Add cell* and *Delete cell* buttons. Save it in the same shape as an `.ipynb` file, so students can also upload one made in Jupyter or Colab.
- **To grade it:** the runner `apps/executor/engines/notebook/run.py` (in the same `executor-python` image):
  1. Reads the `.ipynb` as JSON, and keeps only the code cells.
  2. Rejects IPython magics (`%pip`, `!ls`). They aren't plain Python, and `!` runs shell commands.
  3. Runs all cells in order in **one** sandboxed Python process, so a variable from cell 1 is visible in cell 3, like in Jupyter. The task's dataset is in the working directory.
  4. Records each cell's output and error, as in Jupyter.
  5. **Extracts the answers** (see below) into `model.json`.

### How it's graded without showing the answers

We can't run hidden `assert` tests inside the executor, because that would give the answers to untrusted code. Instead, the task **names the variables it wants**:

```yaml
software: notebook
engine:
  extract:                # after all cells run, report these variables
    - name: avg_delay     # expected: a number
    - name: top_airlines  # expected: a list or a pandas Series
    - name: clean_df      # expected: a DataFrame; first 1,000 rows reported
```

The runner converts each named variable into plain JSON (a number, a string, a list or a small table) and writes it to `model.json`. A new facts module, `facts/notebook.py`, compares those values with the expected ones in the coordinator, using the existing `tolerance`, `set_equals` and `exact` checks, and the table comparison from Phase 3. So the notebook can contain any exploration the student likes. Only the named answers are marked.

Charts (`matplotlib`) are saved as PNG images and shown back to the student. For the MVP we don't grade them.

### How to know it works

- The template notebook scores 100.
- A notebook that runs forever, or prints 1 GB of output, is stopped and reported, and the next job still runs.
- A notebook that leaves the variable undefined gets a clear "`avg_delay` was not defined" message, not a crash.

---

## Things to decide before each phase

| Question | Suggested answer |
| --- | --- |
| Which Python version? | 3.12, the same as the api. Pin it; never use "latest". |
| Which libraries can students import? | Phase 2: the standard library only (fair to C++). Phase 3: duckdb, which the runner uses, not the student. Phase 4: pandas, numpy, matplotlib. Write the list on the task page. |
| One executor image for all three, or three images? | One, for the MVP. If notebooks later need heavy libraries such as scikit-learn, split `executor-notebook` out so coding tasks stay fast and small. |
| How many `executor-python` copies? | Start with one, then `docker compose up -d --scale executor-python=3` if the queue grows (see `GET /health` on the grader). |

## Order of work, as a checklist

- [ ] **Phase 1:** `Dockerfile.python`, `engines/python/run.py`, smoke test, compose service, `python` in the grader's engine list, abuse tests.
- [ ] **Phase 2:** `languages:` in the challenge schema, `facts/code.py`, the `language` field through grader api → api → web, the `attempts.language` migration, Python references for the bank (proven by the reference-submit script), the editor toggle.
- [ ] **Phase 3:** `engines/sql/run.py` with DuckDB locked down, `facts/sql.py` with table comparison, the SQL template, the result table in the web, roadmap tags.
- [ ] **Phase 4:** `engines/notebook/run.py`, `extract:` in the challenge schema, `facts/notebook.py`, the cell editor and `.ipynb` upload, chart previews.

Each phase gets its own branch and pull request. At the end of each phase, the full stack (`make up`) must still grade the existing C++, DWSIM, FreeCAD and OpenFOAM templates at 100/100.
