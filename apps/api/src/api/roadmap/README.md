# api.roadmap: the roadmap engine

Builds a per-day study roadmap for one goal plus the semester's courses, and replans it.
The api calls it through `api/engine.py`. This file says how it works and what is still draft.

The engine is plain code: no model call, no clock read, no database. The same knowledge base,
profile, event log and date always give the same roadmap, with the same fingerprint.

## How it works

Every number in this section comes from running the engine on the test catalogue
(`apps/api/tests/fixtures/old-catalogue`: the original SDE catalogue, kept for the engine tests) with the
sample student `S001` on 4 August 2025, and `tests/test_roadmap_readme.py` checks them, so an engine change
that moves one fails a test. The shipped seed now holds the four domains instead, with their career
goals and tracks (`docs/roadmap/career-goals.md`, `docs/roadmap/domain-roadmaps.md`); the engine runs them the same way. `S001` (seeded in the app as `S1001`) is made up: a third-year chemical engineering student in
semester 5 who wants an entry-level software role by 31 March 2026, with 3 hours of self-study
on a teaching day and 5 on a free day.

### The flow

```mermaid
flowchart TD
    SEED[seed files] --> KB["1: load and validate (kb.py)"]
    PROFILE[student profile] --> STATE
    EVENTS[event log] --> STATE
    KB --> STATE["2: student state (state.py)"]
    KB --> ENROL["3: this term's and later courses, and what each teaches (enrol.py, coverage.py)"]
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
named error (an unknown topic, a prerequisite cycle, an elective that names no slot). The test
catalogue, the original SDE catalogue plus the four domains, has 102 skills, 482 topics, 1,771 modules,
326 prerequisite edges between topics and 101 courses. From the
topic edges it derives which module blocks which: inside a topic each module needs the one before
it, and an edge between topics attaches to the first module of the later topic.

**2. Work out the student's state.** State is recomputed from the profile's grades and the event
log every time. `S001` has no events yet, only grades. The B in Computer Programming makes the four
topics that course covers provisional: a grade is a starting point, not mastery. The bank has questions on all
four, so each is booked for a short test-out check instead of being studied again (`testing`,
docs/roadmap/semester-and-roadmap.md). (The other strong grades do the same for the chemical engineering topics their
courses cover, which this goal does not need.)

```
programming.syntax_control_flow   provisional, test-out booked   (CH2-03 grade B: a strong pass)
programming.functions_recursion   provisional, test-out booked
programming.collections_strings   provisional, test-out booked
programming.io_files_errors       provisional, test-out booked
```

Each topic has one estimate, the probability that the student knows it, moved by every counted
answer (`evidence.py`), and one of five states. The api decides which answers count: a first
attempt at a question, not rushed, not seen as a worked example. The rules and the reason for each
number are in `docs/personalisation/README.md`.

| Evidence | What it does to the state |
| --- | --- |
| A passed course grade | It vouches for each of the course's topics up to a level: the course's own level, at most 2 for B or better and 1 for B- to D (`grade_levels`; F vouches for nothing). A topic with 3 or more multiple-choice questions in the bank (`kb.checkable`) is tested out at that level: a 15-minute check goes first in the roadmap, and while it is booked the topic's modules up to that level are left out. Any other topic is trusted at that level: its modules up to it are left out without a check (`trusted`; on My Journey they are known stops "From your grade"). Neither is a level shown, and the first wrong answer on the topic ends it. B or better also makes the topics provisional, with an estimate starting at 0.45, not 0.20, which covers their first module too |
| Test-out check (`test_out` event) | Passed (70% right of 3 to 6 questions): the topic counts as shown up to the grade's level, and its modules stay out. Not passed: they come back |
| Three correct of three in the skill check | The topic is provisional, and so are the topics it builds on. One wrong counted answer later ends that |
| Counted answers | Mastered when the estimate reaches 0.95 (0.98 for a gateway topic, one that three or more topics depend on), the last three counted answers are correct and there are three or more. A topic the bank has written or hands-on items for also needs one of them passed (a written answer at half its marks, a hands-on task at 70%): multiple choice alone never masters it. The level shown is then 2 |
| A hands-on task passed at its first full submit, on a mastered topic | The level shown is 3. Where the bank has no hands-on task for the topic, an estimate of 0.98 does the same |
| Estimate under 0.40 after three or more answers | The topic is weak: its prerequisite is reviewed first |
| Ten counted answers without mastery | The topic is stuck, until the student tries another way in (a `method` event) |
| A mastered topic answered wrong when its re-check is due (7, 14, then 28 days) | Back to learning, with one review of the topic's last finished module |
| Finished module | Exposure only. It never raises the level by itself |
| "I already know this" | Nothing is skipped on the student's word: the app books a short check before the topic's modules (`claim_known`), and its counted answers decide |
| Time spent on finished modules | Sets the pace once five modules are done: the median of time spent over planned time for the last ten, kept between 0.7 and 1.5 |

**3. Work out the courses, and what they teach.** The profile says semester 5, and 4 August falls in the odd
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

A module a course teaches belongs to that course (`coverage.py`, docs/roadmap/semester-and-roadmap.md). A course teaches
the modules of its topics (`course_topics.csv`) up to the level listed there, in study order, split at the
mid-sem: the first part before it, in proportion to the teaching days before it (47% in 2025-odd), the rest after.
Each module is due the day before its half's exams. The courses looked at are this term's and every later one;
the semesters past the calendar take the dates of the last calendar term of the same season, a year on for every
two semesters. An elective slot not chosen yet teaches nothing. For a goal, a module is booked to the earliest
course that has it due on or before the goal's date. A goal due earlier keeps the module, and the course revises it.

**4. Pick the goal modules still needed.** A module is needed when its topic belongs to a skill of
the goal, its level is at or below the level the goal requires for that skill, and nothing already
covers it. Covered means finished, shown at that level by the answers, booked to a course (step 3; the
roadmap lists these in `booked`), or up to a passed grade's level (while its test-out check is booked, or trusted when the bank can't check the topic). The first
module of a provisional or mastered topic is covered too, but
only while a later module of the same topic stays in the roadmap to confirm it: a pass never
removes a whole topic. Prerequisites that are not covered are then pulled in, even from outside
the goal.

```
137 modules in the goal's skills
- 53 above the level the goal requires
-  8 modules of the four programming topics, left to their test-out checks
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
skill, then topic order and level (a domain goal puts its stage, the career goal or the basics and then
each track added on top, before weight). A module never comes before its prerequisites. Among modules of equal standing the
order stays on the topic, then the skill, it is on while one of them is ready: without that, skills
of equal weight would take turns, the first topic of each, then the second of each, and a skill's
topics would be scattered over the roadmap (and its island on My Journey). For `S001` the
roadmap opens with the four test-out checks, then the programming topic no course covers (testing and
debugging), then DSA.

