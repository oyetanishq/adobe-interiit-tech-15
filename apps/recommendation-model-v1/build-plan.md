# Path engine v1: build plan

Status: plan only, nothing built. Written 2026-11-21.

This plan turns `plan.txt` into build steps. The design itself is already fixed in the report (section 5 student model,
section 7 planning, section 8 adaptation); this file says what to build first, in what order, and how each step is
tested.

## 1. What v1 is

One Python package that turns a goal and a student's evidence into a weekly, timed list of modules, and revises that
list when new evidence arrives.

|                | Contents                                                                                                                                                                         |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| In             | Goal variant id. Student profile: deadline, hours per week, preferences, topics already covered by their courses. Evidence rows: grades, claims, test scores, completions. Today's date. |
| Out            | A plan: modules, practice sets and checks placed in weeks, each with hours and a reason code, plus a rule check and a fingerprint (a hash of the plan).                          |
| Out, on review | A new plan version and a change record: what triggered it, what was added, moved or parked, and the evidence behind it.                                                          |

The engine makes no model calls and reads no database. The same inputs always give the same bytes.

## 2. Decisions

| #   | Decision                                                                                                       | Why                                                                                                                                                         |
| --- | -------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | A deterministic engine. No trained model and no LLM inside it.                                                 | There are no interaction logs to train on, and the organisers require personalisation to be algorithmic. The chat layer turns reason codes into sentences.  |
| 2   | Pure functions. The caller passes the date; the API owns all storage.                                          | Re-runs are identical, reset is trivial, and an admin edit is handled by computing again.                                                                   |
| 3   | Standard library only at run time.                                                                             | The reference mastery model is already standard-library code, and the image stays small.                                                                    |
| 4   | Student state is an append-only list of evidence rows. Mastery is computed from it by porting `report/reference/mastery/`. | It is written and has 13 tests. The brief (2.2) requires each item's source to be recorded and weighted, which this does.                        |
| 5   | Goal to skills is an input, not built here.                                                                    | `goals.json` already holds skill, target level and priority. The engine in `apps/kb` will later write the same format.                                      |
| 6   | The prerequisite graph is a reviewed seed file.                                                                | At 108 topics, review by a person is cheaper and more reliable than automatic extraction. A model may propose edges; a named person approves them.          |
| 7   | Time per module is the module's stated hours times a personal pace factor. A struggling student gets a prerequisite check first, not more time. | The report's notes cite Koedinger (2023): students differ in starting knowledge far more than in learning rate.                |
| 8   | The deadline is fixed and scope gives way: COULD skills are parked first, then SHOULD.                         | Report section 8. Adaptation always ends, and the student is told what was dropped.                                                                         |
| 9   | A separate verifier re-checks every plan. A plan is stored only if it passes.                                  | It shares no code with the planner, so a bug in one is caught by the other.                                                                                 |
| 10  | Build against a small hand-made knowledge base first.                                                          | The real data is not ready (section 4), and the engine should not wait for it.                                                                              |

## 3. Scope

**In v1**

- Gap analysis: goal targets minus what the student has shown.
- A weekly plan under an hour budget and a deadline, with module-level detail for the next two weeks.
- Six adaptation triggers and the four-step response when the student falls behind.
- The verifier, plan versions with diffs, and fingerprints.
- A persona benchmark that runs with one command.

**Not in v1**

- The semester course planner (the constraint solver in report section 7). v1 only receives the topics that the
  student's courses cover, so it never assigns them twice.
- Deriving skills from a goal (`apps/kb`).
- Writing or grading questions. Checks are placeholders that name a topic and a level; scores arrive as evidence rows
  from the simulator or the admin page. The brief allows simulated scores for demonstrating adaptation.
- Chat wording, and the diagnostic test.

## 4. Where the data stands

Measured on the files in `apps/data-crawl` on 2026-11-21.

