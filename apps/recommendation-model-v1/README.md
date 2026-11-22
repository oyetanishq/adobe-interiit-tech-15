# recmodel: the roadmap engine

Builds a per-day study roadmap for one goal plus the semester's courses, and replans it.
The design is in [plan.txt](plan.txt). This file says how to run what is built and what is still draft.

The engine is plain code: no model call, no clock read, no database. The same knowledge base,
profile, event log and date always give the same roadmap, with the same fingerprint.

## Run it

Needs [uv](https://docs.astral.sh/uv/). From this folder:

```
uv sync
uv run recmodel demo            # the scripted walk-through on the seed data
uv run pytest                   # 100 tests, about 5 seconds
uv run recmodel profile --student seed/students/S001.json   # the student's academic record
```

Build, replan and check a roadmap by hand:

```
uv run recmodel plan    --student seed/students/S001.json --today 2025-08-04 --out plan.json
uv run recmodel replan  --student seed/students/S001.json --today 2025-08-17 --plan plan.json --events events.json
uv run recmodel verify  --student seed/students/S001.json --plan plan.json
```

`plan --mode compress` shortens and drops modules until the goal fits the hard date.
`replan --accept shift|compress --out next.json` writes the chosen roadmap as the next version.

From Python:

```python
from datetime import date
from recmodel.kb import load_kb
from recmodel.build import build_plan
from recmodel.replan import replan
from recmodel.verify import verify

kb = load_kb("seed")
plan = build_plan(kb, profile, events, date(2025, 8, 4))
options = replan(kb, profile, events, date(2025, 8, 17), plan)   # options["shift"], options["compress"]
assert verify(kb, profile, events, options["shift"]["plan"]) == []
```

## How it works

Every number in this section comes from running the engine on the seed with the sample student
`S001` on 4 August 2025. `S001` is made up: a third-year chemical engineering student in
semester 5 who wants an entry-level software role by 31 March 2026, with 3 hours of self-study
on a teaching day and 5 on a free day.

### The flow

```mermaid
flowchart TD
    SEED[seed files] --> KB["1: load and validate (kb.py)"]
    PROFILE[student profile] --> STATE
    EVENTS[event log] --> STATE
    KB --> STATE["2: student state (state.py)"]
    KB --> ENROL["3: this term's courses (enrol.py)"]
    PROFILE --> ENROL
    STATE --> NEED["4: goal modules still needed (build.py)"]
    ENROL --> NEED
    NEED --> ORDER["5: weight, class and study order (build.py)"]
    ENROL --> DAYS["6: minutes in each day (daycap.py)"]
    TODAY["today's date"] --> DAYS
    DAYS --> PLACE["7: place semester work, then goal work (build.py)"]
    ORDER --> PLACE
    PLACE --> FIT{"8: fits before the hard date, buffer included?"}
    FIT -- yes --> PLAN[roadmap with a fingerprint]
    FIT -- "no, mode full" --> SHORT[roadmap marked does_not_fit, with the shortfall]
    FIT -- "no, mode compress" --> CUT["choose what to shorten or drop (compress.py)"]
    CUT --> PLACE
    PLAN --> VERIFY["9: independent check (verify.py)"]
    SHORT --> VERIFY
```

One call, `build_plan(kb, profile, events, today)`, runs steps 2 to 8. Nothing is stored between
calls, so a roadmap is always rebuilt from the same four inputs.

### Step by step

**1. Load the knowledge base.** `load_kb("seed")` reads the files and rejects a broken seed with a
named error (an unknown topic, a prerequisite cycle, an elective that names no slot). The seed has
12 skills, 64 topics, 137 modules, 13 prerequisite edges between topics and 94 courses. From the
topic edges it derives which module blocks which: inside a topic each module needs the one before
it, and an edge between topics attaches to the first module of the later topic.

**2. Work out the student's state.** State is recomputed from the profile's grades and the event
log every time. `S001` has no events yet, only grades. The B in Computer Programming supports
level 2 on the four topics that course covers:

```
programming.syntax_control_flow   level 2   (grade: CH2-03 grade B)
programming.functions_recursion   level 2
programming.collections_strings   level 2
programming.io_files_errors       level 2
```

| Evidence | What it does to the state |
| --- | --- |
| Course grade | Supports at most level 2 on the topics the course covers; a C or D supports level 1 |
| Score of 0.8 or more | Sets the topic to the tested level |
| Score under 0.5 | Lowers the topic to one below the tested level and marks it weak. A score outranks a grade |
| Finished module | Exposure only. It never raises the level by itself |
| Claim ("I already know this") | Removes the module, and is kept as a claim |
| Time spent on finished modules | Sets the pace once five modules are done: the median of time spent over planned time for the last ten, kept between 0.7 and 1.5 |

**3. Work out this term's courses.** The profile says semester 5, and 4 August falls in the odd
term, so the odd term is semester 5 and the even term after it is semester 6. The courses come
from the catalogue: the core courses, plus the chosen elective for each slot, or the slot itself
while it is undecided.

```
2025-odd   semester 5   57 credits
  Chemical Technology 9, Essentials of Biochemistry 11, Process Instrumentation 6, two labs 2 + 2,
  Equipment Design 9 (chosen flexi core), New Separation Process 9 (chosen department elective),
  Open elective 1 (not chosen yet) 9
2025-even  semester 6   61 credits
```

**4. Pick the goal modules still needed.** A module is needed when its topic belongs to a skill of
the goal, its level is at or below the level the goal requires for that skill, and nothing already
covers it. Covered means finished, claimed, shown at that level by a grade or a score, or taught
by one of this term's courses. Prerequisites that are not covered are then pulled in, even from
outside the goal.

```
137 modules in the knowledge base
- 53 above the level the goal requires
-  8 already shown by the programming grade
+  1 pulled in as a prerequisite (the HTTP and DNS module from networks, needed before web backend)
= 77 modules to do, 200 hours
```

**5. Weigh and order them.** A module's weight is the necessity of its skill for this goal,
from 0 to 1. A prerequisite is raised to the highest weight among the modules that still need it.
The weight gives the class.

| Class | Weight | `S001` | Hours |
| --- | --- | --- | --- |
| MUST | 0.75 and up | 46 modules | 106.5 |
| SHOULD | 0.50 to 0.74 | 26 modules | 75.5 |
| COULD | below 0.50 | 5 modules | 18 |

The HTTP and DNS module from step 4 belongs to networks, a COULD skill at 0.36. Web backend needs it and
is SHOULD at 0.64, so the module is raised to 0.64 and becomes SHOULD.

Study order: a module already started comes first, then higher weight, then the most necessary
skill, then topic order and level. A module never comes before its prerequisites. For `S001` the
roadmap opens with the two programming topics the grade did not cover, then DSA.

**6. Work out each day's minutes.** The calendar decides what kind of day it is, and the kind
decides how the self-study minutes split.

| Kind of day | Example | Minutes | Semester | Goal |
| --- | --- | --- | --- | --- |
| Teaching day | Tue 5 Aug | 180 | 90 | 90 |
| Weekend or holiday in term | Sat 9 Aug | 300 | 150 | 150 |
| Five days before an exam block | Sat 30 Aug | 300 | 300 | 0 |
| Exam day | Thu 4 Sep | 300 | 300 | 0 |
| Recess | Thu 2 Oct | 300 | 0 | 300 |
| Between terms | Mon 1 Dec | 300 | 0 | 300 |

**7. Place semester work, then goal work.** Semester work goes first, in the semester minutes.

- With a syllabus, each unit is due the day before its exam: the midsem for units before the cut,
  the endsem for the rest. Units are released across the teaching weeks and the earliest due goes
  first, so the courses interleave. Units that cannot fit their share take goal minutes.
- Without a syllabus, which is the seed today, the semester minutes are cut into 60-minute blocks
  and handed to courses in proportion to their credits.

Goal modules then fill the goal minutes in study order. A module that does not fit in the rest of
a day is split into parts of at least 30 minutes.

```
2025-08-04 teaching  semester 1h30, goal 1h30
    sem  1h00  Essentials of Biochemistry: self-study
    sem  0h30  Chemical Technology: self-study
    goal 1h00  Reading errors and debugging
    goal 0h30  Writing tests (part 1/2)
2025-08-05 teaching  semester 1h30, goal 1h30
    sem  1h00  Equipment Design: self-study
    sem  0h30  New Separation Process: self-study
    goal 1h00  Writing tests (part 2/2)
    goal 0h30  Breaking a problem into functions (part 1/2)
```

**8. Check the fit.** Time per module is the module's minutes times the student's pace, which is
1.00 until five modules are finished. The roadmap fits when all goal work is placed and the goal
minutes still free between the finish and the hard date cover the buffer. The buffer is the
larger of 10% of the goal work and 1.28 times the combined spread of the module times, where each
module's spread starts at 30% of its minutes and later follows the student's own timings.

```
goal work          200h00
room for goal work 465h30   (4 Aug 2025 to 31 Mar 2026)
buffer              20h00
finishes           2025-12-03
free after finish  265h30   -> fits
```

When it does not fit, mode `full` returns the roadmap marked `does_not_fit` with the shortfall,
and never places anything past the hard date. Mode `compress` cuts until it fits (see below).

**9. Check the roadmap.** `verify` reads a roadmap and re-derives the rules from the knowledge
base without calling the planner. It returns the list of broken rules; empty means it passes.
It checks that no day is over its minutes, every module has all its minutes placed, prerequisites
come first, nothing already shown is placed again, every needed MUST module is there in full,
one-shots follow the length rule, the buffer is still free, semester units end before their exam,
and the registration is inside the credit limit.

### Replanning

```mermaid
flowchart TD
    PREV[current roadmap] --> R["replan on a later day (replan.py)"]
    LOG[event log so far] --> R
    R --> MISSED[missed: placed before today and not finished]
    R --> S[shift: rebuild from today and keep every module]
    R --> C[compress: keep the old finish date and cut hours]
    S --> SQ{ends by the hard date?}
    SQ -- yes --> SO[offered, with the new finish date]
    SQ -- no --> SN[not offered, with the minutes it is short]
    C --> CQ{do the MUST modules still fit?}
    CQ -- yes --> CO[offered, with what is shortened and dropped]
    CQ -- no --> CN[not offered]
    SN --> O[other options: more minutes a day, or a later date]
    CN --> O
    SO --> PICK[the student picks one, and it becomes the next version]
    CO --> PICK
```

`replan` never replaces the roadmap itself. It returns both choices as complete roadmaps, each
with a list of what changed and why, and the caller stores the one the student picks.

**Missed work.** `S001` follows the roadmap for ten days, then does nothing for three. Three
modules are missed.

| Choice | Result |
| --- | --- |
| Shift | Offered. Every module stays; the finish moves from 3 to 4 December |
| Compress | Offered. The finish stays on 3 December; one COULD module is shortened from 240 to 100 minutes |

Compress first tries to keep the previous finish date. If even the MUST modules cannot finish by
then, it cuts against the hard date instead and says so.

**Scores.** A score from outside the engine changes the roadmap at the next replan.

| Event | What changes |
| --- | --- |
| Strong score (0.9) on graphs at level 3 | The four graph modules are skipped: 9 hours less, and the finish moves two days earlier |
| Weak score (0.3) on graphs at level 2 | "Recursion and the call stack", the prerequisite of graphs, is put back in front as a 2-hour review, although the grade had covered it |

A weak score on a topic with no prerequisite repeats the topic's own module at that level instead.

**A hard date that is too close.** With the hard date moved to 20 October 2025:

```
full roadmap      does_not_fit, short by 83 hours
would fit with    150 more minutes a day, or a hard date of 2025-12-07
compress          fits: 117 hours in 54 modules, finishes 2025-10-11
                  8 modules shortened, 23 dropped, all 46 MUST modules untouched
```

Three weeks into that roadmap with nothing done, neither choice is offered: the MUST modules
alone no longer fit. The engine says so and reports what would work (300 more minutes a day, or
14 December).

### How compress chooses

Each SHOULD or COULD module can be kept in full, kept as a one-shot, or dropped. The choice is
solved exactly with OR-Tools CP-SAT, one objective after another, each fixed at its best value
before the next:

1. Drop as little SHOULD work as possible. This is why COULD is cut first.
2. Keep as many weighted SHOULD minutes as possible.
3. Drop as little COULD work as possible. This is why a module is shortened before it is dropped.
4. Keep as many weighted COULD minutes as possible.
5. Among equal answers, cut the modules that come latest in the roadmap.

Two rules hold throughout. MUST modules are never shortened or dropped. A module is never kept
when its prerequisite is dropped, and a module that is only in the roadmap as a prerequisite goes
when nothing left needs it.

**One-shot length.** A one-shot lasts the module's minutes times its weight, and never less than
40% of the module. Both are rounded to 5 minutes. So the less a module matters to the goal, the
more it is cut.

| Module | Minutes | Weight | Times weight | 40% of it | One-shot |
| --- | --- | --- | --- | --- | --- |
| Sets relations and functions | 240 | 0.64 | 154 | 96 | 155 |
| Sets relations and functions: practice on unseen problems | 90 | 0.64 | 58 | 36 | 60 |
| Layered model and encapsulation | 240 | 0.36 | 86 | 96 | 100 |

**Merging.** Shortened modules that sit next to each other in the same topic become one entry.
The first two rows are neighbours. With the hard date on 1 November 2025 both are shortened, and
they appear as one one-shot of 215 minutes in place of two modules of 330. Each member is still tracked on its own, and finishing a one-shot counts as
exposure one level below the module's level.

### What a roadmap looks like

`build_plan` returns a plain dictionary, trimmed here:

```json
{
  "version": 1,
  "mode": "full",
  "student_id": "S001",
  "variant_id": "sde_entry_level",
  "today": "2025-08-04",
  "hard_date": "2026-03-31",
  "status": "fits",
  "summary": {
    "goal_minutes": 12000,
    "goal_capacity_minutes": 27930,
    "buffer_minutes": 1200,
    "slack_minutes": 15930,
    "shortfall_minutes": 0,
    "finish_date": "2025-12-03",
    "pace": 1.0
  },
  "days": [
    {
      "date": "2025-08-04",
      "kind": "teaching",
      "minutes": {"available": 180, "semester": 90, "goal": 90},
      "entries": [
        {"kind": "semester", "course_id": "CH5-02", "title": "Essentials of Biochemistry: self-study", "minutes": 60},
        {"kind": "goal", "module_id": "programming.testing_debugging.reading_errors_debugging",
         "title": "Reading errors and debugging", "minutes": 60, "class": "MUST"}
      ]
    }
  ],
  "modules": {
    "dsa.graphs.shortest_paths": {"form": "full", "minutes": 150, "class": "MUST", "weight": 1.0,
                                  "kind": "goal", "first_day": "2025-08-26", "last_day": "2025-08-27"}
  },
  "cuts": [],
  "rule_checks": [{"term_id": "2025-odd", "credits": 57, "status": "no limit recorded"}],
  "fingerprint": "..."
}
```

| Field | Meaning |
| --- | --- |
| `status` | `fits` or `does_not_fit`. `summary.shortfall_minutes` says by how much |
| `days` | One entry per day that has work. An entry is `semester`, `goal` or `one_shot`; a split module carries `part` |
| `modules` | Every goal module in the roadmap: its form (`full` or `one_shot`), class, weight and first and last day |
| `cuts` | What compress shortened or dropped, with minutes before and after |
| `unplaced` | Goal entries that did not fit before the hard date |
| `semester_shortfall` | Syllabus units that cannot be done before their exam |
| `rule_checks` | Credits registered per term against the institute's limit |
| `fingerprint` | Hash of the roadmap's content. The same inputs always give the same value |

A replan option adds `changes`: one line per module that was moved, retimed, added, skipped,
shortened, dropped or restored, each with its reason.

## Inputs

**Profile** (see `seed/students/S001.json`): programme, current semester, the electives chosen, a
grade for every course of the earlier semesters, self-study minutes for a teaching day and for a
free day, the goal variant and its hard date.

The profile stores nothing that can be worked out. `recmodel profile` derives the academic record
from the catalogue and the grades: the courses and credits of each semester, SPI, CPI, credits
earned and backlogs. It also lists earlier courses with no grade and anything that does not add
up, such as a grade for a course the student never took or one course filling two elective slots.

`interests` and `preferences` are carried for the app. The roadmap engine does not read them yet.

The profile does not list courses. Each term's courses are derived from `seed/courses.csv`:
the core courses of that semester, plus for each elective slot the course chosen in
`electives` (`{"CH5-DE1": "CH5-DE1-C"}`), or the slot itself while it is undecided. The next
term is the next semester. Optional fields: `honours: true` adds the honours projects, and
`extra_courses` adds a conditional course such as Basic English.

**Events**, an append-only list. State is recomputed from it on every call.

| Event | Fields | Effect |
| --- | --- | --- |
| `started` | `module_id`, `at` | Marks the module in progress |
| `finished` | `module_id` or `unit_id`, `at`, optional `spent_minutes`, optional `form: "one_shot"` | Exposure only, never mastery. Time spent feeds the pace |
| `score` | `topic_id`, `level`, `score` (0 to 1), `source`, `at` | 0.8 or more sets the level shown. Under 0.5 lowers it and marks the topic weak |
| `claim` | `module_id`, `at` | Removes the module, recorded as a claim |
| `grade` | `course_id`, `grade`, `at` | Supports at most level 2 on the topics the course covers |

## Where things live

| Path | What |
| --- | --- |
| `src/recmodel/kb.py` | Loads and validates the seed; derives the module prerequisite graph |
| `src/recmodel/daycap.py` | Minutes in a day and the split between semester and goal work |
| `src/recmodel/enrol.py` | Which courses a student takes in each term, from the catalogue, and the credit-limit check |
| `src/recmodel/record.py` | The academic record: credits, SPI, CPI and backlogs, from the catalogue and the grades |
| `src/recmodel/state.py` | Event log to state: level shown per topic, pace, claims, weak topics |
| `src/recmodel/build.py` | Needed modules, weights, study order, placement on days, the fit check |
| `src/recmodel/compress.py` | Exact choice of what to shorten or drop (OR-Tools CP-SAT, one worker) |
| `src/recmodel/replan.py` | Missed work, the shift and compress choices, the change list, "what would make it fit" |
| `src/recmodel/verify.py` | Independent rule check of any roadmap |
| `src/recmodel/sim.py`, `demo.py` | A simulated student and the demo |
| `seed/` | The seed data, and the only copy of it. Edit the files here |
| `tools/build_seed.py` | Refreshes the generated files in `seed/`: `skills.csv`, `topics.csv`, `goals.json` and the placeholder rows of `modules.csv`. It leaves every hand-written file and row alone |
| `seed/policy.json` | The engine's own tunable numbers (the ones marked `*` in plan.txt) |
| `seed/rules.json` | Institute rules: the grade scale and the credit limit per semester |

## What is draft in the seed

The engine is tested; the data it runs on is not reviewed. Nothing here should be shown to a
student as fact yet.

| Data | State |
| --- | --- |
| Skills, topics | 12 skills and 64 topics, copied from `apps/data-crawl/taxonomy` |
| Goal profile | `sde_entry_level` only. Necessity scores are derived from the data-crawl priority and weight until `apps/kb` publishes them |
| Modules | 37 hand-written drafts for DSA and programming. 100 generated placeholders for the other 50 topics |
| Prerequisite edges | 13 edges across skills, hand-written, none reviewed |
| Calendar | The 2025-26 calendars, with the institute's name and fest names removed. The 2026-27 calendars are not collected |
| Courses | B.Tech Chemical, semesters 1 to 8, with anonymised codes: 42 core courses, 16 elective slots with their 30 listed options, honours projects and the summer term. Credits match the published totals (460, or 480 with honours). Open electives and language and management courses have no option list in the source |
| Syllabus | None collected, so semester work appears as per-course blocks split by credits |
| Course coverage | Only the first programming course is mapped to topics, and that mapping is assumed |
| Grade scale | Assumed: a 10-point scale, with S and X for pass or fail. Not checked against the institute's rules |
| Credit limit | Empty. It is not in the documents collected, so each roadmap reports the credits registered and says they are not checked |
| Sample student | `S001` is made up: semester 5, 31 graded courses over four semesters, CPI 7.37, no backlog |

## Not built

- The API and database around the engine (storing events and roadmap versions, the admin edit that triggers a recompute).
- Quizzes, resources, elective choice, and goals other than SDE. These are future work in plan.txt.