**Focus.** When the profile names a `focus` topic (the student chose to study it now), its modules still to do, and
every module they need first all the way down, come right after a module already started, before everything else.
The rest keeps its usual order behind them. With several goals the focus comes before the goals' lanes too. Each
such module carries `"focus": true` in `modules`, and the roadmap carries `focus` with how many of the topic's own
modules are left; once none is (`done`), the api clears the setting and the usual order comes back.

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

- Each course's modules (step 3) first, and its syllabus units when the catalogue has them (none today). A
  course's modules are released evenly over their half of the term, and every day's semester minutes go to
  released work, earliest due first: the term's courses move together, about half of each done by the mid-sem.
  Work that cannot be finished in the semester minutes left before its exam takes goal minutes now. A module not
  done by the mid-sem is reported (`does not fit before the mid-sem`) and goes on after it, due before the
  end-sems; what does not fit before the end-sems is reported too (`semester_shortfall`).
- The rest of the semester minutes are cut into 60-minute blocks, "revision" for a course with modules and
  "self-study" for one without, handed to courses in proportion to their credits, counting the minutes each
  course's modules already took.

Goal modules then fill the goal minutes in study order. One that builds on a module a course teaches waits for
the course: from the day its last piece is placed, or, when the course doesn't place it in this roadmap (a later
term, college courses off), the day after it is due. The entries after it don't wait with it unless they need it
too. A module that does not fit in the rest of
a day is split into parts of at least 30 minutes, or of the student's longest goal day when that is shorter.
When the rest of a module can't be cut into parts that long and no later day takes it whole, the day takes
what fits and the last part is short. Minutes on a day too short for a part are not counted as room for goal work.

