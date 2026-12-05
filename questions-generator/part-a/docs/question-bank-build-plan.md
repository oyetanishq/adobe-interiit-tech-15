# Question bank build plan

This plan replaces the earlier generation plan, which depended on `adobe-mid`. The bank is built only from this workspace:

| Input | Used for |
| --- | --- |
| `skills-requirement/<track>/graph.db` (and its CSV exports) | The skills to cover, their descriptions, the units that teach them, prerequisites |
| `skills-content/<track>/content/` | Lesson text the questions are grounded in, plus source URLs and licences from `manifest.csv` |
| `templates/` | The file layout every exported question must follow |

The plan has no dependency on `adobe-mid`. It doesn't read the app's roadmap, topic IDs or published bank. IDs, skills and topics all come from the skill graph.

All model work uses **gpt-oss-20b served by vLLM**.

## What gets built

Every skill in both tracks gets 16 questions across three levels, and each question has a verified solution.

| Level | What the learner does | MCQs | Tasks |
| --- | --- | ---: | ---: |
| **L1 Foundation** | Recall a definition, trace a small example, or do one guided step | 4 | 1 |
| **L2 Application** | Apply a method to new inputs, implement it, or diagnose a common error | 4 | 2 |
| **L3 Transfer** | Choose or justify an approach when several constraints matter | 4 | 1 |
| **Per skill** | | **12** | **4** |

| Track | Skills | MCQs | Tasks | Items |
| --- | ---: | ---: | ---: | ---: |
| AI/ML | 83 | 996 | 332 | 1,328 |
| SDE | 81 | 972 | 324 | 1,296 |
| **Total** | **164** | **1,968** | **656** | **2,624** |

