# recmodel2: the roadmap engine, v2

v2 keeps v1's job: one dated roadmap for a goal plus the semester's courses. It adds what v1 left out: a
quiz after each topic, an estimate of what the student has mastered, and a roadmap that changes on quiz
results. The design and the papers behind it are in [plan.md](plan.md). This file says how to run what is
built, how it works, and what the first evaluation shows.

Like v1, the engine is plain code: no model call, no clock read, no database. The same graph, profile,
event log and date always give the same roadmap, with the same fingerprint. v2 depends on v1
(`../recommendation-model-v1`) as a library and reuses its calendar, enrolment, state, compress and checker.

## Run it

Needs [uv](https://docs.astral.sh/uv/). From this folder:

```
uv sync
uv run recmodel2 demo           # the scripted walk-through on the seed student
uv run pytest                   # 52 tests, about 20 seconds
uv run recmodel2 build          # compile the seed files into data/kg.sqlite
uv run recmodel2 gate           # the quiz bank's checks and citation scores
uv run python tools/run_eval.py --students 10     # the evaluation, about 2 minutes; writes eval/
```

Build, adapt and check a roadmap by hand:

```
uv run recmodel2 plan   --student seed/students/S001.json --today 2025-08-04 --out plan.json
uv run recmodel2 quiz   --student seed/students/S001.json --plan plan.json --quiz-id topic:programming.testing_debugging:L2
uv run recmodel2 adapt  --student seed/students/S001.json --today 2025-08-18 --plan plan.json --events events.json
uv run recmodel2 verify --student seed/students/S001.json --plan plan.json
```

`adapt --accept shift|compress --out next.json` writes the chosen roadmap as the next version.

From Python:

```python
from datetime import date
from recmodel2.graph import load_graph
from recmodel2.plan import build_plan
from recmodel2.adapt import adapt, accept
from recmodel2.verify import verify

graph = load_graph("data/kg.sqlite")
plan = build_plan(graph, profile, events, date(2025, 8, 4))
proposals = adapt(graph, profile, events, date(2025, 8, 18), plan)   # proposals["shift"], proposals["compress"]
assert verify(graph, profile, events, accept(proposals, "shift")) == []
```

## How it works

```mermaid
flowchart TD
    SEED[v1 seed CSVs + v2 seed] --> BUILD["build (graph.py)"]
    BUILD --> KG[(data/kg.sqlite)]
    KG --> MASTERY
    PROFILE[profile] --> MASTERY["1: mastery per topic and level (mastery.py)"]
    EVENTS[event log] --> MASTERY
    MASTERY -- "outcomes as v1 score events" --> NEED["2: v1 state and modules still needed"]
    NEED --> QUIZ["3: add quizzes (quizplan.py)"]
    QUIZ --> CUT["4: in compress mode, v1's exact cut"]
    CUT --> WEEKS["5: week for each entry (solve.py)"]
    WEEKS --> DAYS["6: fill the days, twice (fill.py)"]
    DAYS --> KEEP{"solver's roadmap no later, and moves less?"}
    KEEP -- yes --> PLAN[roadmap]
    KEEP -- no --> PACKED[v1's packing] --> PLAN
    PLAN --> CHECK["independent check (verify.py)"]
```

One call, `build_plan(graph, profile, events, today)`, runs steps 1 to 6.

**The graph.** `recmodel2 build` compiles v1's seed CSVs, v2's calendar, the quiz bank and the proposed
edges into one SQLite file with two tables, `nodes` and `edges`. `load_graph` reads it back as v1's own
knowledge-base object, so v1's code runs on it unchanged: v1 builds a roadmap with the same fingerprint from
the file as from the CSVs. The file holds no student data. A prerequisite edge with status `proposed` is
kept in the graph and never blocks; a person changes it to `approved` in `seed/proposed_edges.csv`.

**Mastery.** Each answer updates a Bayesian knowledge tracing (BKT) estimate for that topic and level:
the probability the student knows it. When a quiz is finished, the estimate decides the outcome.

| Estimate after the quiz | Outcome | What changes |
| --- | --- | --- |
| 0.95 or more | mastered | The level counts as shown. Modules at or below it that are not done are skipped |
| Under 0.40 | weak | The level is lowered and a repair opens: review of a prerequisite that looks like the cause, then 5 practice questions; or the practice alone |
| Between | between | Nothing. The skill's mixed quiz asks about the topic again |
| Under 0.40 a third time | flagged | No further repair. The topic is listed for a person |

A prerequisite "looks like the cause" when its own tested estimate is under 0.60, or when the missed
questions are tagged with it. The outcome is handed to v1 as one of its own `score` events. That one
bridge is why v1's state, its choice of modules and its checker all work on quiz results unchanged.

**Quizzes.** Four kinds, each placed only where the bank has enough questions:

| Quiz id | Placed | Questions |
| --- | --- | --- |
| `topic:<topic>:L<level>` | After the last module of that topic and level | 5 |
| `mixed:<skill>` | After the skill's last work, when at least two of its topic-levels are quizzed | 8 |
| `check:<module>` | First, when the student says "I already know this" | 3 |
| `practice:<topic>:L<level>:<n>` | After a weak result (and after the review, if there is one) | up to 5 |

A claim takes the module out, as in v1, but only until its check is taken. Then the answers decide: three
right shows the level, anything less puts the module back. Every answered question shows the right answer
and the passage it rests on.

**The solver.** CP-SAT chooses the week each entry is released in, one objective at a time: least movement
from the previous roadmap (on a replan), then study order. On a first build it keeps the study order, and
the proven answer is the same days v1's packing gives. Four things to know:

- The budget is CP-SAT's deterministic time, so a result does not depend on the machine.
- When an objective is not proven optimal inside the budget, the best answer found is kept and
  `solver.proven` is false. The roadmap still obeys every rule.
- The week model lets one entry run over the end of a week, so it only approximates the days. Each solve is
  therefore filled day by day next to plain packing, and the solver's roadmap is kept only when it is no
  later and really moves less. `solver.movement` gives both numbers and `solver.why_not` says which won.
- The gain is small. See the evaluation below.

**Adapting.** `adapt` never replaces a roadmap. It returns what the new quiz results mean and two complete
proposals, shift and compress, each with its change list. A change is one of v1's words (added, skipped,
dropped, shortened, restored, retimed, moved) or `shifted`: other days, same week. `moved` means another week.