| What the engine needs               | What exists                                                                                         | Gap                                                                            |
| ----------------------------------- | --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Skills and topics                   | 22 skills, 108 topics, each with a level and an order                                               | None                                                                           |
| Goal profiles                       | 2: `software_placement` and `core_chemical_career`, 12 skills each with priority and target level   | `apps/kb` lists 60 variants, but none has skills attached yet                  |
| Prerequisite edges                  | No file                                                                                             | **Blocks sequencing.** Must be written and reviewed                            |
| Modules per topic                   | 49 of 58 software topics have a module. 0 of 44 chemical topics. 0 of 6 shared topics               | **Blocks the second goal.** The catalogue run was only done for software       |
| Module-to-topic links               | 259 links, all still `proposed` by a model. 109 of 303 modules have no link and cannot be scheduled | Review the links for MUST skills at least                                      |
| Module hours                        | All between 1.0 and 3.1 hours; 246 from lesson counts, 57 are model estimates                       | Acceptable for v1                                                              |
| Resources                           | 78, of which 51 are link-only with no modules. None has been verified by a person                   | Review before seeding                                                          |
| Questions for checks                | None                                                                                                | Out of scope for v1; evidence is injected                                      |

## 5. How it fits together

```mermaid
flowchart LR
    S[seed files] --> KB[load and validate]
    E[evidence rows] --> ST[state: mastery per topic]
    KB --> ST
    G[goal profile] --> GAP[gaps: target minus shown]
    ST --> GAP
    GAP --> T[tasks: modules, practice, checks]
    T --> SCH[schedule into weeks]
    P[profile: deadline, hours] --> SCH
    SCH --> V{verifier}
    V -- pass --> PLAN[plan version + fingerprint]
    V -- fail --> ERR[error, nothing stored]
    PLAN --> AD[review: triggers and responses]
    E --> AD
    AD --> SCH
```

```
apps/recommendation-model-v1/
  src/recmodel/
    kb.py          load and validate seed files, build the prerequisite graph
    state.py       evidence rows -> mastery and status per topic and skill
    gaps.py        goal profile minus state -> topics to learn and the level needed
    tasks.py       topics -> modules, practice sets, checks
    schedule.py    weekly capacity, buffer, placement
    verify.py      independent rule check, fingerprint
    adapt.py       triggers, responses, change record
    api.py         public calls: load_kb, state, build_plan, review, verify
  tests/fixtures/kb-mini/     hand-made knowledge base: 12 topics, about 20 modules, one goal
  bench/                      personas, simulator, test suites, report
```

Rules that keep it repeatable: no wall clock (the date is an argument), no randomness except a generator seeded from a
hash of the inputs, sorted iteration everywhere, canonical JSON for output, and every threshold read from
`policy/thresholds.json` so the admin page can change it.

## 6. Build phases

Phase 0 runs alongside phases 1 to 3 and is owned by whoever owns data. Phases 1 to 5 are the engine, in order. Phase 6
can start once phase 3 is done.

