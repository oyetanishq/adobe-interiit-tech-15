# kb

Turns evidence into a skill list for every goal variant in `taxonomy/goals.json`. The design is in
`plan-full-pipeline.md`.

## What is built

| Plan step                     | State                                                                                   | Where                                  |
| ----------------------------- | --------------------------------------------------------------------------------------- | -------------------------------------- |
| Checks on the input files     | Built                                                                                   | `files.py`                             |
| 1. Source selection and tiers | Built                                                                                   | `select.py`                            |
| 2. Collecting evidence        | Built for the job datasets and for pinned text documents. No model call extracts claims | `datasets.py`, `texts.py`              |
| 3. Normalising to skills      | By name and by the alias table. The model shortlist is not built                        | `normalise.py`, `taxonomy/aliases.csv` |
| 4. Aggregation                | Built                                                                                   | `importance.py`, `batch.py`            |
| 5. Importance                 | Built                                                                                   | `importance.py`, `profiles.py`         |
| 6. Required level             | Built                                                                                   | `proficiency.py`                       |
| 7. Confidence                 | Built                                                                                   | `batch.py`                             |
| 8. Reason and checks          | Built, without the prerequisite pull-in                                                 | `batch.py`                             |
| Storage                       | JSON files in `data/`. Postgres is deferred                                             |                                        |

No model is called by the code. The claims in `data/claims/` were written by reading the saved documents, and the code
accepts a claim only when its quote is found in the saved text.

## What a run gives today

Evidence comes from three job datasets, three employer hiring guides (Amazon, Microsoft, Wipro), the AICTE model
curricula for computer science and chemical engineering, and the GATE 2027 chemical syllabus. Eighteen variants get a
profile: eleven of `sde` and seven of `chemical_core`. The other 65 are skipped, 36 of them because they have no
evidence of their own.

| Variant                          | MUST                                   | SHOULD (first few)                                |
| -------------------------------- | -------------------------------------- | ------------------------------------------------- |
| `sde_entry_level`                | Programming, data structures           | SQL, web backend, web frontend, testing, OOP      |
| `chemical_core_graduate_trainee` | The ten GATE core subjects and two more | Process improvement, project management, safety   |

Levels are 3 where a selection document tests the skill and 2 where only a curriculum or postings support it.

## Commands

Run from `apps/kb`.

```
uv run kb check                       # check goals.json, the registry, the dataset rules, the documents and the aliases
uv run kb tiers                       # the tier of every source; --write puts them in the registry
uv run kb plan                        # sources that would be read for each variant, and what is missing
uv run kb plan --variant sde_backend  # one variant in detail
uv run kb fetch                       # download missing dataset files and pinned documents; write data/manifest.json
uv run kb datasets                    # count skills in the datasets; write data/evidence/ and data/reports/
uv run kb claims                      # check the quoted claims against the saved documents; write data/evidence/
uv run kb run                         # score every variant; write data/out/profiles.json
uv run pytest
```

## Files

| File                                    | Written by    | Holds                                                               |
| --------------------------------------- | ------------- | ------------------------------------------------------------------- |
| `taxonomy/goals.json`                   | Hand          | Goals, variants, and every scoring number                           |
| `taxonomy/source-registry.json`         | Hand          | The sources, with their tier                                        |
| `taxonomy/dataset-rules.json`           | Hand          | Which postings a dataset contributes, and to which variants         |
| `taxonomy/documents.json`               | Hand          | The documents pinned for each text source, at most five per goal    |
| `taxonomy/aliases.csv`                  | Hand          | Phrase to skill, per goal. `ignore` marks a phrase that is no skill |
| `taxonomy/level-crosswalks.json`        | Hand          | Source level scales mapped to the five levels                       |
| `../data-crawl/taxonomy/new-skills.csv` | Hand          | The skill list, shared with the other apps                          |
| `data/claims/<source>.jsonl`            | Hand          | Claims: a phrase, a stance and the quote that supports it           |
| `data/raw/`                             | `kb fetch`    | Downloaded files and document texts. Not in git                     |
| `data/manifest.json`                    | `kb fetch`    | Each file and document with its link, size, hash and date           |
| `data/evidence/<source>.jsonl`          | `kb datasets`, `kb claims` | Evidence records, one per line                         |
| `data/reports/`                         | `kb datasets`, `kb claims` | What was counted, rejected or left unmatched           |
| `data/out/profiles.json`                | `kb run`      | The output document                                                 |

The hand-written files are drafts until a person has reviewed them. A document that a script cannot fetch (a page drawn
by JavaScript) is saved by hand as `data/raw/documents/<document_id>.txt` and is recorded as supplied.

## Where the numbers are

- `taxonomy/goals.json`: the weights of each kind, the curve for posting shares, what a dimension can carry alone, the
  selection floor, the cut-offs and the confidence numbers. Code reads them from there.
- `src/kb/profiles.py`: which evidence feeds which dimension, and which sources are defining or strong for a kind.
- `taxonomy/dataset-rules.json`: `min_postings`.

## Evidence records

One JSON object per line. `evidence_id`, `source_id` and `goal_id` are required.

| Field                  | Meaning                                                                    |
| ---------------------- | -------------------------------------------------------------------------- |
| `skill_id`             | Canonical skill. Empty means the phrase is waiting in the candidate queue  |
| `stance`               | `requires`, `prefers`, `mentions` or `absent`                              |
| `variants`             | The variants the claim is about. Empty means the whole goal                |
| `dimension`            | Set only by an adapter that measured one dimension directly                |
| `count`, `total`       | A counted measure: postings that list the skill, marks on it, panel votes  |
| `level`, `level_scale` | A level signal in the source's own scale                                   |
| `document_id`          | The document the claim came from                                           |
| `locator`, `quote`     | Where it is in the document, and the quoted span                           |
| `senior`               | True when the claim is about a more senior level than entry                |
| `verified`             | True for a table row, or once code has found the quote in the source       |
| `checked_by`           | The person who checked it                                                  |