**Checking.** `verify` runs v1's checker on the roadmap with its quizzes taken out, then v2's rules: a
quiz comes after the work it tests, is never split, is never placed again once taken, asks no more
questions than the bank holds; a weak result has its practice; nothing starts before its released week;
the buffer still holds once quiz minutes are counted.

## What the roadmap and the log gain

Events, on top of v1's:

| Event | Fields | Effect |
| --- | --- | --- |
| `answer` | `quiz_id`, `item_id`, `correct`, `at`, optional `session_id` | Updates the estimate for the question's topic and level |
| `quiz_finished` | `quiz_id`, `at`, optional `session_id` | Closes the sitting. Outcomes are decided here, not on each answer |

Roadmap fields, on top of v1's: `quizzes` (each quiz with its day and what it tests), `mastery` (estimates,
open repairs, flagged topics), `solver` (used, proven, objectives, movement, why not) and day entries of
kind `quiz` and `practice`.

## The quiz bank

210 questions: 10 for each of the 21 topic-levels of the 14 topics that have hand-written modules
(programming and DSA). Four options each, one keyed. The target is 15 per topic-level; the goal
`sde_entry_level` has 68 topic-levels, so this is the first 21.

- **Sources.** Every question quotes one paragraph of an English Wikipedia article: 62 articles, listed
  per topic in `seed/quiz/sources.json`, text under CC BY-SA 4.0, each pinned to the revision fetched.
  The 201 cited paragraphs are in `seed/quiz/passages.jsonl` with title, link, revision and licence, and the
  student is shown them after answering. Wikipedia was my default because the crawl lists no resource as
  adaptable. `tools/fetch_passages.py` fetches the articles again; a newer revision renumbers paragraphs.
- **Who wrote them.** Three Claude subagents, one per group of topics, each told to quote exactly and to
  write fewer questions sooner than pad. No person has reviewed them. The writers flagged thin spots: nothing
  in the articles covers "binary search on the answer", the top-k heap pattern, the cases of the master
  theorem or path sums, so those modules are tested through neighbouring material.
- **Code checks** (`bank.py`, run by every build): the quote is in the cited paragraph word for word, 6 to 60
  words, four distinct options, one key, no "all of the above". All 210 pass.
- **The gate** (`gate.py`, after ALCE): two checks by a judge that did not write the question.
  *Key agreement*: a Claude subagent that saw only the question and options, with no key and no passage,
  picked the keyed option on 210 of 210. It called one question debatable
  (`dsa.dynamic_programming.L3.q03`: the loop version uses less space only if it keeps just the last two
  values, which the question does not say). *Citation recall*: does the quote, read alone, support the keyed
  answer? This check was started and then stopped before it finished, so there is no number for it.
  `seed/quiz/judgements/support_input.jsonl` is the input a judge needs; verdicts go in `support.jsonl`
  beside it and the next build picks them up.
