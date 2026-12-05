# Semester courses and the roadmap: study each thing once, and in parallel before mid-sems

Status: **built** (5 Dec 2026), all five phases, with the recommended decisions. Section 7 says what was built,
where it differs from this plan, and what it measures now. Sections 1 to 6 are the plan as it was written: section 1
says what happened before, measured on the real catalogue; section 2 the idea; sections 3 and 4 the two fixes;
section 5 the decisions; section 6 the order of work.

## In short

A student's college courses and their career roadmap often teach the same topics. A chemical engineering student
who picks the "Chemical engineering core" goal is the extreme case: **28 of its 29 topics (275 of 278 hours) are
taught by core courses of their own degree.** For an SDE or AI-ML goal the overlap comes from electives (6 and 7
topics). Today the roadmap handles only this term's courses, and even then it replaces the topics with blank
"self-study" blocks, so:

1. **A topic is studied twice** when a course teaches it next term (the roadmap schedules it now) or taught it
   last term (the roadmap brings it back).
2. **Course topics can't run in parallel.** The roadmap studies one topic at a time, on purpose. Courses don't:
   four courses each need about half their syllabus done by mid-sems.

The fix, in one line: **a module a course teaches belongs to that course.** It is studied once, as the course's own
study blocks, scheduled in parallel with the term's other courses and paced to the mid-sem and end-sem exams. The
roadmap's goal side neither schedules it before the course nor brings it back after.

---

## 1. What happens today

### How it works

- **Courses and topics.** `data/knowledge_base/course_topics.csv` links 53 of the 101 B.Tech Chemical courses to roadmap topics,
  each at a level (for example, Heat Transfer Operations → `chemical_heat.heat_exchanger_design`, level 3). Of its
  106 rows, 95 were made from collected syllabi and 11 from course names. All are still marked `assumed`: none has
  been checked.
- **This term only** (`roadmap/build.py: covered_now`). Goal modules of a topic that one of *this term's* courses
  covers, at or below the course's level, are left out of the goal side. Next term's and last term's courses are
  not looked at.
- **Semester study is blank** (`build.py: _semester`). Each course gets "<course>: self-study" blocks, shared out by
  credits. There is code for real syllabus units, each due before the mid-sem or the end-sem and spread evenly
  across its half of the term (`syllabus.csv`, `Unit.before_midsem`). But `syllabus.csv` has **no rows**, so it
  never runs.
- **Marking a semester block done** stores a `course_block` event (`semester.py`). It counts nothing towards
  mastery: the modules behind the course's topics are never marked finished.
- **Past courses** (`roadmap/state.py: apply_grade`). A strong grade (B- or better) makes each of the course's
  topics *provisional*, which skips the topic's **first module only**. A weak pass (C to D) skips nothing. The rest
  of the topic stays on the roadmap, so that its next check confirms it.
- **The goal side is sequential** (`build.py: _study_order`). It stays on a topic until it is done, then moves to
  the next. That is deliberate: otherwise a skill's topics end up scattered.
- **With college courses turned off** (`include_semester: false`), `covered_now` still drops this term's topics,
  and nothing schedules them.

### Measured

A chemical student with the "Chemical engineering core" goal, built with `build_plan` on the real catalogue, with no
answers yet. Phase 1's tests turn these three cases into checks (section 6):

| When | What the roadmap does | Cost |
|---|---|---|
| Semester 3, Aug 2026 | Schedules four topics that semester 4's courses teach. Example: heat exchanger design, 32 h in Sep–Oct 2026, then taught again in Heat Transfer Operations from January | 52 h studied twice |
| Semester 4, Jan 2027, an **A in every course so far** | Brings back 20 topics of passed courses: material and energy balances, thermodynamics, fluid mechanics, heat transfer… Only each topic's first module is skipped | 154 h studied twice |
| Semester 4, Jan 2027, this term | 13 topics taught by this term's courses are dropped from the goal side (right). They are replaced by 229 h of blocks like "Mass Transfer Operations I: self-study", with no modules, resources or checks behind them | Nothing studied is counted |