A **task** is one of four formats from `templates/`. The format is chosen per slot (see [choosing task formats](#choosing-task-formats)).

| Format | Template | What the learner submits | Graded by |
| --- | --- | --- | --- |
| `code` | `templates/code` | A Python program reading stdin, writing stdout | Sample and hidden test cases |
| `notebook` | `templates/notebook` | A Jupyter notebook that sets named variables | Expected tables and values |
| `sql` | `templates/sql` | A SQL query | Expected rows on sample and hidden data |
| `manual` | `templates/manual` | A written answer | Rubric checks in `marking.yaml` |

The graph's own `level` column (1–4) describes where a skill sits in the curriculum. L1–L3 describe how demanding one question is. Every skill gets all three bands, whatever its graph level.

## Architecture

```mermaid
flowchart TD
    subgraph SRC["Inputs (read-only)"]
        G["skills-requirement/&lt;track&gt;/graph.db<br/>skills, resource_skill_map,<br/>unit_content, skill_prerequisites"]
        C["skills-content/&lt;track&gt;/content/<br/>lesson Markdown + manifest.csv"]
        T["templates/<br/>mcq, code, notebook, sql, manual"]
    end

    subgraph S0["Stage 0 · Ingest (local, no model)"]
        I1["Resolve each unit's content files<br/>(add the .md suffix, skip missing files)"]
        I2["Split lessons into passages<br/>by heading, about 1,500 characters"]
        I3["SQLite FTS5 passage index<br/>.qgen/passages.sqlite3"]
        I4["Skill packs: label, description, domain,<br/>reviewed hard prerequisites,<br/>top passages per unit (BM25)"]
    end

    subgraph S1["Stage 1 · Plan (vLLM, 1 call per skill)"]
        P1["Write objectives for L1, L2, L3<br/>grounded in the skill pack"]
        P2["Expand into exactly 16 slots<br/>4 MCQ + 1 task · 4 MCQ + 2 tasks · 4 MCQ + 1 task"]
        P3["Each slot: objective, cognitive action,<br/>format, passage IDs, misconception targets"]
    end

    subgraph S2["Stage 2 · Draft (vLLM, 1 call per slot)"]
        D1["Question + full solution<br/>in a format-specific JSON schema"]
    end

    subgraph S3["Stage 3 · Verify"]
        V1["Static checks<br/>schema, compile, option rules"]
        V2["Execute in sandbox<br/>reference code, notebook, SQL<br/>→ expected outputs"]
        V3["Independent solve (vLLM)<br/>fresh call without the key<br/>or the reference solution"]
        V4["Duplicate and source-copy check"]
        V5{"Passed?"}
        R["Repair once with the concrete<br/>defect, else redraft (max 3)"]
    end

    subgraph S4["Stage 4 · Export"]
        E1["Template format<br/>out/bank/…"]
        E2["JSON with solutions<br/>out/json/…"]
        E3["Coverage and gap report<br/>out/reports/…"]
    end

    DB[("Run state<br/>.qgen/build.sqlite3<br/>slots, attempts, raw replies")]

    G --> I1
    C --> I1 --> I2 --> I3 --> I4
    G --> I4
    I4 --> P1 --> P2 --> P3 --> D1
    D1 --> V1 --> V2 --> V3 --> V4 --> V5
    V5 -->|yes| E1
    V5 -->|yes| E2
    V5 -->|no| R --> D1
    T --> E1
    E1 --> E3
    E2 --> E3

    P3 -.-> DB
    D1 -.-> DB
    V5 -.-> DB
```

### Where each part runs

```mermaid
flowchart LR
    subgraph LOCAL["This workspace (orchestrator)"]
        CLI["python -m qgen build<br/>stage runner + resume"]
        STATE[("SQLite run state")]
        OUT["out/ bank, json, reports"]
    end

    subgraph MODAL["Modal"]
        subgraph GPU["GPU worker: A100-40GB → A100-80GB → H100"]
            VLLM["vLLM engine<br/>openai/gpt-oss-20b (pinned revision)<br/>structured JSON output<br/>reasoning effort per stage"]
        end
        subgraph CPU["CPU sandbox, no network"]
            PY["Python 3.12 + NumPy + pandas<br/>+ matplotlib + DuckDB"]
        end
    end

    CLI -->|"batch of prompts + JSON schemas"| VLLM
    VLLM -->|"drafts"| CLI
    CLI -->|"reference code, notebooks, SQL,<br/>independent solutions"| PY
    PY -->|"stdout, variables, rows, errors"| CLI
    CLI <--> STATE
    CLI --> OUT
```

- **Stages run in batches.** Each stage sends every pending slot to vLLM in one call, so the engine's continuous batching keeps the GPU busy. Nothing is sent one slot at a time.
- **Generated code never runs on your machine.** References, independent solutions and notebooks run in a Modal CPU sandbox with no network, with time and memory limits matching each template's `engine` block.

## Stage 0 · Ingest

Stage 0 builds one **skill pack** per skill, the only material a model sees for that skill.

1. **Read the skill.** Take `skill_id`, `label`, `description`, `domain` and `level` from `skills`.
2. **Find its units.** Query `resource_skill_map` for the skill's units, ranked by `is_primary`, `confidence` and `content_words`.
3. **Resolve content files.**
   - Join `unit_content` on `unit_id`. Files are stored without the `.md` suffix, so try the name with `.md`, then with `.md.md`.
   - Prefer `scope = 'unit id'`, then `'url + unit id'`, then `'whole resource'`.
   - Some SDE units link to hundreds of pages (`SDE-065-26` has 483). For those, keep only pages whose `page_skill_map` score for this skill is at least 3.
4. **Split into passages.** Cut at Markdown headings into passages of about 1,500 characters. Store them in an FTS5 table with their unit, file, line range, title, URL and licence.
5. **Rank passages.** Run BM25 with the skill's label and description as the query. Keep the top 12 passages, at most 3 per unit, to stay under about 8,000 tokens.
6. **Add prerequisites.** List the hard prerequisites with `needs_review = 0`. They tell the planner what a learner already knows, which matters most for L3 questions that combine skills. Prerequisites still flagged for review are left out.

**Skills with no indexed text.** 15 AI/ML skills and 5 SDE skills have no content through `unit_content`:

- **AI/ML:** `ab_testing`, `calculus_single`, `classical_nlp`, `data_mining_massive_data`, `dimensionality_reduction_pca`, `glm_generative_classifiers`, `gnn_advanced`, `knowledge_graphs`, `latent_variable_em`, `llm_post_training_alignment`, `markov_chains`, `ml_interview_prep`, `multimodal_vision_language`, `multivariable_calculus`, `vision_advanced_topics`
- **SDE:** `backend_apis_nodejs`, `design_patterns_and_practices`, `frontend_react_redux`, `scientific_python`, `transport_layer_implementation`

These are still generated, grounded in the skill description and prerequisites only. Every item from them is marked `grounding: "description_only"` and goes to human review.

## Stage 1 · Plan

There is one call per skill, with reasoning effort **medium**. The model gets the skill pack and returns a fixed-size plan. The schema forces the counts: `L1.mcq` and `L2.mcq` are arrays of exactly 4, `L2.tasks` has exactly 2, and so on.

```json
{
  "skill_id": "model_evaluation_selection",
  "objectives": {
    "L1": ["Calculate precision and recall from a confusion matrix", "..."],
    "L2": ["Choose a classification threshold that meets a recall target", "..."],
    "L3": ["Diagnose data leakage in an evaluation setup and propose a fix", "..."]
  },
  "slots": [
    {
      "level": "L1", "kind": "mcq", "objective": "Calculate precision and recall from a confusion matrix",
      "cognitive_action": "apply", "passages": ["p:AIML-019-04:18-72"],
      "misconceptions": ["uses actual positives as the precision denominator", "reports accuracy"]
    },
    {
      "level": "L2", "kind": "task", "format": "notebook",
      "objective": "Choose a classification threshold that meets a recall target",
      "cognitive_action": "apply", "passages": ["p:AIML-019-04:18-72", "p:AIML-015-02:1-60"]
    }
  ]
}
```

These checks run in code before the plan is accepted:

- **Slot counts:** exactly 12 MCQs and 4 tasks, split by level as in the table above.
- **Passages:** every passage ID exists in this skill's pack.
- **Formats:** each task's format is allowed for the skill's domain (see the table below).
- **Coverage:** the four MCQs in a level don't all test the same objective; at least two objectives are covered per level.
- **No repeats:** objectives aren't repeated word for word across levels.

### Choosing task formats

The planner may pick only from the formats allowed for the skill's domain. The levels also lean in different directions: L1 tasks are small and checkable, L3 tasks often ask the learner to justify a choice.

| Domain | Allowed task formats | Typical mix (L1 · L2 · L2 · L3) |
| --- | --- | --- |
| SDE: Programming, Data structures and algorithms | code, manual | code · code · code · code or manual |
| SDE: Systems and databases (`databases_and_sql` uses sql; the other four skills use code and manual) | sql, code, manual | sql · sql · code · manual |
| SDE: Operating systems, Parallel computing, Real-time systems, Computer networks | code (simulations such as scheduling, page replacement, banker's algorithm, routing), manual | code · code · manual · manual |
| SDE: Security, Software engineering, Web development | code, manual (security tasks are defensive only) | code · code · manual · manual |
| AI/ML: Math & statistics, Probabilistic ML | code, notebook | code · notebook · code · notebook |
| AI/ML: Python & data, Classical ML, Recommenders & data mining | notebook, code, manual | notebook · notebook · notebook · manual |
| AI/ML: Deep learning, NLP & LLMs, Computer vision, Graph ML, Reinforcement learning | notebook (NumPy forward passes, small computations), manual | notebook · notebook · manual · manual |
| AI/ML: GPU & systems, MLOps & ML systems, LLM apps & agents | code, manual | code · code · manual · manual |
| AI/ML: Responsible AI & career | manual | manual · manual · manual · manual |

Notebooks may use only the standard library, NumPy and pandas. That keeps every notebook small and runnable in one sandbox image.

## Stage 2 · Draft

There is one call per slot. Reasoning effort is **low** for MCQs and **medium** for tasks. The model gets the slot and only the passages it names, and returns the question **with its solution**. The response schema depends on the format.

| Format | The model returns | Filled in by code, not the model |
| --- | --- | --- |
| MCQ | stem, correct option, 3 distractors each tied to a misconception, explanation, optional `check_code` that computes the answer | Option order (seeded by item ID) |
| code | statement with input/output contract and constraints, Python reference solution, 2 sample stdin inputs, 8–12 hidden stdin inputs covering edge cases, one plausible wrong solution | Every expected stdout, produced by running the reference |
| notebook | statement, CSV files, a second hidden variant of each CSV, reference cells, names of the graded variables | Expected tables and values, produced by running the reference on both variants |
| sql | statement, table CSVs for sample and hidden data, reference query | Expected rows, produced by running the query in DuckDB |
| manual | statement, 2–4 criteria with 2 checks each (`earns`, `not_enough`), strong, middle and weak example answers with the checks each earns | Nothing |

The model never writes an expected output. Outputs come from running the reference, so a wrong expected value can't be typed in by the model. The independent solve in stage 3 then checks the reference itself.

## Stage 3 · Verify

```mermaid
flowchart TD
    D["Draft"] --> S{"Static checks"}
    S -->|fail| FIX
    S -->|pass| K{"Format"}

    K -->|mcq| M1["Run check_code if present:<br/>must equal the keyed option"]
    M1 --> M2["Blind solve ×2 (reasoning high):<br/>stem + shuffled options, no key"]
    M2 --> M3{"Both pick the key?"}
    M3 -->|no| M4["Option audit: is each option<br/>defensible on its own?"]
    M4 -->|one defensible answer, solver was wrong| OK
    M4 -->|ambiguous or wrong key| FIX
    M3 -->|yes| OK

    K -->|code| C1["Run reference on all inputs<br/>→ expected stdout"]
    C1 --> C2["Independent solution from<br/>the statement + samples only"]
    C2 --> C3{"Same output on every case?"}
    C3 -->|no| C4["Adjudicate with a third solution:<br/>majority output wins,<br/>else needs review"]
    C3 -->|yes| C5{"Wrong solution fails<br/>at least one hidden case?"}
    C4 --> C5
    C5 -->|no| FIX
    C5 -->|yes| OK

    K -->|notebook| N1["Run reference cells top to bottom<br/>in a fresh process, on visible<br/>and hidden CSVs"]
    N1 --> N2["Independent notebook from<br/>the statement only"]
    N2 --> N3{"Variables match within 1e-6<br/>on both CSV variants?"}
    N3 -->|no| FIX
    N3 -->|yes| OK

    K -->|sql| Q1["Run reference in DuckDB<br/>on sample and hidden data"]
    Q1 --> Q2["Independent query"]
    Q2 --> Q3{"Same rows on both datasets?"}
    Q3 -->|no| FIX
    Q3 -->|yes| OK

    K -->|manual| W1["Grade the 3 examples with the rubric<br/>exactly as the app grader does"]
    W1 --> W2{"Found checks match<br/>the declared ones (±1),<br/>strong > middle > weak?"}
    W2 -->|no| FIX
    W2 -->|yes| OK

    OK["Duplicate and source-copy check"] --> DUP{"Too close to another item<br/>or copied from the lesson?"}
    DUP -->|yes| FIX
    DUP -->|no| APPROVED["approved<br/>(or needs_review)"]

    FIX["Repair with the concrete defect<br/>(attempts ≤ 3)"] -->|retry| D
    FIX -->|attempts used| FAILED["failed → gap report"]
```

What each check catches:

- **Static checks**
  - JSON schema, exact option count, single-line distinct options.
  - Python and SQL compile.
  - No answer text appears in the statement.
  - All 4 options have similar length, so the key doesn't stand out by being longest.
- **Blind solve** catches MCQs with an ambiguous stem or a wrong key. Published research found about 5% of generated programming MCQs had more than one correct answer.
- **Independent solution and adjudication** catch a reference that is subtly wrong. When two solutions written from the statement alone agree with the reference, the expected outputs can be trusted.
- **Wrong-solution check** makes sure the hidden cases can actually tell a wrong program from a right one.
- **Hidden CSV variant** catches notebooks that pass by hard-coding values from the visible file.
- **Rubric self-grading** checks that the written rubric is concrete enough for a grader to apply consistently.
- **Duplicate and copy check** compares 5-word shingles (Jaccard similarity) against every approved item for the same skill, and against the slot's source passages. Items above 0.6 are rejected, so a lesson's own exercise isn't copied into the bank.

**Same-model caveat.** The writer and the solver are both gpt-oss-20b. Three things reduce the risk of them agreeing on the same mistake:

- Execution is the source of truth for every code, notebook and SQL output.
- The solver gets a separate prompt and higher reasoning effort.
- The solver never sees the writer's reasoning or solution.

Even so, a person should review a sample of each wave, plus every item marked `needs_review`.

### Slot states

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> verified: draft passes checks,\nexecution and independent solving
    pending --> repairing: defect found
    repairing --> verified: repaired draft passes
    verified --> repairing: duplicate, copied text,\nor rejected by the automatic reviewer
    verified --> approved: automatic reviewer passes
    verified --> needs_review: only with --human-review\nand a flag on the item
    repairing --> replan: 3 drafts used
    replan --> pending: new objective and scenario,\nsame id, level and format
    replan --> failed: 2 redesigns used
    needs_review --> approved: reviewer accepts
    needs_review --> failed: reviewer rejects
    approved --> [*]
    failed --> [*]
```

By default nothing waits for a person:
- **Flagged items** (`adjudicated`, `audited`, `unconfirmed`, `description_only`) are approved once the automatic reviewer passes them, and the flags stay in the JSON.
- **Solver failures:** a solver that produces nothing usable is retried at lower reasoning and never counts against the item.

All state lives in `.qgen/build.sqlite3`: slots, every attempt, the raw model reply, prompt version, model revision, source hashes, and sandbox results. Rerunning `qgen build` resumes from each slot's current state. It never regenerates approved items, and stage 1 isn't rerun for a skill that already has a plan.

## Stage 4 · Export

Approved and `needs_review` items are exported twice from the same record.

```
out/
├── bank/                                  # template format (templates/)
│   ├── index.json                         # one entry per item, no answers
│   ├── mcq/mcq-aiml-model-evaluation-selection-l1-01/
│   │   ├── question.yaml                  # options A–D
│   │   ├── statement.md
│   │   └── answer.yaml                    # correct_option_id + explanation
│   ├── code-sde-graph-traversal-l2-01/
│   │   ├── question.yaml  challenge.yaml  statement.md  editorial.md
│   │   ├── reference/solution.py
│   │   └── cases/sample/1.in 1.out …  cases/basic/1.in 1.out …
│   ├── notebook-aiml-model-evaluation-selection-l2-01/
│   │   ├── question.yaml  challenge.yaml  statement.md  editorial.md
│   │   ├── reference/solution.py  reference/solution.ipynb
│   │   ├── data/*.csv  starter/*.csv  expected/*.csv
│   ├── sql-sde-databases-and-sql-l1-01/
│   │   ├── question.yaml  challenge.yaml  statement.md
│   │   ├── reference/solution.sql  starter/*.csv
│   │   ├── datasets/sample/*.csv  datasets/hidden/*.csv
│   │   └── expected/sample.csv  expected/hidden.csv
│   └── manual/manual-aiml-responsible-ai-fairness-l3-01/
│       ├── question.yaml  statement.md  marking.yaml
├── json/
│   ├── aiml/<skill_id>.json               # the skill's 16 items with full solutions
│   ├── sde/<skill_id>.json
│   └── all.jsonl                          # every item, one per line
└── reports/
    ├── coverage.json                      # skill × level × format: target, approved, review, failed
    ├── coverage.md
    └── review-queue.csv
```

### IDs

IDs are built from the graph, not from the app: `<format>-<track>-<skill_id with dashes>-<level>-<nn>`, e.g. `mcq-sde-graph-traversal-l2-03`. Here `nn` counts within skill, level and format. A rerun gives every slot the same ID, so IDs stay stable.

### Template fields

The template files ask for `skill` and `topic` from an app roadmap. Since the bank no longer depends on one, these come from the graph:

| Field | Value | Example |
| --- | --- | --- |
| `skill` | The track plus the slugged graph `domain` | `aiml_classical_ml`, `sde_operating_systems` |
| `topic` | Graph `skill_id` | `model_evaluation_selection` |
| `difficulty` | L1 → `beginner`, L2 → `beginner-intermediate`, L3 → `intermediate` | |
| `references` | Title and URL of every source passage used | from `unit_content` / `manifest.csv` |

Everything else (`type`, `software`, `files`, `challenge.yaml` engine limits and rubric shape) is copied from the matching template. Only the item-specific fields are replaced:

- **Code:** only `python` in `languages`, with marks of 10 to compile, 20 for samples and 70 for hidden tests, as in the template.
- **Notebook:** `extract` lists the graded variables. The 90 marks after `runs` are split across them.
- **SQL:** the template's rubric, with `ordered_rows` set from the statement.
- **Manual:** `marking.yaml` is written with `status: draft` until a person reviews it, as the template says.

### JSON record

`out/json/<track>/<skill_id>.json` holds everything, including solutions, verification results and provenance:

```json
{
  "track": "aiml",
  "skill_id": "model_evaluation_selection",
  "label": "Model evaluation and selection",
  "domain": "Classical ML",
  "objectives": { "L1": ["..."], "L2": ["..."], "L3": ["..."] },
  "items": [
    {
      "id": "mcq-aiml-model-evaluation-selection-l1-01",
      "format": "mcq",
      "level": "L1",
      "objective": "Calculate precision and recall from a confusion matrix",
      "cognitive_action": "apply",
      "status": "approved",
      "grounding": "sources",
      "title": "Precision of an urgent-ticket filter",
      "statement": "A model flags support tickets for urgent review. It correctly flags 6 urgent tickets and incorrectly flags 2 routine tickets. It misses 3 urgent tickets. What fraction of the flagged tickets were actually urgent?",
      "options": [
        { "id": "A", "text": "0.67", "misconception": "divides by all actual urgent tickets (recall)" },
        { "id": "B", "text": "0.75", "misconception": null },
        { "id": "C", "text": "0.33", "misconception": "divides by every ticket" },
        { "id": "D", "text": "0.72", "misconception": "reports accuracy" }
      ],
      "solution": {
        "correct_option_id": "B",
        "explanation": "Precision is true positives over all predicted positives: 6 / (6 + 2) = 0.75.",
        "check_code": "print(round(6 / (6 + 2), 2))"
      },
      "verification": {
        "check_code_output": "0.75",
        "blind_solves": ["B", "B"],
        "max_similarity": 0.18
      },
      "sources": [
        {
          "unit": "AIML-019-04",
          "file": "AIML-019/AIML-019-04/04-evaluation__04-precision-recall.md.md",
          "lines": [18, 72],
          "title": "Precision and Recall",
          "url": "https://github.com/DataTalksClub/machine-learning-zoomcamp/blob/main/04-evaluation/04-precision-recall.md",
          "licence": "CC BY 4.0 / Apache 2.0",
          "sha256": "857cf128…"
        }
      ],
      "bank_path": "mcq/mcq-aiml-model-evaluation-selection-l1-01",
      "generation": {
        "model": "openai/gpt-oss-20b@<revision>",
        "engine": "vllm==<version>",
        "prompt_version": "draft-mcq-v1",
        "attempts": 1
      }
    },
    {
      "id": "code-sde-graph-traversal-l2-01",
      "format": "code",
      "level": "L2",
      "objective": "Count connected components in an undirected graph, including isolated vertices",
      "statement": "…input/output contract and constraints…",
      "solution": {
        "language": "python",
        "reference": "import sys\nfrom collections import deque\n…",
        "explanation": "Scan every vertex; start a BFS from each unvisited one and count the starts.",
        "cases": {
          "sample": [{ "stdin": "6 3\n0 1\n1 2\n3 4\n", "stdout": "3\n" }],
          "hidden": [{ "stdin": "5 0\n", "stdout": "5\n" }]
        }
      },
      "verification": {
        "reference_passed": true,
        "independent_solutions_agree": 2,
        "wrong_solution_failed_cases": 3
      }
    }
  ]
}
```

`out/bank/index.json` follows the existing entry shape: `id`, `skill`, `topic`, `software`, `spec`, `statement`, `metadata`, `references`. It never contains answers.

## vLLM and gpt-oss-20b setup

| Setting | Value | Why |
| --- | --- | --- |
| Model | `openai/gpt-oss-20b`, pinned revision | One model for every role |
| Engine | vLLM, pinned version, offline `LLM.generate` per stage | Whole-stage batches get full use of continuous batching |
| GPU | Fallback list `A100-40GB, A100-80GB, H100` on Modal; a `--budget-usd` limit (default $30) | Modal takes the first available type, so there's no waiting for one scarce GPU. The budget check stops the build before it overspends |
| `max_model_len` | 32,768 | Skill pack plus reasoning plus JSON fits comfortably |
| Structured output | vLLM JSON-schema guided decoding on the final answer | Replies always parse; counts are enforced by the schema |
| Reasoning | Plan: medium · Draft MCQ: low · Draft task: medium · Blind solve and independent solve: high · Repair: medium | Spend reasoning where correctness is decided |
| Temperature | 0.3 for drafts, 0.0 for solving and audits; 2 blind solves at 0.7 | Varied drafts, stable judgments |
| Output cap | 3,000–8,000 reasoning tokens plus 1,500–7,000 JSON tokens, per stage and format | The old 2,048–3,072 caps truncated notebook and written drafts |

**Keep reasoning on.** The old runner started generation directly in the Harmony `final` channel, so the model never reasoned before answering. `qgen/modal_app.py` runs two passes per request instead:

1. **Reasoning pass:** the prompt ends with the `analysis` channel header. The model reasons freely until `<|end|>` or its reasoning budget.
2. **Answer pass:** the reasoning is closed and the `final` channel header appended. Only this pass is constrained by the JSON schema.

vLLM's prefix cache makes the second pass cheap, because it reuses the first pass's tokens. This avoids relying on vLLM's reasoning parser and structured outputs working together.

### Model calls

| Stage | Calls |
| --- | ---: |
| Plan | 164 |
| Draft | 2,624 + redrafts |
| Blind solve (MCQ ×2) | 3,936 |
| Independent solution (tasks, ×1–2) | ~800 |
| Rubric self-grading (manual) | ~250 |
| Repairs (~25%) | ~650 |
| **Total** | **~8,500** |

At about 3,000 output tokens per call including reasoning, the run produces about 25M output tokens. The pilot will measure real tokens per call and tokens per second on the chosen GPU. Those numbers set the GPU type and how many waves to run.

## Code

| File | What it does |
| --- | --- |
| `qgen/config.py` | Paths, quotas per level, level meanings, allowed task formats per domain |
| `qgen/ingest.py` | Stage 0: passage splitter, FTS5 index, content resolver, skill packs |
| `qgen/schemas.py` | Pydantic models for the plan, each draft format and each solver reply; their JSON schemas drive vLLM |
| `qgen/prompts.py` | Versioned prompts for plan, draft, repair, blind solve, option audit, independent solve and rubric grading |
| `qgen/modal_app.py` | Modal app: the vLLM worker for gpt-oss-20b and the network-blocked CPU sandbox |
| `qgen/backends.py` | Model backends (Modal vLLM, or any OpenAI-compatible vLLM server) and sandboxes (Modal, or local for development) |
| `qgen/runner.py` | Runs one untrusted Python job with stdin, files, a timeout and a memory limit |
| `qgen/verify.py` | Static checks and stage 3 verification for each format, written as generators that yield model calls and sandbox jobs |
| `qgen/pipeline.py` | The driver that batches those calls across all slots, the plan stage, repair rounds, and the duplicate and copy check |
| `qgen/state.py` | SQLite run state and the cache of every model reply |
| `qgen/export.py` | Template-format bank, JSON with solutions, coverage and gap reports |
| `qgen/cli.py` | `qgen ingest`, `plan`, `generate`, `build`, `export`, `status`, `review` |
| `tests/` | End-to-end test with a scripted fake model and the local sandbox, covering every format and a repair round |

## Milestones

| # | Milestone | Done when |
| --- | --- | --- |
| 1 | **Ingest** | All 164 skills have a skill pack. The report lists the 20 description-only skills and the passage count per skill. |
| 2 | **One skill end to end** | `model_evaluation_selection` produces 16 verified items in both outputs. Each format the skill uses runs in the sandbox, and a person agrees with every key. |
| 3 | **Pilot: 8 skills** | Four skills per track, covering every format (MCQ, code, notebook, SQL, manual): 128 items. A reviewer checks all of them. Record first-pass approval rate, defects by type, tokens per call and GPU minutes. Tune prompts until first-pass approval is at least 70% and no approved item has a wrong key. |
| 4 | **Full build in waves** | Run one domain at a time. Review every `needs_review` item and a 10% sample of approved items per wave. |
| 5 | **Coverage complete** | `coverage.json` shows 16 approved items for every skill. Any remaining gap names its cause (no source, repeated verification failure) and what would fix it. |

## Decisions to confirm

- **Description-only skills.** The 20 skills with no indexed text: generate and send to review (the default), or wait until source text is added.
- **Notebook libraries.** Allow scikit-learn for classical ML notebooks, or keep NumPy and pandas only (the default, so learners implement the method themselves).
- **Code languages.** Python only (the default), or also C++ like `templates/code`. C++ would need a C++ reference and a compiler in the sandbox.