- **Held questions.** A question a judge marked unsupported, or answered differently from the key, stays in
  the graph with status `held` and no quiz serves it. None is held today: `recmodel2 gate` reports 210 served.

ALCE scores citation recall and precision separately. Here each question cites exactly one passage, so a
citation that does not support the answer is the only way to be imprecise and the two numbers are the same.

## Evaluation

`tools/run_eval.py` runs every system on the same simulated students, step by step: the student follows the
roadmap, answers quizzes, misses days and makes claims, and the roadmap is rebuilt when something changes.
The numbers below are from 10 students (2 low, 6 average, 2 high: PersonaPath's 1:3:1 mix), starting on
4 August 2025, with placeholder questions for every topic and level so the quiz loop covers the whole goal.
The full output is in [eval/report.md](eval/report.md) and `eval/report.json`.

| Measure | v2 | v2 without the solver | v2 with score thresholds in place of BKT | v2 without the quiz loop | v1 |
| --- | --- | --- | --- | --- | --- |
| Final pass (students, all three tests) | 9 | 10 | 9 | 2 | 2 |
| Validity pass | 10 | 10 | 10 | 10 | 10 |
| Adaptivity pass | 10 | 10 | 10 | 2 | 2 |
| Efficiency pass | 9 | 10 | 9 | 10 | 10 |
| Share of roadmaps that pass the checker | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Goal topic-levels truly mastered | 0.3882 | 0.3897 | 0.4647 | 0.0559 | 0.0559 |
| Mean true accuracy on the goal | 0.7608 | 0.7596 | 0.7687 | 0.6511 | 0.6511 |
| Wrong claims caught | 10 of 10 | 10 of 10 | 10 of 10 | 0 of 10 | 0 of 10 |
| Minutes on work already known, per student | 0.0 | 0.0 | 15.0 | 0.0 | 0.0 |
| Study hours per student | 215.8 | 215.2 | 223.4 | 206.9 | 206.9 |
| Quiz questions per student | 454.0 | 453.4 | 506.1 | 0.0 | 0.0 |
| Cog-Gap (lower is closer) | 0.3964 | 0.3976 | 0.3908 | 0.4032 | 0.4032 |
| Stalled stretches of 5 steps, per student | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| Tracking error (predicted against true accuracy) | 0.1104 | 0.1117 | 0.1077 | n/a | n/a |
| 'Mastered' calls that were right | 348 of 756 | 345 of 752 | 396 of 824 | 0 of 0 | 0 of 0 |
| 'Weak' calls that were right | 93 of 100 | 95 of 102 | 203 of 243 | 0 of 0 | 0 of 0 |
| Replans per student | 18.8 | 19.0 | 28.5 | 8.2 | 8.2 |
| Replans the solver ran on | 174 | 0 | 0 | 0 | 0 |
| of which proven optimal | 170 | 0 | 0 | 0 | 0 |
| of which its roadmap was kept | 27 | 0 | 0 | 0 | 0 |
| Weeks of movement, as built | 3693 | 0 | 0 | 0 | 0 |
| Weeks of movement if always packed | 6010 | 0 | 0 | 0 | 0 |

How to read it:

- **The three pass tests are PersonaPath's, in this setting's terms, and the cut-offs are ours.** Validity:
  every roadmap the student got passes the checker. Adaptivity: every wrong claim was caught and at most 5%
  of study time went on work already known. Efficiency: every roadmap fitted, the goal work was finished by
  the hard date, and progress never stalled for 5 steps.
- **Every roadmap from every system passed the checker.** That is the point of deciding by code.
- **v1 fails adaptivity for 8 of 10 students for one reason: it trusts a claim.** A student who wrongly says
  "I already know this" never studies the module. v2's three-question check caught all 10 wrong claims.
- **True mastery is the simulator's hidden accuracy reaching 80%.** v2 gets 39% of the goal's topic-levels
  there against 6% for v1, for 9 more study hours and 454 quiz questions per student. Read this with care:
  in the simulator an answered question with feedback raises accuracy because Koedinger's result says so,
  and v1 asks no questions.
- **A "mastered" call after five questions is right under half the time** (348 of 756) against the 80%
  line. A "weak" call is right 93 times in 100. Five answers cannot tell 70% from 90%. Today a wrong
  "mastered" only stops further practice on that topic; the claim check needs three of three right.
- **The plain score rule led to more true mastery than BKT (46% against 39%)**, because it calls "weak"
  more often and each weak call adds practice. BKT's 0.40 cut-off is stingy. Both findings say the quiz
  numbers need tuning before the BKT rule is preferred on evidence.
- **The solver's gain is real but narrow.** It ran on 174 replans and proved 170 optimal. Its roadmap beat
  plain packing on the days in 27 of them, all for the four students whose pace is not 1.0. For those, work
  moved 39% less in total (3,693 weeks against 6,010). For the six average students it never won, and packing
  was kept. One low student got one roadmap that did not fit with the solver on, and none with it off.
- **Cog-Gap barely differs between systems.** PersonaPath's measure compares mastery with difficulty; here
  every system teaches the same modules in nearly the same order, so it does not separate them.

With only the written questions (21 of the goal's 68 topic-levels), v2 reaches 13% true mastery against 6%,
still catches all 10 wrong claims, and all 10 students pass: see
[eval/report-written-bank.md](eval/report-written-bank.md).

What the evaluation does not show: anything about real students. The students are simulated, the learning
model is assumed, and the cut-offs are ours. The two LLM baselines were not run.

## What needs a model, and has not been run

The engine never calls a model. Four offline steps can, through `llm.py` (LiteLLM, configured like
`apps/data-crawl`: `LLM_MODEL`, `LLM_API_KEY`; install with `uv sync --extra llm`). No model is configured
in this repo, so each is tested only with a stand-in function that returns canned replies.

| Step | Code | State |
| --- | --- | --- |
| Direct-prompt and GenMentor-style baselines | `baselines.py` | Written and tested with a stand-in. Not run |
| Model judge for proposed edges | `propose.judge_with_model` | Written and tested with a stand-in. Not run, and it needs lesson text the crawl does not hold |
| Model quiz writer | `quizgen.py` | Written and tested with a stand-in. Not run |
| Model judge for the bank | `gate.judge_with_model` | Written and tested with a stand-in. Not run: the one set of verdicts in `seed/quiz/judgements` came from a Claude subagent |

## Where things live

| Path | What |
| --- | --- |
| `src/recmodel2/graph.py` | The SQLite graph: build, load as v1's knowledge base, queries |
| `src/recmodel2/mastery.py` | BKT, quiz outcomes, repairs, and the translation into v1's events |
| `src/recmodel2/quizplan.py` | Which quizzes go where in the list of work |
| `src/recmodel2/solve.py` | The CP-SAT week model |
| `src/recmodel2/fill.py` | v1's day placer with release dates |
| `src/recmodel2/plan.py` | `build_plan`: the whole pipeline |
| `src/recmodel2/adapt.py` | Outcomes, the two proposals, the change list |
| `src/recmodel2/verify.py` | The independent check |
| `src/recmodel2/quiz.py` | Which questions a sitting asks; the feedback after an answer |
| `src/recmodel2/bank.py`, `gate.py` | The quiz bank's format and code checks; its citation scores and held questions |
| `src/recmodel2/propose.py` | Prerequisite edges proposed from lesson order |
| `src/recmodel2/evaluate.py`, `sim.py` | Simulated students and the evaluation |
| `src/recmodel2/baselines.py`, `quizgen.py`, `llm.py` | The steps that need a model |
| `src/recmodel2/settings.py`, `seed/policy.json` | v2's numbers. All are starting values |
| `seed/quiz/` | Questions, cited passages, source list, judges' verdicts |
| `seed/proposed_edges.csv` | Proposed edges. Change `status` to `approved` to make one block |
| `tools/` | Fetch the source articles, check and export the bank, run the evaluation |
| `data/` | The compiled graph and the fetched articles. Not in git |

## What is draft

| Thing | State |
| --- | --- |
| Everything v1 lists as draft | Still draft: modules, the 13 prerequisite edges, the goal profile, the calendar years |
| Quiz bank | Written by Claude subagents and checked for key agreement by another. Whether each quote supports its answer has not been judged, and no person has reviewed it. 10 questions per topic-level where 15 are wanted, on 21 of the goal's 68 topic-levels |
| BKT and quiz numbers | Starting values, not tuned. The evaluation shows two that need it |
| Proposed edges | 2, from lesson order alone. Neither is approved |
| The API and web app | Still use v1. v2 keeps v1's profile, event and roadmap shapes so they can switch |