When semester 4 ends, its 13 topics come back as well: the blank blocks left no finished modules behind them, and
an A skips only the first module.

---

## 2. The idea: one owner for each module

For every goal module, code decides once who teaches it:

- **a course**: a course the student takes (now, next term, or later in the degree as far as the catalogue says)
  covers the module's topic at or above the module's level, **and** that course's term starts before the goal's
  date. The **earliest** such course owns it. A later course that covers it again revises it.
- **the goal**: anything else.

| The owner is a course… | What the roadmap does |
|---|---|
| this term's | The module becomes one of the course's study blocks (section 4): scheduled in parallel with the other courses, due before the mid-sem or the end-sem |
| a later term's | The goal side doesn't schedule it. The roadmap shows it as *booked*: "Heat exchanger design: in Heat Transfer Operations, semester 4, from 8 Jan" |
| a past term's | The course has been taken. What the student did in the app counts as usual. For what wasn't, the grade decides (section 3.3) |

A goal module **above** the course's level (the course covers level 3, the goal needs 4) stays on the goal side. It
is scheduled no earlier than the end of that course's end-sems, so it builds on the course instead of running
ahead of it.

All of this is code, from the catalogue, the student's record and the calendar. The model plays no part.

---

## 3. Fix 1: never the same topic twice

### 3.1 Coverage across terms

- **New:** `roadmap/coverage.py`, a pure function of the KB, the profile and today. It returns, for each topic,
  the courses that teach it: `[(term_id, course_id, level)]`. The terms are this one, the later ones in the
  calendar, and, past the calendar, the later semesters of the programme (from `courses.csv`).
- Enrolment comes from `enrol.py` as it does now: core courses, chosen electives, honours, retakes. **An elective
  slot not chosen yet teaches nothing**, as no course is known. Choosing one, on Semester Planning or through the
  buddy's `choose_elective`, rebuilds the roadmap, and the topics move to the course.
- `covered_now` is replaced by the owner rule (section 2). With several goals (`merge_goal_items`), the same rule
  applies to every goal.

### 3.2 What the student sees

- **Roadmap and map:** booked modules appear on the course's island (the semester islands, `pages/journey/`) as "in
  your course". They no longer appear on the goal's path. The goal's total shows what the courses take off it:
  "278 h, of which 275 h in your courses".
- **Choosing an elective** (`pages/semester/`): each option shows its overlap with the roadmap. For example: "Covers
  3 of your roadmap topics: about 14 h off your roadmap". Code computes it with the same preview build used for any
  other change.
- **A goal date before the course** (for example, a placement in October and the course in January): the goal side
  teaches the module now, and the roadmap says the course will be revision.

### 3.3 After a course: test out instead of studying again

A grade alone doesn't show what a student remembers (`state.py`'s reason for "provisional"). Re-teaching every
module is the wrong answer to that, though: it costs 154 h in the example above.

