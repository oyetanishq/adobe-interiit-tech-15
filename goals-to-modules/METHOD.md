# Method: how the skill graph is built, and what backs each step

One sentence: **skills are nodes; an edge A→B means "A should be learned before B"; edges are accepted only on stacked, inspectable evidence; an LLM may propose but never decides; accuracy is measured by blinded human labels, not asserted.**

## Pipeline (one command: `python pipeline/run.py all domains/<name>`)

| # | Stage | Input → output | Who decides |
|---|---|---|---|
| 1 | Ingest | sheet of units with URLs → `work/<name>/content.db` (chunks + FTS), `ingest_log.csv` | code; only rows allowed by `[ingest]` (e.g. "Ingest candidate"), "Link only" never downloaded |
| 2 | Skills | unit titles → `skills_proposed.csv` → **human** → `skills.csv` | LLM proposes (or prompt pack); code rejects bad ids/regex; human accepts |
| 3 | Unit→skill | units + skills → `unit_skill_proposed.csv` (pattern ∪ TF-IDF ∪ LLM) → `unit_skill.csv` | closed vocabulary; "high" confidence is never auto-assigned |
| 4 | Edges | teaching-order votes + text → `edges_proposed.csv` → `edges.csv` | LLM verdict + code check that the quote occurs verbatim; needs ≥ N courses ordering it that way |
| 5 | Build | everything → `skills.csv`, `skill_prerequisites.csv`, `resource_skill_map.csv`, `graph.db`, viewer HTML | code (deterministic) |
| 6 | Audit | outputs → `audit_report.md`, `provenance.json` | code invariants |
| 7 | Validate | sample → blinded labels → `validation_report.csv` | **humans** (the only accuracy measurement) |

Steps 2-4 stop at a human gate by default. `--accept-proposed` skips the gate and exists for tests only.

## Evidence for an edge A→B (stage 4/5)
1. **Teaching-order votes.** In each course (sheet unit order; or chapter-numbered text pages) the first unit teaching A comes before the first unit teaching B. One vote per course. Reverse votes are counted and shown.
2. **Back-reference quote.** A sentence in B's content that mentions A (preferring cues like "recall that", "builds on", "prerequisite"), stored with the chunk id. The audit re-checks that it exists verbatim.
3. **Curated judgement** (rationale text) and optional **adjudications** (e.g. soften a disputed edge).
4. **Structure rules.** Cycles are an error (curated) or dropped weakest-first (auto). Transitive reduction: a hard edge implied by a hard path is removed; a soft edge implied by any path is removed.

`confidence` = how many signals agree. It is **not** a probability of being right.

## What is backed by literature, and what is our own design
Honest split, because the literature backs the *ingredients*, not our exact recipe:
- Prerequisite relations can be inferred from course/teaching order and from references in text: Liang et al., EMNLP 2015 (D15-1193); Pan et al., ACL 2017 (P17-1133).
- Prerequisites as a partial order over skills, and "outer fringe" of learnable next skills: Knowledge Space Theory (Doignon & Falmagne; arXiv 1511.06757).
- LLM-built prerequisite graphs are error-prone: InstructKG (arXiv 2602.17111) reports ~38% human agreement and ~28% reversed-direction errors → the reason for "LLM proposes, code validates, human accepts" and for direction checks in the labelling study.
- Skill-level (not item-level) modelling improves fit in learner modelling: Cen, Koedinger, Junker 2006 (LFA); Feng, Heffernan 2009.
- **Our own design (not proven by those papers):** the particular vote+quote+judgement stack, the confidence rule, the reduction rule, the skills-first closed vocabulary. These stand or fall on the validation study below.

## Proof, in three layers
1. **Mechanical (automatic).** `audit_report.md`: DAG, endpoints valid, reduced, every unit mapped, every skill taught, every quote verbatim in the cited chunk. `provenance.json`: sha256 of inputs, config and outputs. Unit tests (`python -m unittest discover -s tests`) run the whole flow on a toy domain, including an invented LLM quote that must be rejected and a corrupted graph that the audit must catch.
2. **Measured accuracy (needs people).** `run.py sample <out>` draws ~40 pairs: real edges (stratified by confidence), **decoys** (real edges reversed), and two **baseline arms** (most-similar non-edges; random non-edges). 2-3 teammates label blindly (must / helpful / reverse / unrelated). `run.py score` reports direction agreement with Wilson 95% CI, strength agreement, decoy rejection, baseline "claimed prerequisite" rates, per-confidence agreement and inter-labeller kappa. Read it as: pipeline agreement should be clearly above the similarity and random arms, decoys should be rejected, kappa should be reasonable. If labellers accept decoys, the labels are unusable, not the graph validated.
3. **What cannot be claimed.** No edge is "proven". Judgement-only edges (no vote, no quote) are listed in the audit; review them first. Scoring against your own curated AI/ML edges is circular and is not accuracy.

## Limits
- Ingest runs only where the URLs are reachable; YouTube transcripts and "Link only" resources are deliberately not downloaded (licence).
- Teaching-order votes need ≥ `min_units` ordered units per course and several courses per domain; thin domains rely more on text and judgement.
- Goal layers (role → required skills) are optional and need external sources (O*NET/ESCO, postings); AI/ML build has them off.
