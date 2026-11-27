# recmodel v2: plan

Written 2026-11-22. v2 keeps v1's job, one dated roadmap for a goal plus the semester's courses, and adds
what v1 left out: a quiz after each topic, an estimate of what the student has mastered, and a roadmap that
changes on quiz results. The six components and the papers behind them are in
[architecture.png](architecture.png). Numbers marked \* are starting values to tune, not findings.

Built on 2026-11-22. [README.md](README.md) says how to run it and what the first evaluation shows. Where
the build had to differ from the plan, the text below is corrected and the change is listed under
"Changed while building".

## Decisions

| # | Decision | Reason |
| --- | --- | --- |
| 1 | Code decides the roadmap. No model is called when a roadmap is built or replanned. | KnowPlan: a solver gave 100% valid plans, a direct LLM 73.5%. PersonaPath: the best LLM-written path passed 29.5% of cases. |
| 2 | A model is used in three places only: proposing graph edges, writing quiz questions (both offline, both checked), and as the baseline in the evaluation. | Each of these has a check that code or a person can run. |
| 3 | "Semester course scheduling" places study time. The courses are given, as in v1. | The seed has no syllabus, no credit limit and no option list for open electives, so there is nothing to choose courses on. |
| 4 | v2 writes quizzes and nothing else: no study notes, no model-written explanations. The reason for each change comes from code, as in v1. | Quiz answers are the one output rows 4 and 5 cannot work without. |
| 5 | v2 is a new package. It depends on v1 for what does not change (calendar days, enrolment, academic record) and keeps v1's profile, event log and roadmap shapes. | One copy of the calendar rules, and v1 stays runnable as a baseline. |

## How it fits together

```mermaid
flowchart TD
    subgraph OFFLINE["Offline: no student data"]
        CSV[v1 seed CSVs] --> BUILD[build the graph]
        LESSONS[crawled lessons] --> EDGES["edge proposer (model)"]
        EDGES --> REVIEW[a person approves]
        REVIEW --> BUILD
        PASSAGES[saved passages] --> WRITER["quiz writer (model)"]
        WRITER --> GATE[quote and support checks]
        GATE --> BUILD
        BUILD --> KG[(kg.sqlite)]
    end
    subgraph PLAN["Plan time: no model call"]
        PROFILE[profile] --> MASTERY["mastery per topic (BKT)"]
        EVENTS[event log] --> MASTERY
        KG --> NEED[modules still needed]
        MASTERY --> NEED
        NEED --> SOLVE["week for each module (CP-SAT)"]
        CAL[calendar and today] --> SOLVE
        SOLVE --> FILL[fill the days of each week]
        FILL --> VERIFY[independent check]
    end
    VERIFY --> ROADMAP[roadmap version]
    ROADMAP --> QUIZ[student studies and takes a quiz]
    QUIZ --> EVENTS
    QUIZ --> ADAPT{mastered, weak or neither}
    ADAPT -- "proposed change, student confirms" --> SOLVE
```

## 1. Pipeline (GenMentor)

GenMentor chains model agents through four stages and loops back after every session. v2 keeps the stages
and replaces the model in each one.

| Stage | GenMentor | v2 |
| --- | --- | --- |
| Goal to skills | Fine-tuned model reasons from duties to skills to levels | Read from the `apps/kb` profile of the chosen goal variant |
| Skill gap | Model compares skills with a resume | Graph query: the goal's modules minus what is mastered |
| Learner profile | Model rewrites knowledge, preferences and behaviour | Knowledge is BKT. Behaviour is pace and missed days from the event log. Preferences are carried, unused |
| Learning path | Model writes it, refined by a role-played learner | CP-SAT |
| Feedback | Role-played learner | Real quiz answers |

A role-played learner never changes a real student's roadmap. It appears only in the evaluation.

## 2. Knowledge graph in SQLite (InstructKG)

- **One file, `kg.sqlite`, compiled by a build command.** The hand-edited truth stays in CSV so changes show
  in a diff. The file is read-only at plan time and holds no student data, which is KnowPlan's rule that the
  knowledge side is built before any profile is seen.
