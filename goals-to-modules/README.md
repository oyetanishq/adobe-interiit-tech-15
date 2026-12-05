# Skill-prerequisite graph pipeline

One pipeline for any subject (AI/ML, SDE, product ...). Everything subject-specific is in `domains/<name>/`; the code in `pipeline/` never changes.

```
pip install -r requirements.txt        # Python 3.11+
python pipeline/run.py inspect inputs/curriculum.sqlite     # tables, columns, which table looks like content
python pipeline/run.py new sde                              # copies domains/_template to domains/sde
python pipeline/run.py titles domains/sde                   # distinct resource/section titles, to help draft skills
python pipeline/run.py build domains/sde                    # writes output/sde/
python pipeline/run.py sample output/sde                    # 40-edge labelling sample for teammates
python pipeline/run.py score output/sde labels_a.csv labels_b.csv
```

## What the build does (same for every domain)
1. Reads `skills.csv` (your closed skill list, one regex per skill used only to find supporting text).
2. Maps every unit to skills: `unit_skill.csv` first (hand or LLM-reviewed), else by pattern match on titles (marked `low`).
3. Takes teaching order inside each resource (and chapter-numbered text sources) and counts, per course, which skill is introduced before which.
4. Finds sentences in the content text where a page about skill B refers back to skill A ("recall that", "builds on", "prerequisite" ...).
5. Builds edges: your curated `edges.csv`, plus optional auto-proposed edges from the votes (`[auto_edges]`, flagged `needs_review`).
6. Applies `adjudications.csv` where votes disagree with a curated edge, checks for cycles, removes edges implied by a longer path.
7. Closes each goal over must-precede edges to get its subgraph. Writes CSVs, `graph.db`, `quality_report.md` and `skill_graph_viewer.html`.

## What the viewer shows
Click a skill to highlight everything needed before it. The side panel lists the skill's **resources**: each resource, its units with the exact URL, minutes and difficulty, and the **content files** found in the database for that unit (file name, words, source page). Units with no text in the database say so.
Text is linked to a unit in this order of trust: the resource is a single sheet row (all its files), the file's page URL equals the unit's URL, or the unit id appears in the file name (chunk id). Files of a multi-unit resource that match no unit are listed under the resource and in `resource_files_not_matched_to_a_unit.csv`.
Set `[goals] enabled = false` in `domain.toml` for one graph of the whole subject, without goal profiles (the AI/ML domain is set up this way).
`--extra-chunks FILE --extra-sources A,B` takes the text of some sources from a second database at build time, read-only. No database is ever modified.

## Files per domain
| File | Needed? | Contents |
| --- | --- | --- |
| `domain.toml` | yes | where the units and text live, column names, order and auto-edge settings |
| `skills.csv` | yes | `skill_id,label,domain,level,description,patterns,title_patterns,generic` (`generic=1` for skills too broad for text matching, e.g. "python") |
| `edges.csv` | no | `prereq_skill_id,skill_id,strength(hard/soft),rationale` |
| `unit_skill.csv` | no | `unit_id,skill_ids(a|b|c, first is primary),confidence` |
| `adjudications.csv` | no | decisions on edges where the data disagrees: `keep` or `soften` plus a note |
| `goals.csv`, `goal_skills.csv` | no | goals and their target skills with `priority` (must/should/nice), `source` and `evidence` |

## Starting a new domain (SDE, product ...)
1. `inspect` the database and fill `[source.units]` / `[source.chunks]`.
2. `titles` gives the distinct titles. Draft the skill list from them (by hand or with an LLM), then check it against an outside curriculum or roadmap and add anything missing.
   Suggested granularity rule (our convention, not from a paper): a skill can be assessed with its own short quiz, has at least 2 resources, and takes roughly 2 to 15 hours to learn.
3. Add one regex per skill in `patterns`. Keep it specific (bare words like "gradient" or "estimator" caused false matches before).
4. `build` once. Read `quality_report.md`, then fill `unit_skill.csv` for `unmapped_units.csv`, and review `edges_needing_review.csv`.
5. Define goals with a source for every skill (O*NET/ESCO, job postings, roadmaps, syllabi). Rows with no source are listed in the report.
6. `sample`, have 2 or more teammates label independently, then `score`. Quote that number, not the pipeline's confidence column.

## What to trust
- Measured on the AI/ML data: with only the skills list (no curated edges, no unit map) the automatic mode recovered 12% of the hand-curated edges, and 30% of the edges it proposed matched them. Use it to propose candidates, not to finish the graph.
- `confidence` describes how many independent signals agree (teaching order, quotes, adjudication). It is not accuracy. Only the labelled-sample score in step 6 measures that.
- Text evidence needs text. Units with no content in the DB can only get order-vote or judgement-based edges.
- Quotes are matched by pattern, so a few are only loosely related to the edge they sit on (for example a batch-normalisation sentence shown under gradient descent -> training deep networks). Read the quote before relying on it.


## New in this version: one command from a sheet to graph + viewer + audit

```
python pipeline/run.py new sde                 # copy template to domains/sde, edit domain.toml (columns, [ingest], [llm])
python pipeline/run.py all domains/sde         # ingest -> propose skills/units/edges -> build -> audit -> viewer
```
`all` stops at human gates (review `work/sde/skills_proposed.csv`, save as `domains/sde/skills.csv`, re-run). No LLM configured? It writes
prompts to `work/sde/prompts/`; paste each into any model, save the reply to `work/sde/responses/<same name>.txt`, re-run.
Individual stages: `ingest`, `skills`, `units`, `edges`, `audit`, `sample`, `score`. Logic, backing and limits: **METHOD.md**.
Tests: `python -m unittest discover -s tests -v` (toy domain end to end, no internet).
`work/` holds ingest cache, logs, prompts/responses and proposals; delete it to start clean.
