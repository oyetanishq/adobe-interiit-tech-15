# Personalisation, adaptation and mastery: what we found, what we built, what is left

An audit of the three rubric dimensions (15% each) that depend on how well we know the student: Personalisation, Adaptation and Mastery Evaluation. It covers how each worked in the code, the bugs found, what the brief asks for, the design we chose, what is now built and what is still to do.

**Status.** Build steps 1 to 4 are done: all nine bugs are fixed, and the mastery model, the adaptive skill check, re-checks, skill mastery and the goal's readiness list are in the code. Steps 5 and 6 are mostly open. [What is built](#what-is-built) has the list; the tables under [What was missing](#what-was-missing) say for each rubric line where we stand now.

New to this part of the code? Read [the simple guide](simple-guide.md) first: the same facts in plainer words, with a glossary and worked examples.

**Sources.** The audit read the code at commit `10c6c20`; `docs/reference/problem-statement.pdf` (the brief); `docs/personalisation/personalisation-strategy.pdf` (the strategy); `docs/assessment/mastery-criteria.pdf` (the mastery spec); and the team's earlier simulations in `docs/research-report/reference/`. All three PDFs were read in full, diagrams included.

**Numbers.** Figures marked *measured* come from running the roadmap engine on the seed with a mocked student (semester 5, no mapped grades, goal Entry-level SDE, 3 hours on weekdays and 5 at weekends), or from [`rules_sim.py`](rules_sim.py) in this folder. "Before" is the code at `10c6c20`, "now" is the code after the build. The build was tested on a throwaway database; the dev database got one schema migration and no row changes. Written 29 November 2026.

## The short version

- **The planner was the strong part, and is unchanged.** It is deterministic, checked by an independent verifier, changes only through a preview the student accepts, and answers an impossible request with the reason and the best valid alternative.
- **The evidence feeding the planner was the weak part.** Every problem found was about what we learn from the student, how much we trust it, and when we act on it.
- **The skill check asked everyone the same questions**, and **mastery was granted too easily**: two correct multiple-choice questions (MCQs) marked a topic as demonstrated at the level the goal requires. *Measured, before:* an all-correct onboarding check removed 23 of 85 modules, 52 of 211.5 hours, whatever the student had said about themselves.
- **What is built now.** One mastery model, taken from the mastery spec with two corrections that our own simulation requires. Three levels of mastery: topic, skill, goal. A skill check that adapts by topic and needed no change to the question bank. Only a first attempt at a question counts. *Measured, now:* the same all-correct check removes 12 hours for a student who rated themselves low, 26 for "On my own" and 47.5 for "Can teach others", and in every case it keeps a later module of each skipped topic to confirm the pass.
- **What is still open.** Most of what onboarding asks still changes little: the buddy now sees it and session length sets the quiz length, but modules have no learning resources to choose between. Adaptation still waits for the student to open Home. Overrides are not remembered, and interest against evidence is not handled. These are build steps 5 and 6.

## What is built

| Bug or gap | Status | Where |
| --- | --- | --- |
| 1 The skill check is the same for everyone | Fixed. The starting topic comes from the rating, a pass moves deeper and a miss moves back, and the questions come from a shuffle seeded per student | `api/diagnostic.py` |
| 2 The lowest ratings switch the check off | Fixed. Every rating is checked; a low one starts at the first topic | `api/diagnostic.py` |
| 3 Scores recorded at the level the goal requires | Fixed. There is no level on a score any more: the level comes from the topic's state | `api/roadmap/state.py` |
| 4 A C- counts like an A*, a D counts for nothing | Fixed. B or better is provisional, B- to D is a flagged weak pass (B- moved down on 5 Dec 2026) | `data/knowledge_base/policy.json`, `state.py` |
| 5 Pace is not measured | Fixed by not pretending: no time is sent, so pace stays 1.00 until real timing exists | `routes/plan.py`, `routes/dashboard.py` |
| 6 A quick "I'm not sure yet" is thrown away | Fixed. It always counts, as a wrong answer | `api/answers.py` |
| 7 "Do this later" has no later | Fixed. Home offers the check until it is taken, and another round any time | `/skill-check`, `routes/dashboard.py` |
| 8 The results screen says the same to everyone | Fixed. Per skill: what you said, what the check found, what your plan does | `pages/onboarding/skills.tsx` |
| 9 A repeated question counts as new evidence | Fixed. Only the first attempt counts; a worked example never does | `api/answers.py` |
| One mastery model, six states | Built | `api/roadmap/evidence.py` |
| Re-checks at 7, 14 and 28 days | Built, inside the weekly check; any counted answer after the due date is also the re-check | `routes/dashboard.py` |
| Skill mastery, four rules | Built | `api/mastery.py` |
| Ready for the goal, with timed sets | Built. A coding mock, a mock-interview set, a timed SQL set, a timed mixed set, a timed skill quiz | `api/sets.py`, `/practice/set/:id` |
| Written answers graded three times | Built | `api/llm.py` |
| The buddy sees the student's preferences | Built (in its context for every message) | `api/chat.py` |
| Session length sets the quiz length | Built | `routes/practice.py` |

*Measured, before and now* (the mocked student, goal Entry-level SDE, 85 modules and 211.5 hours with no evidence):

