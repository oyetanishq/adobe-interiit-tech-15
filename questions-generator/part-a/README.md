# Question bank builder

Builds the question bank for every track in this workspace (today `aiml`, `sde`, `chemical` and `cbf`) from three folders:

- `skills-requirement/`: the skill graph (skills, the units that teach them, prerequisites)
- `skills-content/`: lesson text
- `templates/`: the file layout of each question format

Every graph skill gets 16 items with verified solutions:

| Level | MCQs | Tasks |
| --- | ---: | ---: |
| L1 Foundation | 4 | 1 |
| L2 Application | 4 | 2 |
| L3 Transfer | 4 | 1 |

That is 5,456 items across the four tracks (341 skills). A task is a Python coding task, a notebook, a SQL query or a written answer. Model calls go to gpt-oss on vLLM (Modal or your own server) or to any OpenAI-format API such as Bedrock (`make aws`).

See the [build plan](docs/question-bank-build-plan.md) for the architecture and the verification rules.

A new track needs no code change. Add `skills-requirement/<track>/graph.db` and `skills-content/<track>/content/` (folder names may differ in case, e.g. `CBF`), then run `uv run qgen ingest`. Task formats per subject area are set in `FORMATS_BY_DOMAIN` in `qgen/config.py`; an area not listed there gets code and written tasks.

## Inputs and outputs

```
part-a/
├── skills-requirement/                  input, gitignored: the skill graphs, built by goals-to-modules (its output/<track>/)
│   └── <track>/graph.db                 what qgen reads; a folder with a graph.db is a track. The CSVs and reports beside it are not read
├── skills-content/                      input, gitignored: lesson text, the same files as goals-to-modules/inputs/
│   ├── <track>/content/<module>/<unit>/*.md    the lesson files qgen indexes (folder name in any case, e.g. CBF)
│   └── *.xlsx                           the source sheets the lessons were collected from
├── templates/                           input, in git: the file layout of each question format (code, notebook, sql, mcq, ...)
├── .qgen/                               build state, gitignored: build.sqlite3 (model replies, plans, slots), passages.sqlite3, packs/
└── out/                                 output, gitignored: rewritten by every build and by `qgen export`
    ├── bank/       template format: index.json, mcq/<id>/, manual/<id>/, <id>/ for code, notebook and SQL
    ├── json/       <track>/<skill_id>.json and all.jsonl, every item with its full solution and checks
    └── reports/    coverage.json, coverage.md, review-queue.csv, gaps.csv
```

The inputs are large (about 160 MB) and stay out of git like `/data`: copy them in before the first `qgen ingest`.
Only `skills-content/README.txt` and `skills-requirement/README.md` are tracked, so both folders exist in a fresh
clone. Item IDs come from the graph and stay the same across reruns, e.g. `mcq-aiml-model-evaluation-selection-l1-01`.

## Setup

```sh
uv sync
uv run modal setup        # once, to log in to Modal
```

## Run

```sh
uv run qgen ingest                                          # passage index + skill packs, no model
uv run qgen build --skill model_evaluation_selection        # one skill end to end
uv run qgen build --track sde --limit 10                    # first 10 SDE skills
uv run qgen build                                           # every skill
uv run qgen status                                          # progress by track, format and status
```

`build` runs the stages in order:

1. **Plan:** 16 slots per skill.
2. **Generate:** draft, verify and repair, in up to 3 rounds.
3. **Export:** writes the output to `out/`.

`plan`, `generate` and `export` also run on their own.

### Where things run