| Phase | Work | Exit test | Person-days |
| ----- | ---- | --------- | ----------- |
| **0. Data** | Write `prerequisite_edges.csv`: edges inside a skill come from the topic order and only set sequence; edges between skills are proposed by a model from the closed topic list, approved by a named person, and are the ones that block. Run `datacrawl catalogue --goal core_chemical_career`. Fill the 9 uncovered software topics. Review module-to-topic links for the MUST skills of both goals. Assemble `seed/` in the report's Appendix B layout, with `thresholds.json` taken from the defaults in report sections 5 and 8. | The validator passes on the real seed: every MUST topic of both goals has a verified module, the graph has no cycle, every id resolves. | 3–5 |
| **1. Skeleton** | uv project on Python 3.12 with a test command. The 12-topic fixture. Loader and validator. Canonical JSON and the fingerprint helper. | The fixture loads. Five deliberately broken fixtures are each rejected with a named error. | 1–2 |
| **2. State** | Port `mastery.py` and its 13 tests without changing the model. Read thresholds from file. Add the eight statuses from report section 5 (unknown, claimed, completed-unverified, struggling, developing, proficient-unconfirmed, demonstrated, stale). | The 13 tests pass. A shuffled evidence list gives the same output. The traced student in report section 5 reproduces. | 1–2 |
| **3. Path builder and verifier** | Gaps per topic, skipping demonstrated topics and topics covered by courses. For each gap topic: the shortest set of modules that reaches the needed level, one practice set, one check. Weekly capacity from stated hours, exam weeks and pace; a fifth kept as buffer. Place by priority, then least slack, then prerequisite order, then id. When MUST work does not fit, return the shortfall in hours instead of running past the deadline. Verifier checks: every id exists, prerequisite order, weekly budget, deadline, nothing on demonstrated topics, no module twice, every MUST gap covered or declared as shortfall. | Beginner, intermediate and strong fixture students all get plans that pass the verifier, and the strong student's plan is shorter. Ten runs give one fingerprint. | 3–4 |
| **4. Adaptation** | Plan versions, diffs and the change record. Six triggers: weak result, repeated miss, fast mastery, completed but untested, missed week, slow pace. Four responses in order: absorb into buffer, compress, park lower-priority skills, ask the student to choose. The current week is frozen, and at most one automatic version is made per week. A forecast of the chance of finishing the MUST list. | Twin test: the same student after a strong and after a weak quiz gets two different plans, each with a reason. Three missed weeks walk through all four responses. Removing the new evidence restores the original fingerprint. | 4–5 |
| **5. Benchmark on real data** | Persona generator (reuse `report/reference/personas/`). A simulator that produces evidence from a hidden true skill level. The suites in section 7 and a one-command report. | Zero verifier failures across at least 50 personas for each goal. The report is generated by one command. | 3–5 |
| **6. API** | The API imports the package. Tables for evidence (append-only), plan versions and change records. Endpoints to get a plan, add evidence and run a review. An admin edit triggers a recompute. The api image is built from `./apps/api` today, so the build context has to widen to reach this package. | After `docker compose up`: enter a profile and get a plan; inject a weak quiz and see the plan change with a reason; reset and get the first fingerprint back. | 2–3 |

Total: about 17 to 26 person-days. These are estimates. The report's section 16 budgets roughly 26 for the same pieces.

## 7. How v1 is judged ready

| Suite         | Passes when                                                                                                             |
| ------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Validity      | No plan fails the verifier.                                                                                             |
| Repeatability | Ten runs, and a run with shuffled input order, give the same fingerprint.                                               |
| Twin          | Strong and weak versions of one student diverge in the expected direction: one gains scope, one gains a prerequisite.   |
| Missed weeks  | Three idle weeks produce absorb, compress, park and then a clear "this date cannot be met" with options.                |
| Admin edit    | Changing one module's hours changes only the plans that use it; reverting restores every fingerprint.                   |
| Baseline      | Against a fixed syllabus order, the report shows MUST coverage by the deadline, repeated hours and prerequisite breaks. |

## 8. Risks and cut order

| Risk                                                          | Response                                                                                        |
| ------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Chemical modules take longer to collect and review than hoped | Start phase 0 now. The software goal alone can carry phases 1 to 5.                             |
| A wrong prerequisite edge gives a wrong sequence              | Only reviewed edges block. Every edge keeps its source and reviewer, and the plan can show it.  |
| No questions exist, so checks cannot be taken in the product  | Scores are injected as evidence. This is enough to demonstrate adaptation, which the brief allows. |
| Two skill lists drift apart (22 skills here, 385 in `new-goals.json`) | Decide the canonical one before phase 0 (section 9).                                    |
| Thresholds are starting values, not measured                  | They live in one file and are tuned on the personas in phase 5.                                 |

Cut in this order if behind: the forecast (use buffer use and latest start dates only); the "shorter equivalent module"
part of compress; the slow-pace trigger; any baseline beyond fixed order.