```
2025-08-04 teaching  semester 1h30, goal 1h30
    sem  1h00  Chemical Technology · Trace feed preparation, conversion, recovery and recycle on a block diagram
    sem  0h30  Heat Transfer Operations Laboratory · Choose between LMTD and effectiveness-NTU calculations (part 1/2)
    test 0h15  Test out: Lists dictionaries and strings
    test 0h15  Test out: Functions and recursion
    test 0h15  Test out: Input output files and error handling
    test 0h15  Test out: Syntax and control flow
    goal 0h30  Reading errors and debugging (part 1/2)
2025-08-05 teaching  semester 1h30, goal 1h30
    sem  0h30  Heat Transfer Operations Laboratory · Choose between LMTD and effectiveness-NTU calculations (part 2/2)
    sem  1h00  Process Instrumentation · Read equipment tags, instrument symbols and signal lines
    goal 0h30  Reading errors and debugging (part 2/2)
    goal 1h00  Writing tests (part 1/2)
```

**8. Check the fit.** Time per module is the module's minutes times the student's pace, which is
1.00 until five modules are finished. The roadmap fits when all goal work is placed and the goal
minutes still free between the finish and the hard date cover the buffer. The buffer is the
larger of 10% of the goal work and 1.28 times the combined spread of the module times, where each
module's spread starts at 30% of its minutes and later follows the student's own timings.

```
goal work          201h00   (200 hours of modules and the four 15-minute test-outs)
room for goal work 465h30   (4 Aug 2025 to 31 Mar 2026)
buffer              20h10
finishes           2025-12-03
free after finish  264h30   -> fits
```

When it does not fit, mode `full` returns the roadmap marked `does_not_fit` with the shortfall,
and never places anything past the hard date. Mode `compress` cuts until it fits (see below).

**9. Check the roadmap.** `verify` reads a roadmap and re-derives the rules from the knowledge
base without calling the planner. It returns the list of broken rules; empty means it passes.
It checks that no day is over its minutes, every module has all its minutes placed, prerequisites
come first, nothing already shown is placed again, every needed MUST module is there in full,
one-shots follow the length rule, the buffer is still free, semester units end before their exam,
and the registration is inside the credit limit. It re-derives what the courses teach (`coverage.py`) and checks
that no module is studied twice (on the goal side and in a course), a course's module is placed in the first
course that teaches it, inside its term and by its due date (or reported short), nothing a course teaches before
the goal's date is on the goal side, and nothing that builds on a course's module comes before it.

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

**Missed work.** `S001` follows the roadmap for ten days, passing the four test-outs, then does nothing for
three. Four modules are missed.

| Choice | Result |
| --- | --- |
| Shift | Offered. Every module stays; the finish moves from 3 to 4 December |
| Compress | Offered. The finish stays on 3 December; two COULD modules are shortened, from 120 to 50 minutes and from 240 to 100 |

Compress first tries to keep the previous finish date. If even the MUST modules cannot finish by
then, it cuts against the hard date instead and says so.

**Answers.** Counted answers change the roadmap at the next replan. Graphs has four modules: one
at level 2 (2.5 hours) and three at level 3 (6.5 hours).

| Answers on graphs | What changes |
| --- | --- |
| Three correct of three in the skill check | Provisional. The first graph module is skipped (2.5 hours less); the three others stay to confirm it |
| Four correct in a row | Still learning: graphs has hands-on tasks, so multiple choice alone does not master it. Nothing is skipped |
| The same, then a hands-on graph task passed at the first full submit | Mastered, level 3. All four graph modules are skipped: 9 hours less |
| Three wrong | Weak. "Recursion and the call stack", the last module of the topic graphs builds on, is placed in front of graphs. Once finished, it comes back as a review |

A weak topic with no prerequisite repeats its own finished module instead.

**A hard date that is too close.** With the hard date moved to 20 October 2025:

```
full roadmap      does_not_fit, short by 84 hours
would fit with    150 more minutes a day, or a hard date of 2025-12-07
compress          fits: 116h50 of goal work in 53 modules and the test-outs, finishes 2025-10-10
                  24 modules dropped and 7 shortened, all 46 MUST modules untouched
```