- **Strong grade (B- or better), topic not shown in the app yet:** book one short **check** per topic (about 15
  minutes, the topic's bank questions, as in the skill check) instead of its modules.
  - **Pass:** the topic is shown at the course's level, and its modules up to that level are dropped.
  - **Fail:** its modules come back, starting where the check went wrong.

  The check is booked like a "Prove it" task (`build.py: prove_tasks`), so it is planned, moved and counted the
  usual way.
- **Weak grade (C to D):** as now. The modules stay, because re-learning is the point.
- **Modules finished during the term**, as course study blocks (section 4): already finished. Nothing to check.
- **A topic with too few questions for a check** falls back to today's rule (first module skipped). The checks
  are made only where the bank can support them.

### 3.4 Courses off (`include_semester: false`)

The student studies their courses in college, not in the app. The roadmap still doesn't schedule what a course
teaches: those modules are booked, not shown on days. After the term, section 3.3 applies.

---

## 4. Fix 2: the term's courses in parallel, paced to the mid-sems

### 4.1 A course's study blocks are its modules

For this term's courses, the semester side places the **modules the course owns**, not blank blocks. Each entry
names the course and the module ("Heat Transfer Operations · Heat exchanger design, part 2"). It opens the module
page, with its resources and checks, like any roadmap module. Marking it done writes the usual `finished` event,
so mastery counts it and it never comes back.

A course with nothing linked (Material Science, labs) keeps today's "self-study" and "revision" blocks. So does
the share of a course's credits that its linked modules don't fill.

### 4.2 Half before the mid-sem, half after

Each course's modules are split into a **before mid-sem** part and an **after mid-sem** part.

- **With a syllabus** (`syllabus.csv` rows, `before_midsem`): as given.
- **Without one** (every course today): code takes the course's modules in study order and puts the first share
  before the mid-sem. The share is the fraction of teaching days before it. The 2026-even term teaches from 8 Jan
  2027 to the mid-sems on 1 Mar, then from 6 Mar to 10 May, so about **45% before** (52 days of 113, leaving out
  the recess). The student can move a module to the other half, and that choice is kept.

Each module's part decides its due date: the day before the mid-sem, or the day before the end-sems.

### 4.3 In parallel

The engine already has the scheduler, written for syllabus units (`_semester`). It is reused for modules:

- Within each half, a course's modules are **released evenly** across the weeks: module k of n can start k/n of the
  way into the half.
- Each day's semester minutes go to released work, earliest due first, then earliest released. So four courses
  move together: by week 4 of a 7-week half, each has about half of its pre-mid-sem part done. No course runs
  first and fully.
- Within a course, modules keep their prerequisite order.
- **Falling behind:** today's rule stays. When the work due before an exam no longer fits the semester minutes
  left, it borrows goal minutes now, and anything still too much is reported as a shortfall ("Process Dynamics:
  2 h won't fit before the mid-sem").
- **The days before an exam:** the exam pause already stops goal work there and leaves semester study on. Course
  modules are semester study, so they carry on. Once a half's modules are done, its remaining days become
  revision of that half.

### 4.4 Goal work during the term

Goal-only topics (the ones no course teaches) keep the goal side's minutes and its one-topic-at-a-time order. The
term's split between semester and goal minutes is unchanged (`daycap.py`). What changes is that the semester
minutes now do roadmap work instead of blank blocks.

---

## 5. Decisions to confirm (recommended first)

1. **After a strongly passed course:**
   - (a) a short check per topic to test out (**recommended**, section 3.3);
   - (b) trust the grade, and drop the modules up to the course's level without a check;
   - (c) keep today's rule (only the first module skipped).
2. **A goal date before the course's term:** the goal side teaches it now and the course revises it
   (**recommended**), or the goal waits for the course (the goal's date may then be missed).
3. **The mid-sem split without a syllabus:** by the share of teaching weeks, in study order, with the student able
   to move a module (**recommended**), or ask the student to split each course at the start of the term.
4. **Later semesters past the calendar** (the catalogue knows every semester's core courses, but the calendar only
   has dates to May 2027): count them for booking (**recommended**: a semester-6 course still teaches it), or only
   terms with dates.

---

## 6. Order of work

| Phase | What | Done when |
|---|---|---|
| 1 | `coverage.py` and the owner rule; the goal side skips booked modules; a higher-level module waits until after its course's end-sems | The semester-3 case schedules 0 h of semester 4's topics; `roadmap/verify.py` checks that no module has two owners and none is scheduled before the course that owns it |
| 2 | This term's owned modules become the course's study blocks: the mid-sem split, releases, due dates; done means `finished` | The semester-4 case has no blank block for a linked course; four courses are each about half done at the mid-sem; shortfalls are reported as before |
| 3 | The test-out check after a strongly passed course (decision 1) | The semester-4 case with A grades re-teaches 0 h without a check; a failed check brings the modules back |
| 4 | Screens: booked modules on the course islands; course · module entries on Today; course progress by half; the elective overlap on Semester Planning; the goal's "of which in your courses" | Checked in the browser for a chemical student and an SDE student with an overlapping elective |
| 5 | Moving a module between halves, kept in `learner_settings` (decision 3) | A move survives a rebuild |

Each phase rebuilds existing roadmaps through the usual replan. Nothing a student finished is lost, because
finished modules stay finished.

### Tests

- Engine (no database): the owner rule, including the earliest course, the goal date before the term, an elective
  not chosen yet, a retake, courses off, and a higher-level module after the end-sems. The mid-sem split by
  teaching weeks. Parallel progress: four courses each about half done at the mid-sem, with none done first. The
  test-out check, booked, passed and failed.
- `tests/test_semester_overlap.py`: the three cases of section 1, built on the test catalogue. Hours studied twice
  must be 0 in each.
- `roadmap/verify.py` invariants: one owner per module; nothing booked for a course appears on a day before that
  course's term; every owned module is due before its exam, or reported.

### Files (expected)

- `apps/api/src/api/roadmap/coverage.py` (new); `roadmap/build.py` (`goal_items`, `merge_goal_items`,
  `_semester`); `roadmap/state.py` and `roadmap/evidence.py` (the check after a grade); `roadmap/verify.py`
- `apps/api/src/api/semester.py` (course progress from modules); the Today and plan routes, so a semester entry
  with a module is marked done like a goal module
- `apps/web/src/pages/home/` (Today's entries), `pages/journey/` (the islands), `pages/semester/` (the elective
  overlap)
- `data/knowledge_base/course_topics.csv` stays the source of which course teaches what. Its rows are `assumed` until someone
  checks them against the syllabus, and a wrong row books the wrong module. The fix for that is the data: correct
  the row and mark it checked.

---

## 7. As built (5 Dec 2026)

### What each phase does

| Phase | Built | Where |
|---|---|---|
| 1 | Every course of this term and the later ones books the modules of its topics (`course_topics.csv`) up to the course's level. Semesters past the calendar take the dates of the last calendar term of the same season, a year on for every two semesters. For a goal, a module belongs to the **earliest course that has it due on or before the goal's date**; the goal side counts it as covered and lists it in the roadmap's `booked`. An elective slot not chosen yet teaches nothing | `roadmap/coverage.py`, `build.goal_items` |
| 2 | A course's study blocks are its modules: split at the mid-sem by teaching days, released evenly over their half, due the day before that half's exams, placed earliest due first so the term's courses move together. What is left of the semester minutes stays "revision" for a course with modules, "self-study" for one without. Done means `finished`, by the module's check as for a goal module | `build._semester`, `semester.py`, `routes/dashboard.py`, `routes/plan.py` |
| 3 | A passed course vouches for each of its topics up to the course's level, **at most 2 for B or better and 1 for B- to D** (F: nothing). A topic with 3 or more multiple-choice questions in the bank gets a 15-minute test-out check at that level, first in the roadmap; while it is booked, the topic's modules up to that level stay off. Passed (70% of 3 to 6 answers, not struggling): known at that level. Not passed: the modules come back. **A topic the bank can't check is trusted at that level** without a check (decision 1(b) for those topics); My Journey draws its modules as known, "From your grade". Neither counts as a level shown on Mastery, and the first wrong answer on the topic ends it | `state.grade_level`, `state.testing`, `state.trusted`, `build.testout_tasks`, `checks.py` (`testout`), migration 0044 |
| 4 | Today: a course's module shows its course, the exams it is due before and the date. My Journey: a goal module a course teaches is drawn in its place as "In your course", with the course. A roadmap update's before-and-after: "…h more in your courses". Semester Planning: each course's modules before and after the mid-sem, done and due; each elective option for a slot: "Teaches 9 roadmap modules · 15.5 h off your roadmap" | `pages/home/panels.tsx`, `components/journey-map/`, `pages/semester/`, `routes/acads.py` |
| 5 | "Study it after (before) the mid-sem" on a course's module on Today, and the buddy's `move_course_module`: a card like any other roadmap change. The choice is kept in `learner_settings.course_halves` and every rebuild uses it; moving a module back drops it | `tools.py`, migration 0045, `coverage.split` |

### Where it differs from the plan

- **The owner rule uses due dates, not term starts.** A course owns a module only if it has the module due by the
  goal's date. A goal due in the middle of a course's term keeps the modules due after it, and the course revises
  them. This is decision 2 applied module by module instead of course by course.
- **A higher-level module waits for its prerequisites, not for the end-sems.** A goal module that needs a course's
  module starts on the day the course's last piece of it is placed, or the day after it is due when this roadmap
  doesn't place it (a later term, or college courses off). Goal work that doesn't need it starts at once.
- **The mid-sem share** is counted in teaching days (holidays and the recess left out): 47% for every term in the
  calendar, for example 35 of 75 days in 2026-even (the plan estimated 45% from calendar days).
- **After the mid-sem has begun**, what is left of a course's first half is due before the end-sems. Work that
  doesn't fit before the mid-sem is reported (`does not fit before the mid-sem`) and placed after it.
- **The semester islands** (`semester.island`) are not drawn on any page now, so the "in your course" stops are on
  the goal's own islands instead, and Semester Planning shows each course's study. `semester.island` still lists
  self-study and practice stops.

### Measured now

The same student as in section 1 (B.Tech Chemical, "Chemical engineering core", goal date 31 Dec 2027, 2 h on a
teaching day, 4 h on a free day), on the real catalogue:

| When | Before | Now |
|---|---|---|
| Semester 3, from 3 Aug 2026 | 52 h of semester 4's topics on the goal side | 0 h. 130 modules (230 h) are left to courses. The 4 h of later-term modules still on the goal side belong to semester 6 and 7 courses due after the goal's date (decision 2). Starting 2½ weeks into the term on 2 h days, 13.5 h of the first half doesn't fit before the mid-sem and is carried after it, reported |
| Semester 4, from 8 Jan 2027 | 229 h of blank blocks | The four linked courses each do about half before the mid-sem: Chemical Reaction Engineering II 14.2 h before / 16.4 h after, Heat Transfer Operations 16.0 / 16.0, Mass Transfer Operations I 3.1 / 4.3, Process Dynamics and Control 8.2 / 8.1. No shortfall; `verify` clean |
| Semester 4, an A in every course so far | 154 h of passed courses' topics taught again | 0 h at or below the grade's level. Of the 44 topics those courses cover, 11 are tested out (the bank can check them) and 33 are trusted. Goal work goes from 188 h with no grades to 63 h. The 55 h of those topics still on the goal side are all level 3: an A vouches for level 2 |
| Semester 4, a C in every course so far | — | The same 44 topics at level 1. 172 h of them stay on the goal side, all above level 1 |

Trusting a grade was chosen on 5 Dec 2026 for the topics the bank can't check, with the levels above; B- counts as
1, a weak pass, like C to D. When questions
are added for a topic, it moves from trusted to tested out by itself (`kb.checkable`).

### Tests

- `tests/test_semester_overlap.py` (no database): the split by teaching days, semesters past the calendar, the
  owner rule (earliest course, a goal due first, an elective not chosen yet, chosen), next term's courses left to
  them, a module that builds on a course's waiting for it, courses off, the term's courses together to the mid-sem,
  late work carried past it, finishing a course's module, test-outs booked, passed and failed, the check's pass mark.
- `tests/test_semester_overlap_api.py` (database): a test-out through the check routes; a course's module on Today;
  Semester Planning's elective overlap and course study; a move to the other half on a card, kept by the next
  rebuild, and moved back; the map's "in your course" stops.
- `tests/test_roadmap_readme.py`: the worked example in `roadmap/README.md`, with its new numbers.
- Checked in the browser on the test catalogue: Today's course module and its move card, the map's course stop,
  Semester Planning's course study and the elective ranking.

### Still to do

- `data/knowledge_base/syllabus.csv` is still empty; with it, a course's units would replace the split by teaching days.
- `data/knowledge_base/course_topics.csv` rows are still `assumed`. A wrong row books the wrong module to a course.