Never cut: the verifier, fingerprints, the twin test, evidence rows with their source.

## 9. Decisions needed from the team

1. **Which skill list is canonical.** Recommended: the closed 22-skill list, because it is the only one with topics and
   modules. Variants then become extra goal profiles over the same skills.
2. **Which goals v1 ships.** Recommended: `software_placement` and `core_chemical_career` first, because the brief asks
   for dissimilar goals. `sde_backend` comes third, once the web-backend topics have modules.
3. **Level scale.** The seed files use levels 1 to 4; `apps/kb/plan.md` proposes 1 to 5. Recommended: the engine takes
   1 to 4, and the kb plan settles how level 5 maps.

## 10. The papers from `plan.txt` and how each is used

All nine papers listed in `plan.txt`, by type. Six are used; three are not, and the reason is given.

| Type | Paper | Used in v1 for |
| ---- | ----- | -------------- |
| 1 | [Curriculum versus labour-market alignment](https://arxiv.org/html/2608.12356v1) | Not built in this package, and not used for now. Its span-grounded extraction method is in the parked `apps/kb/plan-full-pipeline.md`. The goal profiles this engine reads come from `apps/kb/plan.md`, which counts skills in job datasets. |
| 2 | [InstructKG](https://arxiv.org/html/2602.17111) | Phase 0. A way to propose prerequisite edges, each with an evidence excerpt. A person approves every edge, because the paper's own edge correctness is 58–85% by course. |
| 3 | [Nabizadeh et al. 2020, adaptive path with auxiliary learning objects](https://web.ist.utl.pt/~daniel.j.goncalves/publications/2020/1-s2.0-S0360131519303264-main.pdf) | Phases 3 and 4. A per-student time budget, and extra material added when a result falls short of what was expected. |
| 3 | [PersonaPath](https://arxiv.org/html/2609.18861v1) | Phase 5. Path metrics (prerequisite breaks, coverage). Also the evidence for decision 1: the best LLM passed 29.5% of cases when writing the path itself. |
| 3 | [LLM plus sequential recommendation](https://www.sciencedirect.com/science/article/pii/S0169023X2600042X) | **Not used.** Sequential recommendation is trained on interaction logs, which this project does not have. Only the title was read (paywalled); re-check if someone gets the full text. |
| 3 | [Knowledge tracing plus reinforcement learning](https://journals.sagepub.com/doi/10.1177/10554181261461016) | **Not used.** Needs logs to train both models, and its results rest on about 300 students across simulated institutions. Cite it in the report as an approach considered and ruled out. |
| 4 | [IntelliCode](https://arxiv.org/html/2512.18669v1) | Phases 2 and 6. The shape of the student state: versioned, one writer, mastery plus a review schedule. |
| 4 | [DeepTutor](https://arxiv.org/html/2604.26962v3) | **Not used in this package.** It is about tutoring and learner memory in conversation, so it belongs to the chat layer. |
| 4 | [GenMentor](https://arxiv.org/html/2501.15749v1) | Phase 5 baseline. It is the closest published end-to-end system, so its pipeline shape is what v1 is compared against. |

### Summary by stage

| Stage in `plan.txt`    | Built from                                                                                                                         |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| 1. Goal to skills      | Input from `goals.json`. Method lives in `apps/kb/plan.md` (posting counts from job datasets, plus a selection table per goal).    |
| 2. Ordering            | Reviewed prerequisite file. InstructKG is used only as a way to propose edges with an evidence excerpt.                            |
| 3. Path and time       | Report section 7 weekly scheduler. Nabizadeh et al. (2020) for the time budget and for adding material after a shortfall. PersonaPath for path metrics. |
| 4. Student state       | Report section 5 evidence ledger. IntelliCode for the versioned, single-writer state.                                              |
| Baseline to compare to | GenMentor's pipeline shape, and a fixed syllabus order.                                                                            |