Three weeks into that roadmap with nothing done, neither choice is offered: the MUST modules
alone no longer fit. The engine says so and reports what would work (300 more minutes a day, or
15 December).

### How compress chooses

Each SHOULD or COULD module can be kept in full, kept as a one-shot, or dropped. The choice is
solved exactly with OR-Tools CP-SAT, one objective after another, each fixed at its best value
before the next:

1. Drop as little SHOULD work as possible. This is why COULD is cut first.
2. Keep as many weighted SHOULD minutes as possible.
3. Drop as little COULD work as possible. This is why a module is shortened before it is dropped.
4. Keep as many weighted COULD minutes as possible.
5. Among equal answers, cut the modules that come latest in the roadmap.

Two rules hold throughout. MUST modules, and the student's focus with what it needs first, are never shortened or dropped. A module is never kept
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
The first two rows are neighbours. With the hard date on 27 November 2025 both are shortened, and
they appear as one one-shot of 215 minutes (placed over three days) in place of two modules of 330. Each member is still tracked on its own, and finishing a one-shot counts as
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
    "goal_minutes": 12060,
    "goal_capacity_minutes": 27930,
    "buffer_minutes": 1210,
    "slack_minutes": 15870,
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
        {"kind": "semester", "course_id": "CH5-01", "module_id": "chemical_technology.flows.analysis",
         "topic_id": "chemical_technology.flows", "course": "Chemical Technology",
         "title": "Chemical Technology · Trace feed preparation, conversion, recovery and recycle on a block diagram", "minutes": 60},
        {"kind": "extra", "task_id": "testout:programming.collections_strings", "topic_id": "programming.collections_strings",
         "title": "Test out: Lists dictionaries and strings", "minutes": 15},
        {"kind": "goal", "module_id": "programming.testing_debugging.reading_errors_debugging",
         "title": "Reading errors and debugging", "minutes": 60, "class": "MUST"}
      ]
    }
  ],
  "modules": {
    "dsa.graphs.shortest_paths": {"form": "full", "minutes": 150, "class": "MUST", "weight": 1.0,
                                  "kind": "goal", "first_day": "2025-08-26", "last_day": "2025-08-28"}
  },
  "cuts": [],
  "rule_checks": [{"term_id": "2025-odd", "credits": 57, "min": null, "max": 75, "status": "ok", "source": "..."}],
  "fingerprint": "..."
}
```

| Field | Meaning |
| --- | --- |
| `status` | `fits` or `does_not_fit`. `summary.shortfall_minutes` says by how much |
| `days` | One entry per day that has work. An entry is `semester`, `goal`, `one_shot` or `extra`; a split module carries `part`. A `semester` entry with a `module_id` is a course's module (`course`: its name), done by finishing the module; one without is a revision or self-study block |
| `modules` | Every goal module in the roadmap: its form (`full` or `one_shot`), class, weight and first and last day |
| `cuts` | What compress shortened or dropped, with minutes before and after |
| `focus` | Only with a focus topic: `{"topic_id", "modules", "done"}`, `modules` being how many of the topic's own modules are left |
| `unplaced` | Goal entries that did not fit before the hard date |
| `booked` | Only when there are some: the modules a goal needs that a course teaches before its date, each with its course, term, semester, half, due date, minutes and whether this roadmap places it (`placed`) |
| `semester_shortfall` | A course's modules (or syllabus units) that cannot be done before their exam: `does not fit before the mid-sem` (then placed after it), `does not fit before its exam`, `its exam has passed` |
| `rule_checks` | Credits registered per term against the institute's limit |
| `fingerprint` | Hash of the roadmap's content. The same inputs always give the same value |

A replan option adds `changes`: one line per module that was moved, retimed, added, skipped,
shortened, dropped or restored, each with its reason.

## Inputs

**Profile** (built by `api/engine.py` from the student's record and settings): programme, current semester, the electives chosen, a
grade for every course of the earlier semesters, self-study minutes for a teaching day and for a
free day, the goal variant and its hard date.

The profile stores nothing that can be worked out. `api/record.py` derives the academic record
from the catalogue and the grades: the courses and credits of each semester, SGPA, CGPA, credits
earned and backlogs. It also lists earlier courses with no grade and anything that does not add
up, such as a grade for a course the student never took or one course filling two elective slots.

`interests` and `preferences` are carried for the app. The roadmap engine does not read them yet.

The profile does not list courses. Each term's courses are derived from `knowledge_base/courses.csv`:
the core courses of that semester, plus for each elective slot the course chosen in
`electives` (`{"CH5-DE1": "CH5-DE1-C"}`), or the slot itself while it is undecided. The next
term is the next semester. Optional fields: `honours: true` adds the honours projects, and
`extra_courses` adds a conditional course such as Basic English.

**Optional planning fields.** A profile without them behaves exactly as before.

| Field | Shape | Effect |
| --- | --- | --- |
| `hours.weekday_minutes` | 7 ints, Monday first | The day's minutes, in place of `teaching_day_minutes`/`free_day_minutes`. The kind of day still decides the semester/goal split. `extra_minutes` (fit options) adds to every weekday |
| `breaks` | `[{"from": "YYYY-MM-DD", "to": "YYYY-MM-DD", "reason"?}]` | Those days have 0 minutes (day kind `off`); nothing is placed on them |
| `focus` | a topic id, optional | Study this topic, and what it needs first, before the rest (step 5). Never cut by compress |
| `course_halves` | `{course_id: {module_id: "before" \| "after"}}` | The student's own split of a course's modules at the mid-sem (`coverage.split`), in place of the split by teaching days: the module is due before that half's exams. Written by an accepted `move_course_module` card (`api/tools.py`) |
| `include_semester` | bool, default `true` | `false`: no semester work at all, every minute goes to the goal. The roadmap carries `"include_semester": false` |
| `extra_tasks` | `[{"id", "topic_id", "title", "minutes", "after_module"?}]` | Placed as goal work, never cut by compress: after `after_module` if it is in the roadmap, else after the last entry of its topic, else after the last entry of an earlier topic of the same skill, else first. Entry: `{"kind": "extra", "task_id", "topic_id", "title", "minutes"}`. The roadmap lists them in `extra_tasks` with first and last day. A `finished` event with `task_id` removes one. The planner adds its own "prove it" tasks (`prove:<topic>:<n>`, `build.prove_tasks`, docs/assessment/mastery-checks.md 9.2) and test-out checks (`testout:<topic>`, `build.testout_tasks`, marked `first`: they go at the start) to these before placing them, and `verify` adds the same ones |

Bad values raise `KBError` with code `BAD_HOURS`, `BAD_BREAK`, `BAD_TASK`, `BAD_MINUTES`, `UNKNOWN_TOPIC` or
`UNKNOWN_MODULE`. `verify` also checks that break days are empty, no semester work is placed when courses are off,
and every unfinished extra task is placed in full.

**Events**, an append-only list. State is recomputed from it on every call.

| Event | Fields | Effect |
| --- | --- | --- |
| `started` | `module_id`, `at` | Marks the module in progress |
| `finished` | `module_id`, `unit_id` or `task_id`, `at`, optional `spent_minutes`, optional `form: "one_shot"` | Exposure only, never mastery. Time spent feeds the pace. The app sends the active minutes it measured on the activity (`web/src/lib/active-time.ts`), capped to 1-180 by `routes/plan.py`; the pace stays 1.00 until five modules have a time |
| `answer` | `topic_id`, `question_id`, `kind` (`mcq`, `practical`, `written`), `correct`, `source`, `at`, `seq` | One counted answer: one update of the topic's estimate. `source: "diagnostic"` marks the skill check. `seq` keeps answers saved in the same second in order |
| `method` | `topic_id`, `method`, `at` | The student tried another way in (a worked example). A stuck topic goes back to learning |
| `score` | `topic_id`, `score`, `source`, `at` | Ignored. The app keeps one per sitting for its history pages |
| `grade` | `course_id`, `grade`, `at` | As a grade in the profile: it vouches for the course's topics up to level 2 (B or better) or 1 (B- to D) |
| `test_out` | `topic_id`, `task_id`, `level`, `passed`, `at` | A test-out check's result: passed, the topic counts as shown up to `level`; not passed, its modules come back. The last one stands |

## Where things live

| Path | What |
| --- | --- |
| `kb.py` | Loads and validates the seed (each domain's `tracks.json` and `goals.json` too); derives the module prerequisite graph |
| `tracks.py` | Domain goal ids (`aiml:@data_scientist+nlp@1`): a career goal and the tracks on top of it, at a depth, compiled into one goal |
| `daycap.py` | Minutes in a day and the split between semester and goal work |
| `enrol.py` | Which courses a student takes in each term, from the catalogue, and the credit-limit check |
| `coverage.py` | What each course of this term and later ones teaches, split at the mid-sem with due dates, and which course owns a module for a goal |
| `evidence.py` | The mastery model: one estimate per topic from counted answers, the states, the re-check intervals |
| `state.py` | Event log to state: each topic's state and level shown, which first modules are covered, the test-outs booked and their results, pace, claims, weak topics |
| `build.py` | Needed modules, weights, study order, placement on days, the fit check |
| `compress.py` | Exact choice of what to shorten or drop (OR-Tools CP-SAT, one worker) |
| `replan.py` | Missed work, the shift and compress choices, the change list, "what would make it fit" |
| `verify.py` | Independent rule check of any roadmap |
| `data/knowledge_base/` | The knowledge base (also the course catalogue), and the only copy of it. Edit the files here |
| `knowledge_base/policy.json` | The engine's own tunable numbers |
| `knowledge_base/rules.json` | Institute rules: the grade scale and the credit limit per semester |

## What is draft in the seed

The engine is tested; the data it runs on is not reviewed. Nothing here should be shown to a
student as fact yet. This is the shipped seed (`data/knowledge_base/`), not the test catalogue above.

| Data | State |
| --- | --- |
| Domains, skills, topics | 4 domains (aiml, cbf, chemical, sde) with 67 skills and 341 topics, generated from the skill graphs (`scripts/skill_graph_to_seed.py`; chemical's FreeCAD topic from `scripts/domain_extras/`) |
| Goals | Per domain its career goals (18 in all, `goals.json`, from goals-to-modules by `scripts/goals_to_seed.py`) and "Just the basics", its always-on Foundations track; the student adds tracks on top (10 or 11 per domain), at Basics, Working or Full (`docs/roadmap/career-goals.md`). Goals and tracks are drafts for review; a goal's topic takes the importance its source gave it, and an add-on is at most SHOULD |
| Modules | 1,480, from the sources each domain's graph lists |
| Prerequisite edges | 228 between topics, generated with the graphs, not reviewed |
| Calendar | The 2025-26 calendars, with the institute's name and fest names removed. 2026-27 to 2028-29 are assumed: drafted from 2025-26, each later year's recess moved around Dussehra or Holi. Holidays: 2027's are the government's official list (DoPT, 16 July 2026), 2028's and early 2029's are projected from public holiday calendars, with moon-sighting dates marked tentative |
| Courses | B.Tech Chemical, semesters 1 to 8, with anonymised codes: 42 core courses, 16 elective slots with their 30 listed options, honours projects and the summer term. Credits match the published totals (460, or 480 with honours). The 7 open electives are placeholders; language and management courses have no option list in the source |
| Syllabus | None collected, so a course's study is its linked modules (`course_topics.csv`), split at the mid-sem by teaching days, and per-course blocks split by credits for the rest |
| Course coverage | 44 courses mapped to 95 topics (`course_topics.csv`), every row assumed from the course name until a syllabus is checked |
| Grade scale | Assumed: a 10-point scale, with S and X for pass or fail. Not checked against the institute's rules |
| Credit limit | At most 75 credits a semester, no minimum, as the project team gave it. The clause it comes from is not recorded yet |
| Timetable, minors | Placeholders, so the Calendar and Acads pages have something to show |
| Sample students | 11 made up, `S1001` to `S1011` (`S1001` is the engine's original `S001`: semester 5, 31 graded courses over four semesters, CGPA 7.37, no backlog) |

## Not built

- Editing the knowledge base from the app. The seed is edited as files in `data/knowledge_base/` and committed
  with the code. An admin edit to a student's record does exist (`routes/admin.py`): it proposes a
  rebuild for the student to accept rather than replacing their roadmap.
