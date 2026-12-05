# grader

The practical grader. It grades coding tasks (C++ or Python), SQL queries, Python notebooks, and DWSIM, FreeCAD and OpenFOAM submissions deterministically against each challenge's rubric. It runs as internal compose services (`grader-api`, `grader-coordinator`, `grader-redis`), and the Kibo api (`apps/api/src/api/grader.py`) is its only client. MCQs never come here: the api grades those itself.

```text
apps/api ──► grader api (Flask) ──► Redis (submission state + results, with a TTL)
               │ validates the upload, writes a job
               ▼
   /jobs/<engine>/inbox/<token>/  ──►  executor-<engine>   (apps/executor: no network, read-only, no secrets)
   /jobs/<engine>/done/<token>/   ◄──  model.json (+ preview.stl)
               │
               ▼
   coordinator ──► facts + checks from challenge.yaml ──► marks ──► optional LLM explanation ──► Redis
```

| Folder | What it holds |
| --- | --- |
| `api/app/` | REST API (`/api/v1`), rate limits, upload validation |
| `api/coordinator/` | Picks up finished jobs, scores them, writes results |
| `core/src/grader_core/` | Challenge schema, facts modules, checks, evaluator, job queue, LLM feedback |

## API used by `apps/api`

| Call | Purpose |
| --- | --- |
| `GET /api/v1/challenges/{id}` and `GET /api/v1/challenges/{id}/files/{name}` | Statement, rubric summary, starter files |
| `POST /api/v1/submissions` (multipart: `challenge_id`, `file`, and `language` for coding tasks) | Queue a submission; returns a token |
| `GET /api/v1/submissions/{token}/status` and `GET /api/v1/submissions/{token}/result` | Poll, then read the per-criterion report |
| `GET /api/v1/submissions/{token}/preview` | STL preview of a FreeCAD model |
| `POST /api/v1/runs` (JSON: `tool` = cpp, python, sql or notebook; `code`; `stdin`; `dataset`) | The Playground: run code ungraded. Poll it with the submission status and result calls above; the result is `{"playground": {...}}`, the raw output |
| `GET /api/v1/runs/datasets` | Sample databases for SQL playground runs (`empty`, plus each folder in `core/src/grader_core/playground_data/`) |

## Challenges

`CHALLENGES_DIR` points at the question bank (the question seed `data/knowledge_base/questions`, mounted at `/questions` in compose; docs/assessment/question-bank.md). At startup the grader unpacks each practical's grading rules and files into a private temporary folder (`grader_core/seed.py`); a folder of challenge folders also works. The grader refuses to start if any `challenge.yaml` is invalid: marks must sum to 100, and every check and fact must exist. `apps/executor/templates/` holds one complete example per kind of task.

A challenge's `software` picks how it runs:

| `software` | Executor | The student sends | Notes |
| --- | --- | --- | --- |
| `code` | `executor-cpp` or `executor-python`, by language | `.cpp` or `.py` | `languages: [cpp, python]` lists what a student may use. The submission's `language` field (or the file extension) picks the executor. A Python run gets the C++ `time_limit_s` × 3 and `memory_mb` + 128, unless `engine.python` sets its own. |
| `sql` | `executor-python` | `.sql` | `datasets/<sample\|hidden>/*.csv` are the tables, and `expected/<group>.csv` the expected result. `grading.ordered_rows` makes row order count. |
| `notebook` | `executor-python` | `.ipynb` | `data/*.csv` are put in the working folder. `engine.extract` names the variables to grade. `expected/<name>.csv` is an expected table. |
| `dwsim`, `freecad`, `openfoam` | the engine's executor | the project file | |

Rubrics use the generic checks (`tolerance`, `exact`, `set_equals`, `one_of`, `is_true`, `list_within`, `match_streams`, `fraction`, `all`) over facts from these modules:

| Engine | Facts modules |
| --- | --- |
| DWSIM | `dwsim.mixer`, `dwsim.heater`, `dwsim.flash` |
| FreeCAD | `freecad.shaft`, `freecad.bracket`, `freecad.flange` |
| Coding (C++, Python) | `code.tests` |
| SQL | `sql.result` (`sql.runs`, `sql.columns`, `sql.rows`) |
| Notebook | `notebook.values` (`nb.completed`, and per graded variable `nb.<name>`, `nb.<name>.defined`, `nb.<name>.matches`) |
| OpenFOAM | `openfoam.channel`, `openfoam.cavity` |

Engine parameters sit under `engine:` and are sent to the executor. Grading settings sit under `grading:` and never leave the coordinator.

## Configuration

Compose sets everything (`x-grader-env` in `docker-compose.yml`):

| Variable | Meaning |
| --- | --- |
| `REDIS_URL` | The grader's own Redis instance, with AOF and noeviction |
| `CHALLENGES_DIR` | Where the challenges are read from |
| `RATELIMIT_ENABLED` | Off, because the only caller is our api |
| `RETENTION_HOURS` | How long submissions and results are kept |
| `JOB_TIMEOUT_S` | Time limit per job |
| `PLAYGROUND_MAX_QUEUE` | How many Playground runs may wait per executor (default 10), so they never hold up graded submissions |
| `LLM_*` | Optional written feedback, from the same model as the chat |

The LLM reply is validated against a schema that has no marks fields, and student text is passed to it as untrusted data. If the provider fails, the deterministic report still comes back.

## Security

- **Uploads:** checked before queueing.
  - Extension and size allowlists, ZIP-bomb and path-traversal guards, and `defusedxml`.
  - No FreeCAD Python objects, and no DWSIM scripts or CAPE-OPEN.
  - OpenFOAM cases that use `#codeStream`, coded boundary conditions, `systemCall`, `libs` or outside includes are rejected.
- **Executor output:** treated as untrusted data. Expected answers never enter an executor.
