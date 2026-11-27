# grader

The practical grader. It grades C++, DWSIM, FreeCAD and OpenFOAM submissions deterministically against each challenge's rubric. It runs as internal compose services (`grader-api`, `grader-coordinator`, `grader-redis`), and the Learning Buddy api (`apps/api/src/api/grader.py`) is its only client. MCQs never come here: the api grades those itself.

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
| `POST /api/v1/submissions` (multipart: `challenge_id`, `file`) | Queue a submission; returns a token |
| `GET /api/v1/submissions/{token}/status` and `GET /api/v1/submissions/{token}/result` | Poll, then read the per-criterion report |
| `GET /api/v1/submissions/{token}/preview` | STL preview of a FreeCAD model |

## Challenges

`CHALLENGES_DIR` points at the question bank (`data/bank/questions`, mounted at `/bank` in compose). The grader refuses to start if any `challenge.yaml` is invalid: marks must sum to 100, and every check and fact must exist. The simulation templates that the bank varies live in `data/bank/challenges/`.

Rubrics use the generic checks (`tolerance`, `exact`, `set_equals`, `one_of`, `is_true`, `list_within`, `match_streams`, `fraction`, `all`) over facts from these modules:

| Engine | Facts modules |
| --- | --- |
| DWSIM | `dwsim.mixer`, `dwsim.heater`, `dwsim.flash` |
| FreeCAD | `freecad.shaft`, `freecad.bracket`, `freecad.flange` |
| C++ | `cpp.tests` |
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
| `LLM_*` | Optional written feedback, from the same model as the chat |

The LLM reply is validated against a schema that has no marks fields, and student text is passed to it as untrusted data. If the provider fails, the deterministic report still comes back.

## Security

- **Uploads:** checked before queueing.
  - Extension and size allowlists, ZIP-bomb and path-traversal guards, and `defusedxml`.
  - No FreeCAD Python objects, and no DWSIM scripts or CAPE-OPEN.
  - OpenFOAM cases that use `#codeStream`, coded boundary conditions, `systemCall`, `libs` or outside includes are rejected.
- **Executor output:** treated as untrusted data. Expected answers never enter an executor.