- **Model:** gpt-oss-20b on vLLM on Modal by default (`--llm modal`). To use Bedrock or any other server instead, see [Use an OpenAI-format API](#use-an-openai-format-api).
- **Generated code:** reference solutions, independent solutions and notebooks run in a Modal container with networking blocked. `--sandbox local` runs them on this machine instead, without isolation.

`make aws` uses Bedrock and `--sandbox local`, so it never touches Modal.

### Run on Modal

```sh
uv run qgen build --skill model_evaluation_selection                 # defaults below
uv run qgen build --gpu A100-40GB,H100 --gpus 2 --budget-usd 30
```

| Setting | Default | What it does |
| --- | --- | --- |
| `--gpu` | `A100-40GB,A100-80GB,H100` | GPU types in order of preference; Modal takes the first it can allocate, so you don't wait for one scarce type |
| `--gpus` | `1` | vLLM containers running in parallel |
| `--budget-usd` | `30` | Stops the build before the estimated GPU spend, summed across all runs, passes this. `0` means no limit |
| `--gpu-rate` | built in | USD per GPU-hour, if Modal's prices differ from the ones in `qgen/modal_app.py` |

- **Model cache:** the weights are kept in the `qgen-model-cache` Modal Volume, so they download only once. The first run also builds the vLLM image, which takes several minutes. After that, each run starts in about 2–4 minutes.
- **Context size:** fitted to the card. 40 GB and larger gets 32k tokens; smaller cards get 16k, and requests are trimmed to fit.
- **A10:** left out of the default list. 24 GB is tight for gpt-oss-20b with 32k contexts and batching.
- **How the budget works:** the spend is an estimate: GPU seconds, including load time and the 2-minute scale-down, times the hourly rate. Batches go out one container at a time, and each is checked against the budget before it's sent. When the limit stops a build, finished work is kept; rerun with a higher `--budget-usd` to continue.
- **Hard cap:** for a cap enforced by Modal itself, also set a spending limit in your Modal workspace settings. `qgen status` shows the spend so far.

### Use an OpenAI-format API

`--llm openai` sends every model call to a server that speaks the OpenAI Chat Completions format: your own vLLM server, Ollama, or a hosted provider. You give it three things:

| Setting | How to pass it | Example |
| --- | --- | --- |
| Base URL | `--base-url` (the part before `/chat/completions`) | `http://localhost:8000/v1` |
| Model name | `--model` (default `openai/gpt-oss-20b`) | `gpt-oss:20b` |
| API key | `QGEN_LLM_API_KEY` environment variable; leave unset if the server needs none | `export QGEN_LLM_API_KEY=...` |

The key is read from the environment rather than a flag, so it doesn't end up in your shell history.

```sh
export QGEN_LLM_API_KEY="your-key"     # skip for servers without authentication

uv run qgen build --skill model_evaluation_selection \
  --llm openai \
  --base-url https://api.example.com/v1 \
  --model openai/gpt-oss-20b
```

The server must accept the `reasoning_effort` parameter. How the JSON reply format is enforced is set with `--json-mode`:

| `--json-mode` | What is sent | Use with |
| --- | --- | --- |
| `schema` (default) | `response_format` with the JSON schema; the server enforces it | vLLM, Ollama |
| `prompt` | The schema only in the instructions; the JSON object is extracted from the reply | AWS Bedrock |

Bedrock's schema enforcement makes gpt-oss loop when it writes code inside JSON. It also puts the model's reasoning in front of the answer, which `qgen` strips. Either way, a reply that doesn't match the schema is treated as a defect and redrafted.

**AWS Bedrock** (gpt-oss-120b, Mumbai region):

```sh
export QGEN_LLM_API_KEY="your-bedrock-api-key"
uv run qgen build --skill model_evaluation_selection \
  --llm openai \
  --base-url https://bedrock-runtime.ap-south-1.amazonaws.com/openai/v1 \
  --model openai.gpt-oss-120b-1:0 \
  --json-mode prompt \
  --service-tier flex
```

`make aws` runs this command.

`--service-tier flex` sends Bedrock's `service_tier` parameter. Flex costs about half of the standard tier for the same model and the same answers. In exchange, its requests get lower priority when Bedrock is busy, so expect more waiting and throttling. Those are retried automatically. Use `default` or `priority` (about 75% more than standard) if speed matters more than cost. Cached replies are shared across tiers. The Makefile also sets the key.

Rate limits and server errors are retried with backoff. An authentication or bad-request error stops the build with the server's message. Failed requests are never cached, so rerunning the same command after a fix picks up where it stopped.

Use `--slot <id>` (repeatable) to generate only specific slots, for example while trying a new provider.

`--concurrency` sets how many requests are in flight at once (default 32). Lower it for a single local machine or a rate-limited API.

**Your own vLLM server** (NVIDIA GPU):

```sh
vllm serve openai/gpt-oss-20b --max-model-len 32768
uv run qgen build --llm openai --base-url http://gpu-box:8000/v1 --model openai/gpt-oss-20b
```

**Ollama on a Mac** (Apple Silicon, 16 GB is the minimum; good for trying one or two skills, too slow for the whole bank):

```sh
ollama pull gpt-oss:20b
OLLAMA_CONTEXT_LENGTH=16384 ollama serve
uv run qgen build --skill model_evaluation_selection \
  --llm openai --base-url http://localhost:11434/v1 --model gpt-oss:20b --concurrency 1
```

Without `--sandbox local`, generated code still runs in the Modal sandbox. That needs only CPU containers, no GPU.

A rerun with a different base URL or model is cached separately: replies from one model are never reused for another.

### Resuming

Every model reply, plan and slot state is stored in `.qgen/build.sqlite3`. Re-running a command continues where it stopped:

- Approved items are never regenerated.
- A model call that has already been answered is served from the cache.

## Make targets (Bedrock)

```sh
make aws                          # every skill of all four tracks
make aws TRACK=chemical           # one track
make aws SKILL=graph_traversal    # one skill
make aws TRACK=cbf LIMIT=5        # the first 5 skills of a track
make aws ARGS=--retry-failed      # extra flags for qgen build
make status                       # progress, tokens and the model bill (Flex prices)
make export                       # rewrite out/ from everything built so far
```

A build exports every skill built so far, not only the ones in that run, so `out/` always holds the whole bank.

- **Retry after a fix:** `uv run qgen build … --retry-failed` gives failed slots a fresh start.
- **Redo a whole skill:** `uv run qgen reset --skill <id>` forgets its plan and items, so the next build plans it again. Use it after changing the task formats for its subject area.

## Review

No person has to review anything: the pipeline aims for 16 approved items per skill on its own.

1. **Automatic checks:**
   - Code, notebooks and SQL are run, and independent solvers must agree with the reference (2 out of 3 settles a disagreement).
   - MCQs are answered blind, and an option-by-option check runs when the blind answers disagree with the key.
   - Written rubrics are tested by grading their own example answers.
   - A solver that produces nothing usable is retried at lower reasoning. It never counts against the item.
2. **Automatic reviewer:** one model call per item checks five things: alignment with the objective, fit to the level, ambiguity, correctness of the key or solution, and whether it's ready for learners. A rejected item is redrafted with the reviewer's notes.
3. **Redesign:** a slot that fails 3 drafts gets a new objective and scenario at the same level and format, keeping its ID. This happens at most 2 times, then the slot is reported in `gaps.csv`.

Flags such as `adjudicated`, `audited`, `unconfirmed` and `description_only` stay on the item in the JSON, so you can audit them later. Skimming one or two items per skill is still a good idea.

To hold flagged items for a person instead, pass `--human-review`. They then go to `review-queue.csv` with status `needs_review`:

```sh
uv run qgen review approve <id> [<id> ...]
uv run qgen review reject <id> --note "two options are defensible"
uv run qgen review redo <id> --note "use a smaller dataset"     # redraft with this feedback
uv run qgen export
```

## Test

```sh
uv run pytest
```

The tests run the whole pipeline on two real skills with a scripted model and the local sandbox. They cover every format and a repair round.