- **Edges.** `part_of` and `depends_on` are InstructKG's two relations (module in topic in skill; prerequisite).
  v2 adds `covers` (course to topic), `requires` (goal variant to skill), `tests` (quiz question to topic) and
  `cites` (quiz question to passage).
- **Every edge carries a status, a source and a quote. A model-proposed `depends_on` edge never blocks**
  until a person approves it. v1's 13 hand-written draft edges keep blocking, as they do in v1.
- **Proposing edges.** As in the paper: pairs are considered only when two topics appear in the same lesson
  or lesson cluster; the model sees the teaching order and whether each topic is being defined, shown as an
  example or assumed; it must return a direction and an exact quote; code rejects a quote that is not in the
  text; a person approves. In the paper's own human check 14 of 20 sampled Algorithms edges were fully
  correct, so nothing is approved automatically.
- **Limit today.** The crawled catalogue has the order, objectives and abstract of 303 lessons but no lesson
  text. So what runs today is the order signal alone, with no model: it proposes 2 edges. The model judge
  is written and tested with a stand-in, and waits for lesson text.

## 3. Study-time scheduling (KnowPlan + CP-SAT)

- **CP-SAT chooses the week for each goal module and quiz; v1's placer fills the days.**
  "Module in week" has the same shape as KnowPlan's "course in term", and it keeps every solve small.