| Case | Before | Now |
| --- | --- | --- |
| All-correct skill check, low rating | 52 hours removed, nothing kept to confirm | 12 hours removed, 8 hours kept to confirm |
| All-correct skill check, "On my own" | The same 52 hours, on the same questions | 26 hours removed, 26 hours kept to confirm |
| All-correct skill check, "Can teach others" | The same 52 hours | 47.5 hours removed, 51.5 hours kept to confirm |
| Every answer wrong | 8 questions | 11 questions for a low rating (one per skill), at most 24 |
| 3 of 3 on the check of the first graphs module | All four graph modules skipped, 9 hours | The module is completed. The topic is Learning (estimate 0.948); the three other modules stay |
| Ten modules finished | Pace 0.875, the plan shrinks from 197.5 to 173.1 hours | Pace 1.00, the plan does not shrink |
| A B in Computer Programming | 8 modules skipped | 4 first modules skipped, 4 kept to confirm |

The tests are in `apps/api/tests/`: `test_evidence.py` (the model, the state and the roadmap on all three goals), `test_counting.py` (which answers count, the skill check's movement, written grading, timed sets) and `test_mastery.py` (the skill rules). 78 tests, no database needed.

**Data added, with a yes for each.** The grade table in `policy.json`. Four SQL tasks in the bank (five in all), each checked on the grader: the reference query scores 100%, a common mistake 30%, and a second correct way of writing it 100%. Two skills, five topics and ten draft modules for the FreeCAD and OpenFOAM tasks, listed in the Chemical core trainee goal as optional skills: 17.5 hours of optional work, dropped first when a plan is compressed. All 417 hands-on tasks now belong to a topic a student can see; before, 100 did not.

**Not built, and why.** A readiness list in `goals.json` (it is in `api/sets.py`). Feedback timing and "on a mistake" from the practice settings. An open profile with "this is wrong" buttons. A rebuild after every sitting without waiting for Home. Interest against evidence. (Built since: learning resources per module, `api/resources.py`; the institute credit limit, `roadmap/enrol.credit_checks`; a change of resource, a study circle, then a mentor for a stuck topic, `api/stuck.py`; a ruled-out elective as a lock, `plan_locks`; elective ranking, `elective_preferences`.)

## How it worked before

This section and the next describe the code at `10c6c20`, before the build.

```mermaid
flowchart LR
    R[Academic record] --> S
    O[Onboarding answers] --> C[Skill check]
    C -->|one score per topic| S[Student state: level shown per topic]
    P[Module checks, quizzes, practicals, written answers] -->|one score per sitting| S
    S --> G[Gap against the goal]
    S --> B[Roadmap build and verify]
    B --> V[Preview with reasons]
    V -->|student accepts| N[New roadmap version]
    N --> P
```

Every topic has a level from 1 to 3 (how deep the student has shown they can go), and every goal says which level it requires for each skill. Everything below turns on that one number per topic.

The brief's loop, stage by stage:

| Stage in the brief | What we have |
| --- | --- |
| Assess | Onboarding skill check. Short, not adaptive |
| Personalise | A verified roadmap from the goal, grades, check results, hours and calendar. Preferences unused |
| Learn | Modules on calendar days. No learning resources attached |
| Practise | Module checks, quizzes, a weekly check, hands-on tasks, written answers |
| Adapt | A previewed rebuild after new scores or missed work, when the student opens Home |
| Demonstrate mastery | One score over a threshold. No rule for "ready for the goal" |

### What onboarding collects, and what reads it

| Input | Read by |
| --- | --- |
| Academic record (grades, entered by an admin) | The engine. A pass marks the topics the course covers as shown. Only 25 courses have a topic mapping |
| Goal (three cards: Entry-level SDE, Backend SDE, Chemical core trainee) | The engine: which skills, the required level, how necessary each is |
| Overall level (beginner, intermediate, advanced) | Nothing |
| Confidence per skill (five steps, or "Not sure") | Only the bottom two steps: they remove the skill from the check. The top three behave like no rating (`routes/onboarding.py:164`, `diagnostic.py:35`) |
| Skill check answers | The engine, as one score per tested topic |
| Learning formats, practice types, practice style, notes to the buddy, things to avoid | The Profile page shows them. The engine, the practice pages and the chat context never read them |
| Weekly hours, target date, college courses on or off, full or compress | The engine: capacity per day, the fit check, what to cut |

### How gaps are found

The engine recomputes the student's state from grades and the event log on every call (`roadmap/state.py`):

| Evidence | Effect |
| --- | --- |
| A grade of C- or better | The course's topics are shown at the level the course covers. D and F give nothing |
| A score of 0.8 or more | The topic is set to the level written on the score |
| A score under 0.5 | The topic drops one level and is marked weak; a review of its prerequisite (or a repeat) goes in front |
| A finished module | Exposure only, never mastery |
| "I already know this" in chat | A three-question quiz is proposed; nothing is skipped on the student's word |

The gap of a skill is `1 − (level shown ÷ level required)`, averaged over its topics. The overall gap is the average over skills, weighted by how necessary each is for the goal, and banded SMALL, MODERATE or LARGE. A skill with no evidence is UNKNOWN and listed apart, never counted as zero (`mastery.py`).

A second estimate runs beside this one: Bayesian knowledge tracing (BKT), a running probability that the student knows a topic, updated after every graded answer. It is shown on My Growth and ranks the optional semester practice. It does not decide what the roadmap skips.

### How mastery is evaluated

| Assessment | Size | Graded by |
| --- | --- | --- |
| Onboarding skill check | Up to 24 MCQs: 2 per topic, a third on a split; a weak topic ends that skill | Answer key |
| Module check | 3 MCQs; 2 of 3 completes the module | Answer key |
| Topic quiz | 3 to 10 MCQs, unseen questions first | Answer key |
| Weekly check (Saturdays) | 2 MCQs on each of up to 4 topics studied that week | Answer key |
| Hands-on task (code, SQL, notebook, DWSIM, FreeCAD, OpenFOAM) | One task | The grader's tests |
| Written interview answer | One answer | One LLM call against the rubric |

Each sitting becomes one score for its topic, and one score of 0.8 or more is enough for the topic to count as demonstrated. "Completed" (modules finished) and "demonstrated" (level shown) are kept apart, as the brief asks.

### How the plan adapts

- **New scores.** Home shows a "your results change your roadmap" preview when the student opens it. Accepting it saves a new version, with a reason for every module skipped, added, moved or retimed.
- **Missed work.** Two previewed choices: shift (keep everything, finish later) or compress (keep the date, trim optional work).
- **Requests in chat.** Goal, target date, hours, breaks, tests, electives, college courses. Each is a preview card; an impossible one comes back with the reason and what would fit.
- **Admin edits to grades.** The roadmap is rebuilt at once.
- **Evening check-in.** Mood and "what got in the way" reach the chat as context and can add a first step to one activity. The roadmap itself does not change.

## Bugs found

All verified in code at `10c6c20`; the measured ones were reproduced by simulation. All nine are fixed: [What is built](#what-is-built) says how.

| # | Bug | Cause | Effect |
| --- | --- | --- | --- |
| 1 | The skill check is the same whatever level the student picks | No MCQ carries a difficulty or level. Topics are always the first of each skill; the question is a fixed function of its position (`diagnostic.py:103`). Overall level is never read | *Measured:* "with a guide", "on my own" and "can teach others" give the identical 12 topics. Two students with the same goal get the identical 24 questions. A retake repeats them |
| 2 | The lowest ratings switch the check off | "Not explored" and "Just starting" skip the skill entirely | A student who rates every skill low is asked nothing; the results screen says "Pending" |
| 3 | Scores are recorded at the level the goal requires, not the level tested | `routes/practice.py:25` and `diagnostic.py:172` write the goal's required level on every score | *Measured:* 3 of 3 on the check of the first graphs module skips all four graph modules (9 hours). Two weekly-check answers do the same |
| 4 | A C- counts the same as an A*, and a D counts for nothing | `data/knowledge_base/policy.json` holds grade points (10, 9, 8…) where the engine expects levels (2, 1) | The brief's "weak grade in linear algebra" case is invisible to us |
| 5 | Pace is not measured | "Time spent" is filled in with the planned minutes of the first roadmap entry (`routes/plan.py:453`, `routes/dashboard.py:406`). For a module split across days that is a fraction of the module | *Measured:* after ten modules the engine believes pace is 0.875 and shrinks the remaining plan from 197.5 to 173.1 hours |
| 6 | A quick "I'm not sure yet" is thrown away | Any answer under 2 seconds is treated as a guess (`diagnostic.py:129`), including the honest one | The student is asked the same topic again |
| 7 | "Do this later" has no later | The check can only be opened from onboarding | A student who skips it never gets it back |
| 8 | The results screen says the same thing to everyone | "Starting readiness" is the raw share of correct answers; "next milestones" are the goal's first two skills | The student cannot see what the check changed in their plan |
| 9 | A repeated question counts as new evidence | Quizzes serve unseen questions first, then ones answered wrong before (`routes/practice.py:95`), and every graded answer moves the estimate (`mastery.py:58`). A question shown as a worked example can also come back as a quiz question | An answer remembered from the explanation counts as mastery |

## What was missing

"Before" is the audit's finding. "Now" is where the same line stands after the build.

### Personalisation

| The rubric asks | Before | Now |
| --- | --- | --- |
| Plan reflects skills, gaps and goal | Yes, but grade strength was lost (bug 4) | Yes. A strong grade and a weak one now lead to different plans. Still only 30 courses are mapped to topics |
| Plan reflects preferences | No. Collected and unused | Partly. The buddy reads them with every message, and session length sets the quiz length. Modules still carry no learning resources, so a format preference has nothing to choose between |
| Evidence weighed by reliability | Partly. Two thresholds; one score could outrank a whole course; nothing aged | Yes for mastery. One model: a grade sets the start, a first attempt moves the estimate, a guess is harder on a hands-on task, and mastery is re-checked. Behaviour and the LLM's own inferences are still not weighed, because nothing uses them |
| Valid against all constraints | Partly | The same. Time, breaks, prerequisites and already-shown work are verified. The institute credit limit is empty in `rules.json`, courses have no prerequisites in the catalogue, and student constraints ("not these two together", a credit cap) don't exist |
| Realistic for calendar and weekly time | Yes, but undermined by the fake pace (bug 5) | Yes. Pace stays 1.00 until time is really measured |
| Recommends only catalogue courses, citing codes | Partly | The same. Electives are listed with the goal topics each teaches, and the chat cites codes. No elective or minor is recommended; open electives and minors are placeholder data |
| Milestones beyond coursework | No | Partly. Timed coding mocks, mock-interview sets and timed sets are now milestones on My Growth. Projects and internships still do not enter the plan |
| Serves the brief's personas | Partly | The same. Three goals: two software, one chemical core. Higher studies, UPSC and startup are not modelled |
| Profile facts carry a source, a date and a state (the strategy's CURRENT, STALE, CONFLICT, UNKNOWN) | Partly. Nothing went stale; a disagreement was not shown | Better. A mastered topic goes stale on a schedule (Needs refresh), and the results screen shows what the student said beside what the check found. There is still no open profile where a fact can be corrected |

### Adaptation

| The rubric asks | Before | Now |
| --- | --- | --- |
| Changes with behaviour | Partly. Scores and missed work only | Better. Every counted answer moves a topic; a rushed answer and a repeat are told apart from evidence; ten answers without mastery mark a topic stuck. Time spent is still not measured |
| Continuous, not one-off | Partly | The same. Assessment is continuous, and re-checks now come back on their own. The plan still changes only when the student opens Home and accepts |
| More help when struggling | Partly. A prerequisite review or a repeat | A little better. A stuck topic is named with its reason, and a worked example counts as a new way in. Still never a different resource or format |
| Goal changes | Partly | The same. The student can ask to switch. Nothing notices drift, and there is one goal at a time |
| Interest versus evidence | No | No. Nothing detects it, surfaces it or reopens the goal |
| Student overrides | Partly | The same. A rejected preview is marked rejected and nothing else (`tools.py`): no reason, nothing locked, so the same change returns |
| Explains trade-offs | Yes | Yes. Home's update preview now also lists what changes and why, per module |
| Says "not possible" and offers the best valid option | Yes | Yes. Also for evidence the bank cannot provide: a timed set it cannot build is shown as "evidence missing", with the count that is short |
| No redundant content | Partly. Shown work was skipped far too readily (bug 3) | Yes. Mastered work is skipped, a pass skips one module, and a confident student who is right gets a shorter plan than a cautious one |
| Across semesters | Partly | The same. The plan runs to the target date; only the 2025-26 calendar is loaded |

The strategy lists twelve conflicts and a rule for each. Against the code now:

| Conflict | The strategy's rule | Now |
| --- | --- | --- |
| Interest vs evidence | Keep the goal, show the gap, add a bridge, re-test; offer other goals only if the gap stays large | Missing |
| Self-report vs assessment | The assessment wins; a claim triggers a three-question quiz | Works. The rating only decides where the check starts, the check decides what is skipped, and the results screen shows both side by side |
| Explicit preference vs behaviour | The explicit choice stays; suggest a switch once if results differ | Missing: behaviour is not compared with preferences |
| Declared hours vs observed capacity | Plan to the smaller; ask before cutting | Missing: only declared hours exist |
| Request vs hard rule | The rule wins; name the failing condition and the best alternative | Works for time and fit. Credit rules cannot fail because none are recorded |
| Recommendation vs student override | The rejection is locked in and the plan repaired around it | Missing |
| Goal vs CGPA and load | Show the trade-off; never pick an overload for the student | Missing: course workload is not modelled |
| Two goals at once | The student ranks them; time is split by rank | Missing: one goal |
| Source vs source | The institute record wins; both values are shown | Partly: only one source exists; the record lists rows that don't add up |
| Old vs new evidence | Recent tested evidence wins; a grade only sets the start | Works. A grade is provisional, one wrong counted answer ends it, and a mastered topic is re-checked |
| More AI help vs no measured gain | Change the resource; offer a mentor | Works: after two methods without gain, a different resource, then a study circle, then a mentor with the evidence (`api/stuck.py`) |
| Ambiguous request | One clarifying question, only when it changes the action | Works (a rule in the chat prompt) |

The strategy also lists fifteen signals, each with a visible change for the student. We now produce five (catch-up feasibility, plan disruption with reasons, eligibility for minors, topic mastery states, prerequisite gap), part of three (next action, elective fit, claim confidence: said against found, per skill), and none of seven (goal clarity, misconception, repeated error, response to tutoring, weekly capacity, elective workload, guidance format and depth).

### Mastery Evaluation

| The rubric asks | Before | Now |
| --- | --- | --- |
| Can tell whether the target skill was acquired | Partly. One score over a threshold, at a mislabelled level | Yes, at three levels: a topic's state, a skill's four rules, the goal's own checks |
| Diagnostic is short | Yes. At most 24 questions | Yes. At most 24; 11 when every answer is wrong and the ratings are low |
| Diagnostic is adaptive | No. It adapted its length only | Yes, by topic: where it starts, and which way it moves after each topic |
| Questions are reliable | Partly | The same. 2,564 MCQs with explanations, none reviewed, none tagged with difficulty (the design no longer needs the tag) |
| Grading is reliable | Partly. A written answer was one LLM call | Better. A written answer is graded three times; gradings more than one rubric point apart are shown but not counted. Still no comparison with human grades |
| Mastery rests on tested evidence | Yes, but nothing was ever re-tested | Yes, and it is re-tested 7, 14 and 28 days later |

The mastery spec lists what must never count as mastery. Against the code now:

| Must never count | Now |
| --- | --- |
| Finishing a module, or time spent | Holds: a finished module is exposure only |
| One correct answer | Holds: three or more counted answers, the last three correct, and the estimate at the bar |
| Work done with help | Holds for worked examples: a question shown with its answer never counts. The app has no hints yet |
| Rapid guesses | Holds wherever the answer is timed: the skill check, quizzes and module checks, which are answered one question at a time (`routes/checks.py` sends `response_ms`) |
| Repeated questions | Holds: only the first attempt counts |
| Self-report | Holds |
| The chat's impression | Holds: the chat cannot write mastery |
| Stale evidence | Holds: a mastered topic falls due for a re-check, and a miss returns it to Learning |

### Against the strategy's seven principles

| Principle | Now |
| --- | --- |
| 1. Hard rules before preferences | Holds: the verifier runs on every plan and every preview |
| 2. Weigh evidence by reliability | Holds for mastery (one model, a different guess rate for a question and a task). Was two thresholds |
| 3. Who owns the fact decides who wins | Half: tested evidence beats self-report. The student's own choices still win little, because little reads them |
| 4. Unknown is a state, not a zero | Holds, and "evidence missing" is now shown apart from "not yet" in every rule |
| 5. No personalising on thin data | Holds. Was broken: two answers skipped a topic, and a made-up pace resized the plan |
| 6. Propose, preview, confirm | Holds |
| 7. Every adaptation shows its reason | Holds for roadmap changes, and now for every topic's state |

## Decisions

Four sources said different things about mastery: the code, the first version of this document, the mastery spec and the strategy. This is what we built, and why.

### The mastery bar, tested

`rules_sim.py` runs each rule on 20,000 simulated students per row, on 4-option MCQs.

| Rule | A guesser is marked mastered within 10 answers | A learner is marked before they know it | Answers needed by a student who knows it |
| --- | --- | --- | --- |
| Before: 2 of 2 in a weekly check | 27.6% | 23.0% | 2 |
| Handoff: estimate 0.80 after 3 answers (close to what this document first proposed) | 22.7% | 20.0% | 3 |
| Mastery spec: 0.95 and the last three correct, guess rate 0.20 | 9.7% | 9.0% | 3 |
| **Chosen: the spec's rule with guess rate 0.25** | **2.9%** | **2.7%** | **4** |
| The same, for gateway topics: 0.98 | 1.3% | 1.3% | 4 |

The spec sets a target of 5% false mastery or less. Its threshold alone does not reach it; its threshold plus its own guess-rate change does. So the guess rate is part of the rule from day one, not a later refit. The team's earlier simulation (`docs/research-report/reference/mastery/sim_out.txt`, section B2) points the same way: under a 0.95 rule a pure guesser reaches "mastered" 31% of the time within 30 MCQs, which is why the cap at 10 answers and the later re-check both matter.

### Where the sources disagree

| Question | The mastery spec says | We built | Why |
| --- | --- | --- | --- |
| What is the unit of mastery? | Concept, then skill, then goal | Our **topic** is the spec's concept. Then skill, then goal | Questions are tagged by topic, 20 per topic. Splitting further leaves too few |
| How many estimates? | One, BKT | One BKT per topic, updated per answer. It replaces the two score thresholds | Before, two models disagreed and the weaker one drove the plan |
| The bar for a topic | Estimate 0.95 or above (0.98 for gateway topics) and the last three valid answers correct | The same, with guess rate 0.25 for MCQs and 0.05 for hands-on tasks | The table above |
| Sittings and time | Retention is checked at skill level, 7 or more days later | The same. Our earlier "two sittings" rule is dropped | Delay is what shows retention; the spec's rule measures it directly |
| Repeated and helped answers | Repeats excluded; hinted or second attempts scored wrong | The first attempt at a question counts once. Later attempts are practice and never move mastery | The first attempt is already scored; scoring the retry wrong would count one mistake twice |
| A pass in the skill check | Provisional: skips the primer only | Provisional skips the topic's first module, and only while a later module of the topic stays in the plan to confirm it. A pass never removes a whole topic | It fits our modules: 136 of 141 topics have exactly two. *Measured:* an all-correct check removes 12 to 47.5 hours, by rating, and keeps 8 to 51.5 hours to confirm. Before, it removed 52 hours and kept nothing |
| How the check adapts | Not specified | By topic: the starting topic comes from the student's rating; a pass moves deeper, a miss moves back. A pass also covers the start of what comes before it: the topics it builds on, and the earlier topics of the same skill that are not harder. No difficulty tags | The spec's own research: difficulty labels written by an LLM correlate weakly with real difficulty. We dropped our earlier plan to tag 2,564 questions, so the question bank did not change. Without the "what comes before" rule a confident student who passed a middle topic had 2.5 hours skipped; with it, 26 |
| Grades | A starting estimate only | B or better: Provisional, and a higher starting estimate (0.45). B- to D: a weak pass, flagged. Either vouches for the course's topics up to level 2 or 1 (docs/roadmap/semester-and-roadmap.md 7) | Both friend documents agree. It also makes the brief's "weak grade" case visible. *Measured:* three correct answers confirm a topic after a strong grade (0.982); four are needed without one |
| Forgetting | Recall halves every 7 days at first; refresh when recall falls under 0.8 | Fixed re-check intervals: 7 days after mastery, then 14, then 28. A miss halves the interval | With a 7-day half-life the spec's formula asks for a refresh after 2.25 days, but its own retention rule only counts answers 7 or more days later. Intervals satisfy both |
| Stuck students | 10 valid answers without mastery: change strategy | The same. Our earlier "three failed sittings" is dropped | Per-answer, like the rest of the model |
| Written answers | Grade 3 times; a spread over 1 rubric point is provisional and goes to a reviewer | Grade 3 times and take the median. A spread over 1 point is not counted, and the student is told | We have no reviewer role yet; "not counted" is the safe default |
| Level 3 ("can solve new problems") | Transfer: items combining two or more concepts | A hands-on task on the topic, passed at the first full submit. Where the bank has no task for the topic, an estimate of 0.98 | The bank has no multi-topic items. *Measured:* it has hands-on tasks for all 9 topics with a level-3 module in Entry-level SDE, and for 2 of the 5 in Backend SDE |
| Misconceptions, repeated errors, hint dependency | Rules C4, C5, S5, S6 | Later | The bank has no error tag per wrong option, and the app has no hints |
| Unlocking the next topic | Fix the readiness formula so it can pass | Not needed | The roadmap already orders work by prerequisite; nothing is locked |
| Ready for the goal | Gap is small, no skill unknown, and the persona's own evidence | The same, with pass bars written for our three goals | The spec's personas are not our goals |

Four places where the mastery spec does not fit our data as written, and what we do:

1. **Three correct answers are not enough from a cold start.** With guess rate 0.25, three correct give 0.948, just under 0.95. A fourth gives 0.987. We accept four.
2. **The target "two extra answers or fewer after true mastery" cannot be met** with a last-three-correct rule: the minimum is three. *Measured* median: 4. We set the target at 4.
3. **"At least two templates"** needs a template tag the bank does not have. We require three distinct questions and add templates later.
4. **100 hands-on tasks belonged to no goal.** The 60 FreeCAD and 40 OpenFOAM tasks sat under two skills (`cad_modeling`, `cfd_modeling`) that the knowledge base did not have at all. Fixed: the two skills, their five topics and ten draft modules are now in the seed, and the Chemical core trainee goal lists both as optional skills.

From the strategy's eight changes we take: preferences change how a module is learned and never whether practice happens; no "learning style" labels, only a format preference that orders resources; partial overrides; an open profile where every fact shows its source and can be corrected; confidence calibration (how far a student's self-ratings match their results); and the rule we already follow, that the engine builds the plan and the LLM never writes it. Two goals at once, and new goals for higher studies, UPSC and startup, need knowledge-base work and come later.

## The design

### 1. Which answers count

An answer moves mastery only if all of these hold. Everything else is still shown to the student as practice.

| Rule | Detail |
| --- | --- |
| First attempt | The first time this student answers this question. A full submit of a hands-on task counts; a run never does (already true) |
| Not rushed | At least 2 seconds, wherever the answer is timed (the skill check and quizzes). Later: at least 20% of the question's median time, once a question has enough answers |
| Not helped | The question was not shown to this student as a worked example. When hints exist, a hinted answer counts as wrong |
| Graded reliably | A written answer counts when three gradings agree within one rubric point |
| "I'm not sure yet" | Always counts, as a wrong answer |

Who may change what, following the strategy's tiers:

| Source | May change what the student can do | May change what the student wants |
| --- | --- | --- |
| Institute record | Sets the starting estimate; settles eligibility | Nothing |
| Counted answers | One update each | Nothing |
| The student's own statement | Nothing; it starts a short quiz | Wins over anything learned from behaviour |
| Behaviour (accepts, rejects, completions) | Nothing | Only after a minimum sample, and only where the student gave no explicit choice |
| The LLM's inference | Nothing | A suggestion the student confirms |

### 2. Topic mastery

```mermaid
stateDiagram-v2
    state "Needs refresh" as Refresh
    [*] --> Unknown
    Unknown --> Learning: first counted answer
    Unknown --> Provisional: passes the skill check, or a strong grade
    Provisional --> Mastered: confirmation correct
    Provisional --> Learning: confirmation wrong
    Learning --> Mastered: the mastery rule passes
    Learning --> Stuck: 10 counted answers, not mastered
    Stuck --> Learning: new method
    Mastered --> Refresh: re-check due
    Mastered --> Learning: three wrong in a row
    Refresh --> Mastered: recall correct
    Refresh --> Learning: recall wrong
```

This is the mastery spec's lifecycle with one addition: three wrong answers in a row (an estimate under 0.40) overturn mastery without waiting for the re-check. What each state means for us:

| State | How a topic gets there | What the roadmap does |
| --- | --- | --- |
| Unknown | No evidence | Every module stays |
| Provisional | Three correct of three in the skill check; or a later topic passed it (inferred); or a course grade of B or better. It lasts until the first wrong counted answer | The first module is skipped, while a later module of the topic stays in the plan to confirm it. A topic with one needed module keeps it |
| Learning | A counted answer, mastery rule not yet passed | Every module stays. An estimate under 0.40 after three answers puts a prerequisite review in front |
| Mastered | Estimate 0.95 or above (0.98 for the 12 gateway topics that three or more topics depend on), last three counted answers correct, three or more answers | Modules up to level 2 are skipped. Level-3 modules are skipped once a hands-on task on the topic passes at its first full submit; where the bank has none, an estimate of 0.98 does it |
| Stuck | 10 counted answers without mastery | The plan does not change. My Growth names the topic and the reason, and opening a worked example counts as a new way in. A change of resource and the mentor suggestion are not built |
| Needs refresh | 7, 14 or 28 days since the last successful check | One new question is added to the weekly check. Nothing returns to the plan unless it is answered wrong; then the topic is Learning again and one review of its last finished module is added |

Model values, all from the handoff except the guess rate: start 0.20 (0.45 after a strong grade), slip 0.10, learn 0.10, guess 0.25 for MCQs and 0.05 for hands-on tasks and written answers. Every state shows its reason on My Growth, for example "Mastered on 12 Nov: the last three answers were correct, estimate 0.99".

How it meets the engine. Every answer is saved in `attempts`. `api/answers.py` works out on read which ones count, so the rule can change without touching old rows, and the bridge (`api/engine.py`) passes one `answer` event per counted answer in place of one score per sitting. `roadmap/evidence.py` is the model. `roadmap/state.py` runs it and gives each topic a level as before (2 when Mastered, 3 with the hands-on pass) plus the set of topics whose first module is covered. `build.py`, `replan.py` and `verify.py` each gained one check for that set and are otherwise untouched. Mastery is derived on read, never stored.

### 3. Skill mastery

A skill is mastered when all four hold. Each uses a smoothed rate `(1 + correct) ÷ (2 + attempts)`, and no attempts means UNKNOWN.

| Rule | Bar |
| --- | --- |
| Coverage | Every topic the goal needs in the skill is Mastered |
| No prerequisite gap | No prerequisite topic of the skill is Unknown or Learning |
| Retention | Re-check answers given 7 or more days after mastery: 3 of 3, or 4 of 5 (three or more, smoothed rate 0.70) |
| Transfer | Hands-on tasks in the skill, at the first full submit: 3 of 4 passed (three or more, smoothed rate 0.65). For a skill with no hands-on tasks, a timed quiz across its topics at 70%: ten new questions in 12 minutes |

A skill drops to "needs refresh" when any of its topics does.

### 4. Ready for the goal

The student is ready when the gap is SMALL (under 0.20), no skill is UNKNOWN, every must-have skill has passed skill mastery, the plan passes the academic rules, and the goal's own bar is met:

| Goal | Evidence | Bar |
| --- | --- | --- |
| Entry-level SDE | Timed coding mocks (three new bank tasks, hidden tests, 60 minutes); mock-interview sets (three written answers, 45 minutes) | Two mocks with 2 of 3 tasks passing every hidden test; two interview sets at 3 of 4 on the rubric |
| Backend SDE | The same, plus a timed SQL set (three tasks, 45 minutes) | The same, plus 70% on the SQL set. The bank had one SQL task; it now has five, so a set can be built |
| Chemical core trainee | Timed mixed sets on the must-have skills (12 new questions, 15 minutes); DWSIM tasks | 70% on two timed sets; two DWSIM tasks passed at the first full submit |

A set uses only questions the student has never met, and its clock cannot be paused. A grade is never goal evidence. A missing item is shown as "evidence missing", never as "skill absent". My Growth shows per skill the modules completed, the topics mastered and the four rules, and for the goal each check as passed, not yet or evidence missing. The bars are in `api/sets.py`, not in `goals.json`, so no seed data changed.

### 5. The skill check

- **Where it starts.** For each skill, the topics the goal needs, in teaching order. "Not explored", "Just starting" and "With a guide" start at the first topic; "On my own" at the middle one; "Can teach others" at the last. A skill left at "Not sure" uses the overall level the same way.
- **How it moves.** Up to three questions per topic. Three correct is a pass; the first wrong answer that takes the estimate under 0.40 ends the topic. A pass moves halfway toward the last topic, a miss halfway back toward the first. The skills take turns, most necessary first, so 24 questions reach as many skills as possible.
- **What a pass means.** The topic is Provisional, and so is what comes before it (marked "inferred"): the topics it builds on, and the earlier topics of the same skill that are not harder. Topics after a miss stay untested and stay in the plan.
- **Which question.** A shuffle seeded per student, over the questions the student has never met: the same student gets the same order, two students get different questions, and another round never repeats one.
- **How long.** Still 24 questions at most (three topics for a must-have skill, two for a should-have, one for a could-have). A quick answer is replaced by another question, three times at most per topic.
- **Afterwards.** The results screen shows, per skill, what the student said, where the check started and why, what it found, and what the plan does about it. A skipped check stays on Home until it is taken, and another round can be taken any time (`/skill-check`).

### 6. The decision path

The strategy's eight steps, with what exists:

```mermaid
flowchart LR
    A[1 Interpret the request] --> B[2 Update the profile]
    B --> C[3 Hard rules]
    C --> D[4 Score and rank]
    D --> E[5 Build the plan]
    E --> F{6 Feasible?}
    F -- yes --> G[7 Preview with reasons]
    F -- no --> H[Not possible: the rule that fails and the best valid option]
    G --> I{8 Accepted?}
    I -- accept --> J[Apply the exact preview]
    I -- edit or reject --> K[Keep it as a locked constraint]
    K --> E
```

| Step | Now |
| --- | --- |
| 1 Interpret | Works: the chat model picks a tool; a vague request gets one clarifying question |
| 2 Update the profile | Works, on the evidence rules above |
| 3 Hard rules | Works for time, breaks and prerequisites. Credit rules are empty |
| 4 Score and rank | Partly: study order follows necessity. Options such as electives are not ranked by goal fit and workload |
| 5 Build | Works: deterministic engine, exact solver for compress |
| 6 Feasible | Works |
| 7 Preview with reasons | Works |
| 8 Accept | Works: the exact preview is applied, checked by its hash |
| Edit or reject | Missing: nothing is locked, so the same change returns |

## Build order

Size: S is under a day, M is one to two days, L is three or more. Steps 1 to 4 are done; 5 and 6 are mostly open.

### 1. Stop the wrong behaviour

| Change | Size | Status |
| --- | --- | --- |
| A module check completes its module and nothing more | S | Done. The check's answers are counted like any others; nothing else is skipped by a pass |
| Put levels back in `policy.json` (B and above 2, B- to D 1; B- was 2 until 5 Dec 2026) | S | Done, with the sign-off. The numbers now mean how strong a pass is |
| Stop sending planned minutes as time spent | S | Done. Nothing is sent, so pace stays 1.00 |
| "I'm not sure yet" always counts | S | Done |

### 2. One mastery model

| Change | Size | Status |
| --- | --- | --- |
| Mark each answer as counted or not (first attempt, not rushed, not a worked example) | S | Done, worked out on read in `api/answers.py`. The student is told when an answer was practice only, and why |
| One BKT per topic over counted answers, with the chosen values; the six states derived on read | M | Done: `api/roadmap/evidence.py` |
| `roadmap/state.py` reads topic states in place of score thresholds; Provisional covers the first module | M | Done, with the verifier checking the same rule independently |
| My Growth shows the state and its reason line | S | Done |
| The spec's gate cases as unit tests | S | Done: CCC, CCCC, WCC, CCCW, CCCCW, a rushed answer, a repeated question, a student with no events, the same input twice |

### 3. The adaptive skill check

| Change | Size | Status |
| --- | --- | --- |
| Starting topic from the rating; move by halves; stop on the estimate | M | Done |
| Seeded shuffle per student | S | Done |
| New results screen; the check offered from Home | M | Done. Questions with a table or code now render properly too |

### 4. Skill and goal level

| Change | Size | Status |
| --- | --- | --- |
| Re-checks at 7, 14 and 28 days inside the weekly check; a miss returns the topic to Learning and adds one review | M | Done |
| Skill mastery from the four rules | M | Done |
| Timed sets and mocks built from existing bank tasks; a readiness list per goal; My Growth | L | Done. The list is in `api/sets.py`, not `goals.json` |
| Written answers graded three times | S | Done |
| Add the FreeCAD and OpenFOAM skills to the chemical goal; write SQL tasks | S and data | Done, with the sign-off. The ten new modules are drafts and need a teacher's review like the rest of the seed |

### 5. Use what the student told us

| Change | Size | Status |
| --- | --- | --- |
| Add formats, practice style, notes and "avoid" to the chat's learner state, and write them to the buddy's memory when onboarding ends | S | Half done. They are in the buddy's context for every message; they are not written to its long-term memory |
| Practice style drives practice: session length sets the number of questions, feedback when the explanation appears, "on a mistake" a worked example | M | Session length is done. Feedback timing and "on a mistake" are open |
| Attach one to three resources to each module (institute notes, NPTEL, MIT OpenCourseWare), each tagged with its format, ordered by the student's formats | L, mostly data | Open |
| An open profile: each fact with its source and a "this is wrong" button; the confidence-against-results figure | M | Open. The results screen shows what the student said beside what the check found |
| Student constraints from the brief (a credit cap, "not in the same semester"), checked by the verifier. Fill the institute credit limit in `rules.json` | M | Open |

### 6. Adapt without being asked

| Change | Size | Status |
| --- | --- | --- |
| Rebuild after every counted sitting and at mid-sem and end-sem. If anything other than dates changes, raise the preview on Home and as a message from the buddy | M | Open. Home's preview now lists what changes and why |
| The stuck rule: a change of method after 10 counted answers without mastery | M | Done. A worked example counts as a new method; after two without gain come a different resource, a study circle and a mentor (`api/stuck.py`) |
| Interest versus evidence: when a must-have skill is still a LARGE gap after its bridge and re-test, open the goal conversation: keep the goal on a longer timeline, or one of two other goals with their own computed gaps. The student decides | L | Open |
| Overrides become locked constraints. A rejection asks why. "Not this module" or "not this course" is locked out, the plan is repaired around it, and the buddy states which goal skill is now uncovered. One item can be swapped inside a preview | L | Open |
| Rank electives and minors by goal fit and workload, citing course codes, once real data replace the placeholders | M, after data | Open |

### Later, when data exists

Error tags on wrong options (for misconception and repeated-error rules); hints and the hint-dependency rule; question templates and generated variants, each with an answer key checked by solving it independently; guess and slip rates fitted per question from real answers; real time spent per module, for pace; a reviewer role for projects and disputed written answers; two goals at once; goals for higher studies, UPSC and startup.

## How we will know it works

| Check | Target | Now |
| --- | --- | --- |
| False mastery, in `rules_sim.py` and then on 100 simulated students with a hidden true state | 5% or less | 2.7% in `rules_sim.py`. The 100-student run is not done |
| Answers given after the student truly knows the topic | Median 4 or fewer | 4 in `rules_sim.py` |
| LLM grader against 30 answers graded by the team | Within 1 rubric point on 90% | Not done. The three gradings are compared with each other, not yet with people |
| Practice length by branch and year | No group needs 25% more answers than another | Not done: needs real students |
| The same input twice | Identical decisions | Passes (`test_evidence.py`): the same events in any order give the same state and the same roadmap fingerprint |
| Skill check | Three ratings give three different starting topics; two students get different questions; a pass skips one module, not a topic | Passes (`test_counting.py`, `test_evidence.py`, and a run against the API) |
| Plan checklist on every profile | The verifier passes, every course code exists, nothing Mastered is assigned, every goal skill has a plan node or a stated reason. The seed has 6 students; the brief asks for 50 to 100 | The verifier passes on all three goals with mixed evidence, in full and compress mode. Still 6 seeded students |
| The strategy's five conflict cases | Interest vs evidence, self-report vs assessment, request vs rule, a rejected elective, and one persona after a strong and a weak mid-semester quiz, with the two plans side by side | Self-report vs assessment and request vs rule can be shown. The other three are not built |
| Explanations | On 30 sampled recommendations, each "why" names real evidence from the profile and offers an undo | Not done. Every skipped or returned module now carries the topic's reason line |