- **One objective at a time, each fixed at its best before the next** (KnowPlan's ladder):
  1. keep the most weighted goal work (v1's exact compress: SHOULD before COULD, shorten before drop);
  2. finish as early as possible: the week that packing the work from today ends in;
  3. on a replan, least movement: the weeks each entry moved from where it was, summed, is smallest;
  4. a fixed tie-break by study order, so equal answers come out the same.
- **Rules that always hold:** approved prerequisites first, a quiz within 1\* week of the work it tests,
  nothing past the hard date, no MUST module cut, nothing mastered or finished placed again, and no week
  given more than its minutes plus one entry running over.
- **v1's two replan choices are the same model with one setting changed.** Shift keeps everything.
  Compress cuts until the work ends on the previous finish date.
- **Proven, or marked not proven.** The budget is CP-SAT's deterministic time (0.5\* per objective), not
  seconds, so the same inputs give the same roadmap on any machine. When an objective is not proven
  optimal inside it, the best answer found is kept and the roadmap says so. KnowPlan does the same and
  counts such a plan as uncertified. If no answer is found at all, v1's placer builds the roadmap.
- **Judged on the days.** The week model lets one entry run over a week's end, so it is an approximation.
  Each solve is therefore filled day by day next to plain packing, and the solver's roadmap is kept only
  when it is no later and really moves less. v2 can then never move more work than v1's packing.
- **Semester work is unchanged:** a reserved share of each day, split by credits, never moved by a replan.
  Syllabus units, once collected, enter the model as items due the week before their exam.
- **`verify` checks against the approved graph, never against the solver's own model.**

## 4. Quiz-driven adaptation (LearnMate² + Agentic University)

- **The loop is plan, study, quiz, adapt** (LearnMate²). The adapt step was added to that system because
  its first study showed fixed plans going stale.
- **Two quiz layers**, cut down from Agentic University's three: a topic quiz (5\* questions) after the
  last module of each topic and level, and a mixed quiz (8\*) after a skill's last topic. Multiple choice with four options,
  so code grades it. A claim of "I already know this" triggers a 3\*-question check, which closes the loop
  v1 left open.
- **Two kinds of evidence** (Agentic University). Starting, finishing, time spent and claims are exposure and
  never change mastery. Scored answers do. A claim and wrong answers on the same topic are both kept.
- **The rule after a topic quiz:**

  | Estimate | Change |
  | --- | --- |
  | 0.95 or more | Skip the topic's remaining modules at or below that level |
  | Under 0.40\* | If the missed questions or a low estimate point to a prerequisite topic, put that prerequisite's module back before the topic. Either way add practice: 5\* more questions with feedback. At most 2\* repairs per topic, then the topic is flagged |
  | Between | Carry on, and quiz again later |

  Before for a missing concept and after for missing practice is Agentic University's placement rule.
- **Practice is questions, not a repeated module.** v2 writes nothing but quizzes, and in Koedinger's data
  it is answered questions with feedback that raise accuracy.
- **Changes are small and confirmed.** Objective 3 keeps the rest of the roadmap still. Each change is listed
  with its reason, and the new version replaces the old one only when the student accepts. Both papers apply
  changes only after confirmation.
- **Not borrowed:** Agentic University's three-model diagnosis panel, and model-written revised plans.

## 5. Mastery tracking (BKT + Koedinger)

- **One BKT estimate per student, topic and level.** BKT (Bayesian knowledge tracing) keeps a probability
  that the topic is known and updates it after each answer from four numbers: known at the start, learned at
  each attempt, guess and slip. The level shown is the highest level whose estimate has reached 0.95, the
  criterion in Corbett and Anderson's tutor. `build` still reads "level shown per topic", so it does not change.
- **The start is personal, the learning rate is shared.** Across 27 datasets and about 7,000 students,
  Koedinger found starting accuracy spread from 55% to 75% (middle half of students) while the gain per
  attempt spread only from 1.7 to 2.6 points. So "known at the start" comes from the student's grade, claim
  check or earlier answers, and "learned at each attempt" is one value for everyone. v1's `pace` stays a
  multiplier on time, not a learning rate.
- **Practice budget.** A typical student needed 7 attempts to reach 80% and a low starter 13, so the bank
  holds at least 15\* questions per topic and level.
- **Starting values\*:** guess 0.25, slip 0.10, learned per attempt 0.15. Known at the start: 0.95 where a
  grade already supports the level, 0.50 after a claim, 0.30 otherwise. They are not tuned yet.
- **Feedback is required.** The regularity was measured where every error got immediate feedback and a worked
  answer, so each question shows the right answer and its passage once answered.
- **Why not Koedinger's own model:** it is a regression that needs logs from many students. BKT updates one
  student at a time with none.

## 6. Evaluation and baselines (PersonaPath + ALCE)

- **Simulated students in a 1:3:1 mix of low, average and high** (PersonaPath), each with a profile, a goal and
  a hidden true accuracy per topic. Their answers follow Koedinger's growth curve, which is not BKT, so the
  tracker is tested against something it did not produce.
- **Run step by step, with replans.** In PersonaPath, writing the whole path in one go instead of step by
  step cost LLMs up to 29 points of adaptivity.

| Measure | From | v2 must reach |
| --- | --- | --- |
| Validity: no prerequisite broken, nothing outside the graph, days within their minutes | PersonaPath, v1 `verify` | 100% |
| Adaptivity: gap between mastery and the level of what is placed next; different roadmaps after a strong and a weak quiz | PersonaPath, v1 twin test | Better than every baseline |
| Efficiency: required levels reached by the hard date, no stalled stretch of 5 steps | PersonaPath | Better than every baseline |
| Final pass: all three at once | PersonaPath | Reported per persona group |
| Tracking: BKT estimate against the hidden accuracy | ours | Reported |
| Quiz bank: share of questions whose cited passage supports the keyed answer, and share of citations needed | ALCE | Gate: a failing question is not served |

- **ALCE is used only on the quiz bank**, because quizzes are the only text v2 writes. It is reported with
  answer-key correctness: in ALCE, returning the top passage as the answer scored 99% on citations while
  correctness and fluency fell. ALCE's own judge agreed with people on 85% of support judgements, so 50\*
  questions are also checked by hand.
- **Baselines:** v1 (no quizzes, no BKT), a direct-prompt LLM, and a GenMentor-style LLM pipeline. All are
  given the same graph and go through the same placer and the same `verify`. The two LLM baselines are
  written and tested with a stand-in model, and have not been run: no model is configured in this repo.
- **Ablations:** v2 without the quiz loop, with v1's score thresholds in place of BKT, and with v1's placer
  in place of CP-SAT.

## Seed

`seed/students/S001.json` and `seed/calendar.json` are copied from v1 unchanged, so a second copy of each now
exists. The catalogue and the graph CSVs are read from v1's seed at build time and are not copied. Demos use
`today = 2025-08-04`, because the calendars are for 2025-26 and S001's hard date is 31 March 2026.

`seed/policy.json` holds v2's numbers. `seed/quiz/` holds the 210 questions, the 201 passages they cite, the
list of source articles and the judges' verdicts. `seed/proposed_edges.csv` holds the proposed edges. The
evaluation's students are generated, not stored.

## Build order

All six steps are built. Each ends in something that runs.

1. Graph: schema, build from v1's CSVs. Checked: v1 builds the identical roadmap from it (same fingerprint).
2. Mastery: answer events and BKT. Checked: with no answers, v1 reads the same log.
3. Solver placement. Checked: the first build is proven optimal and passes `verify`.
4. Quiz bank for the 14 topics that have hand-written modules, with its gate.
5. Adaptation rule, change list and confirmation.
6. Evaluation: simulated students, v1 and three ablations.

## Changed while building

| Plan said | Built | Why |
| --- | --- | --- |
| Only approved prerequisite edges block | v1's draft edges block too; model-proposed ones never do | All 13 seed edges are drafts, so the plan's rule would have removed the one prerequisite S001's roadmap pulls in |
| Objective "even out the weekly load" | A hard rule: no week gets more than its minutes plus one entry | Work is packed from today, so every week is already full |
| Objective "move the fewest modules" | "Least movement": weeks moved, summed | Fewest-moved could not be proven on a replan with 120 entries; the summed form usually can |
| Unproven solve falls back to v1's placer | The best answer found is kept and marked not proven | KnowPlan's own rule, and the answer is still checked day by day against packing |
| One quiz per topic | One per topic and level | The estimate is per topic and level, and a weak level 2 is worth catching before level 3 |
| About 210 questions at 15 each | 210 questions at 10 for each of 21 topic-levels | 14 topics have 21 topic-levels; 15 each stays the target |
| Passages: to be settled | English Wikipedia, CC BY-SA 4.0, pinned to a revision | The crawl lists no resource as adaptable; this is a default you can reverse |

## Open items

- **Tune the quiz numbers.** In the first evaluation a "mastered" call after five questions was right
  under half the time against Koedinger's 80% line, and the plain score rule led to more practice and more
  true mastery than BKT's 0.40 cut-off. See README.md.
- **Bank size.** 210 of about 810 questions for `sde_entry_level`, and 10 where 15 are wanted.
- **Judges.** The bank was written by Claude subagents, and another agreed with the key on all 210. The
  check that each quote supports its answer was stopped before it finished, and no person has reviewed the bank.
- **Not run:** the two LLM baselines, the model judge for proposed edges, and the model quiz writer.
- **Not wired in:** the API and the web app still use v1.
- **Carried over from v1:** draft modules, 13 unreviewed prerequisite edges, no syllabus, no 2026-27
  calendars, no credit limit.
- **Not in v2:** course and elective choice, study notes, model-written explanations, free-text goals.

## Sources

| Row | Source |
| --- | --- |
| 1 | GenMentor, Wang et al., WWW 2025, [arXiv 2501.15749](https://arxiv.org/abs/2501.15749) |
| 2 | InstructKG, AlRabah et al., [arXiv 2602.17111](https://arxiv.org/abs/2602.17111) |
| 3 | KnowPlan, Cao et al., [arXiv 2608.06530](https://arxiv.org/abs/2608.06530) |
| 4 | LearnMate², Wang, Lee and Mutlu, DIS 2026, [arXiv 2605.06257](https://arxiv.org/abs/2605.06257) |
| 4 | Agentic University, Fan et al., [arXiv 2610.40492](https://arxiv.org/abs/2610.40492) |
| 5 | Koedinger et al., PNAS 2023, [doi 10.1073/pnas.2221311120](https://doi.org/10.1073/pnas.2221311120) |
| 5 | Corbett and Anderson, Knowledge tracing, UMUAI 1995, [doi 10.1007/BF01099821](https://doi.org/10.1007/BF01099821) |
| 6 | ALCE, Gao et al., EMNLP 2023, [arXiv 2305.14627](https://arxiv.org/abs/2305.14627) |
| 6 | PersonaPath, Liu et al., [arXiv 2609.18861](https://arxiv.org/abs/2609.18861) |
