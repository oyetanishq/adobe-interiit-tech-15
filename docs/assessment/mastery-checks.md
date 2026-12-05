# Mastery checks: testing what a student can really do

Status: **built** (3 Dec 2026), phases 1–6 of section 6, except the optional "MCQ plus why" (§2.6). Section 9
lists what was built, where, and where it differs from the plan; the sections before it are the plan as written.
`docs/architecture/how-it-works.html`, section 2, still describes the quiz this replaced.

This document is written for an engineer who is new to the project. It explains the problem, the idea
behind each part of the fix, and the exact changes, with worked examples. No background in education
research is assumed.

---

## 0. Words used in this document

| Word | Meaning here |
|---|---|
| **Topic** | One small thing to learn, such as "binary search" or "rep invariants". 150 of them have questions. |
| **Mastery** | Our belief that the student really knows a topic. When a topic is *mastered*, the roadmap stops planning study for it. |
| **Item** | One question or task from the question bank (`data/knowledge_base/questions`). |
| **MCQ** | A multiple-choice question: pick one of four options. |
| **Written item** | The student writes 150–300 words. It comes with a **marking guide**: a list of *checks*, each worth one point ("names both design options", "links the choice to the 15 m height limit"). |
| **Practical** (hands-on task) | The student writes code, a SQL query, a notebook or an engineering model. Our **grader** service runs it in a sandbox against hidden tests and returns a percentage. |
| **Evidence** | An answer we trust enough to change the student's mastery. Only the first try at an item counts, and not a guess made in under two seconds (`api/answers.py`). |
| **Estimate** (p) | A number from 0 to 1: our current probability that the student knows the topic. |
| **BKT** | Bayesian knowledge tracing: the small formula that moves the estimate after each answer (section 2.3). |
| **Level** | Every item has a level from 1 (basic) to 3 (hard). |
| **Cognitive action** | What kind of thinking the item needs, from easy to hard: remember, understand, apply, analyse, evaluate, create. This list is called Bloom's taxonomy. |

---

## 1. The problem, in plain words

### 1.1 What we have

We already own three graders:

| Grader | How it marks | Code |
|---|---|---|
| **MCQ** | Compares the chosen option with the right one. | `api/bank.py: grade_mcq` |
| **Written** | The language model goes through the marking guide and, for each check, says "found" or "not found". For each "found" it must copy the exact words from the student's answer. Our code then makes sure those words really are in the answer and counts the points. **The model never gives the score itself.** | `api/llm.py: grade_written`, `score_checks` |
| **Practical** | Runs the student's code in a locked-down sandbox with no network, against hidden tests, and marks it with a fixed rubric. | `apps/grader`, called from `api/grader.py` |

The bank has 4,132 items: 2,720 MCQs, 679 written items and 733 practicals (5 Dec 2026). 135 of the 150 topics with
questions have all three kinds; all 83 AI-ML topics do.

### 1.2 What goes wrong

**Problem 1: the daily path only ever asks MCQs.** Everything the dashboard sends a student to is an MCQ
quiz: the daily "check" task, the weekly check, re-checks, module checks and the "3-question check". The
written and practical graders are only used when a student goes looking for them in Practice.

**Problem 2: mastery is too easy to get.** Here is the estimate after each right answer, starting from a
topic the student has never touched (p = 0.20). This is today's formula, with a 25% chance of guessing an MCQ
right:

| Right MCQs in a row | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Estimate | 0.53 | 0.82 | 0.948 | **0.987, mastered** |

The bar is 0.95. So **four right answers master a topic**, and those four can all be level-1 "remember"
questions such as "what is a rep invariant for?". Being able to recognise a definition is not the same as
being able to use it. A student can look mastered without ever having written a line about the topic.

**Problem 3: questions are not chosen by difficulty.** A quiz takes questions in this order: ones the
student has not seen, then ones they got wrong before, then by **question id**, which is alphabetical. The
level and the cognitive action are stored but never used. A strong student wastes time on easy items, and
a beginner can meet a level-3 item first.

**Problem 4: partial marks are thrown away.** A written answer or a practical counts as "right" from 70%. A
written answer that earns 65% is treated exactly like a blank page: a plain "wrong".

**Problem 5: we cannot tell a lucky guess from a misunderstanding.** A student who guessed right and one who
knew the answer look the same. So do a student who slipped and one who firmly believes something false.

**Problem 6: hands-on work is required but never scheduled.** A skill only counts as mastered when
hands-on tasks have been passed (the "transfer" rule in `api/mastery.py`), but nothing in the daily plan
asks for one, so most students can never meet that rule.

---

## 2. The fix, part by part

### 2.0 The whole picture

Before the details, here is how the pieces connect. Grey boxes already exist; red ones are new.

```mermaid
flowchart LR
  classDef old fill:#f4f6f9,stroke:#8a8f99,color:#10131a
  classDef new fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef llm fill:#edf3f9,stroke:#0b4f8a,color:#10131a

  subgraph WEB["Browser"]
    UI["Check page<br/>MCQ · confidence · why · editor"]:::new
  end

  subgraph API["API · FastAPI"]
    direction TB
    CK["checks.py<br/>ladder · budget · seeded pick"]:::new
    DF["difficulty.py<br/>b per item, Elo daily"]:::new
    BANK["bank.py<br/>4,121 items"]:::old
    G1["grade_mcq<br/>option match"]:::old
    G2["grade_written → score_checks<br/>quotes verified, points counted"]:::old
    CNT["answers.py<br/>counts? first try · not rushed · not pasted"]:::old
    BKT["evidence.py<br/>soft BKT · guess/slip per item<br/>produce rule"]:::new
    MAS["mastery.py<br/>topic · skill · goal"]:::old
    PLAN["Roadmap planner<br/>books 'prove it'"]:::old
  end

  subgraph SVC["Services"]
    GR["Grader + sandbox<br/>hidden tests → %"]:::old
    LLM(["Model via LiteLLM<br/>ticks checks only"]):::llm
    PG[("Postgres<br/>checks · attempts · item_difficulty")]:::old
  end

  UI -- "start / answer / submit" --> CK
  CK -- "which items exist" --> BANK
  CK -- "how hard is each" --> DF
  CK -- MCQ --> G1
  CK -- "written or why" --> G2 <--> LLM
  CK -- practical --> GR
  G1 & G2 & GR -- "score s in 0..1" --> CNT
  CNT -- "counted answers" --> BKT --> MAS --> PLAN
  MAS -- "estimate p" --> CK
  CNT <--> PG
  DF <--> PG
```

Read it left to right: the check page asks `checks.py` for the next item; `checks.py` uses the bank and the
difficulty numbers to choose one; the right grader marks the answer and returns a score s between 0 and 1;
the counting rules decide whether it is evidence; BKT moves the estimate; mastery and the roadmap react; and
the new estimate goes back to `checks.py` to choose the next item.

### 2.1 A "check" replaces the quiz

Think of a driving test. Theory questions come first. If you pass them, you drive with the examiner. You
don't get a licence for the theory alone.

A **check** works the same way, as a ladder with three rungs:

```
 Rung 1  RECOGNISE   an MCQ, at the student's level            about 1 min each   marked by code
 Rung 2  EXPLAIN     a written item (or an MCQ plus "why")     4–6 min            model ticks checks, code counts
 Rung 3  DO          a practical: code, SQL, notebook, CAD     10–30 min          the grader's hidden tests
```

How a check runs:

1. Start on rung 1.
2. If the student answers well at this level, **climb** to the next rung.
3. If they clearly struggle (the estimate drops under 0.40), **stop early**. More questions won't help.
   Give them something to study instead.
4. Skip a rung that has no item the student hasn't seen inside the band; never repeat one as evidence. Rung 3
   is the exception: a practical may be retried (below). The proof the topic needs then comes from rung 3 or
   from a later module of the topic, which has its own written items. 15 of the 150 topics with questions lack
   a kind altogether and skip that rung; none of them is in AI-ML.

The same steps as a flow. The numbers are the starting values; they can be tuned.

```mermaid
flowchart TD
  S(["Start a check<br/>topic, budget in minutes, seed"]) --> R1["Rung 1 · RECOGNISE<br/>pick an MCQ with P(right) closest to 0.7"]
  R1 --> A1["Student answers<br/>s = 1 or 0"]
  A1 --> U1["Update the estimate<br/>p ← BKT(p, s, guess, slip)"]
  U1 --> D1{"p < 0.40<br/>after 2+ answers?"}
  D1 -- yes --> STOP["Stop early<br/>book a review of the prerequisite"]
  D1 -- no --> D2{"Last 2 right<br/>and p ≥ 0.60?"}
  D2 -- "no, time left" --> R1
  D2 -- yes --> R2["Rung 2 · EXPLAIN<br/>written item, or MCQ + why"]
  R2 --> A2["Model ticks checks with quotes<br/>code counts: s = points / out_of"]
  A2 --> U2["p ← BKT(p, s, 0.05, 0.10)"]
  U2 --> D3{"Budget reaches rung 3?<br/>(prove it: 25-40 min)"}
  D3 -- yes --> R3["Rung 3 · DO<br/>practical in the sandbox"]
  R3 --> A3["Grader: s = rubric % / 100<br/>arrives a minute or two later"]
  A3 --> U3["p ← BKT(p, s, 0.03, 0.10)"]
  D3 -- no --> END
  U3 --> END{"Mastered?<br/>p ≥ 0.95 · last 3 right · 3+ answers<br/>· a written s ≥ 0.50 or practical s ≥ 0.70"}
  END -- yes --> M(["Topic mastered<br/>re-check in 7 days"])
  END -- no --> K(["Keep learning<br/>the plan keeps its modules"])
  D2 -- "no, time is up" --> K
```

A check is sized by **minutes**, not by a count of questions, so it fits the plan:

| Check | Time | Rungs it reaches |
|---|---|---|
| Daily task | ~10 min | 1–2 |
| Weekly check | ~15 min across the week's topics | 1–2 |
| Re-check (7, 14 or 28 days after mastery) | ~5 min | one rung-2 item: remember *and* explain, a week later |
| "Prove it" (new; booked when the estimate reaches 0.85) | 25–40 min | 3 |

A practical takes the grader a minute or two. The check ends with "Submitted, grading…", and the result
arrives later, as practice submissions already do today (`resolve_attempt`).

**Retrying a practical.** Only first attempts count for MCQs and written items, because there are enough
of them to always ask a new one. Practicals are too few for that: many AI-ML modules have a single task at or
below their band (78 of 331), so a student who fails "prove it" would never get another chance. So a
practical is the one kind whose retry counts: a new submission of the same task, **at least a day after the
last one**, updates the estimate like a first attempt, **up to 3 counted attempts per task**. Hidden tests
stay hidden, so a retry still has to solve the task, not repeat an answer. Once a task's counted attempts are
used up and the band has no other task, rung 3 is skipped.

### 2.2 Question levels: which questions a module may ask (built, 3 Dec 2026)

**Two different "levels".** It is easy to mix them up:

| | Values | What it means | Example |
|---|---|---|---|
| **Module level** | 1–4 | How deep the *whole topic* sits in the domain. Every module of a topic has the same level. | All 18 modules of Convex optimization are level 3; all 6 of Probability basics are level 1. |
| **Question level** | 1–3 | How hard a question is *inside* its topic: 1 foundation, 2 application, 3 transfer. | "What is a convex set?" is level 1; "Is strong duality guaranteed here?" is level 3. |

So the module's level can't pick question levels: level-1 topics (pandas) would never use their harder
questions, and level-3 topics would ask their hardest question in module 1. Instead, the module's
**position** in its topic picks the levels it may ask:

```
lo = floor(3 × position / modules) + 1          position counts from 0
hi = ceil(3 × (position + 1) / modules)
```

| Modules in the topic | Bands, module by module |
|---|---|
| 1 | built 3 Dec 2026 |
| 2 | built 3 Dec 2026 |
| 3 | built 3 Dec 2026 |
| 6 | built 3 Dec 2026 |

```mermaid
flowchart LR
  Q(["A quiz starts"]) --> M{"A module check?"}
  M -- yes --> B1["Band from the module's<br/>position in its topic"]
  M -- "no: topic quiz, weekly check" --> C["The first module of the topic<br/>the student hasn't finished"] --> B1
  C -- "all finished" --> B2["Any level, 1-3"]
  M -- "re-check" --> B3["Level 3 first"]
  B1 & B2 & B3 --> P["Pick: new questions in the band, levels in turn<br/>(its own module's questions first)<br/>→ new ones a level lower → practice repeats"]
  P --> O(["Asked easiest first"])
```

Rules the picker (`api/question_levels.py`) keeps:

- **Nothing above the band is ever asked.** When the band runs out of new questions, lower levels fill in. If
  even those run out, the quiz is shorter, never harder.
- **New questions first**, because only a first attempt counts. Repeats come last, ones answered wrong first.
- **A question written for this module comes first** (its `module_id`). New questions get one only when the
  module's title names a concept ("Lecture 4: Conditional Probability"); "Lecture 7" gets none.
- **Seeded:** the same student, topic, module and length get the same questions; two students get different
  ones. The quiz is asked easiest first.

**The question budget.** Only first attempts count, so every check uses up questions. Over one topic a student
needs about 3 (skill check) + 9–15 (module checks) + 2 (weekly) + 3 (re-checks) = **17–23 MCQs**, but a
topic has about 12 (4 per level). The target is **8 per level per topic**, written from the topic's name,
description and module titles (`apps/api/scripts/append_questions.py`). AI-ML is done
(3 Dec 2026): all 83 topics have 8 MCQs per level (eigendecomposition level 3 has 7) (1,082 new questions, 485 tagged to a module). Each was answered
blind by a second agent without the key; disagreements were fixed or dropped. Other domains follow.

Rung 3 needs a hands-on task at the topic's level. AI-ML now has one at every level of all 83 topics (3 Dec 2026: 120 new code and notebook tasks, `apps/api/scripts/append_practicals.py`). Each was written from the topic's name and description, its reference solution scores 100 in the grader, and a second agent solved it from the statement alone and also scored 100. The shared SQL topic (`core_data.sql_querying`) has 6 per level since 5 Dec 2026: chapters of two SQL story cases, each a real query graded on sample and hidden data (docs/assessment/sql-game/sql-story-questions.md).

Rung 2 needs a written item in the band. AI-ML has one for every module, at the top of its band, and three level-3 re-check items per topic (3 Dec 2026: 485 new, 589 in all, `apps/api/scripts/append_written.py`). A second agent marked each item's example answers blind and every disagreement was fixed. Lower levels in topics with few modules still have none (47 topic-levels): there rung 2 is skipped, and the proof comes from a practical or from the next module's written item (§2.1, step 4).

### 2.3 Choosing the next question inside the band

We want each question to be **just hard enough**. A question the student will surely get right teaches us
nothing; neither does one they will surely get wrong. We aim for questions they get right about 70% of the
time. That still tells us a lot and doesn't discourage them.

To do that, every item needs a **difficulty** number, written **b**:

- **To start**, b comes from what the bank already says. Level 1, 2 and 3 become b = −1, 0 and +1. Then
  "remember" or "understand" makes it 0.25 easier, and "analyse", "evaluate" or "create" makes it 0.25
  harder.
- **Later**, once an item has at least 30 first answers, a daily update works out its real difficulty from how
  students actually did. It uses an Elo rating, the same idea as chess ratings: a student "beating" an item
  makes the item look easier, and losing makes it look harder. The result is saved with a version number, so
  an old check can be repeated exactly.

To pick the next item:

1. Only items the student has never seen. A repeat doesn't count as evidence.
2. Only items that test an objective this check hasn't covered yet, so two questions don't test the same
   thing.
3. Of those, the item whose difficulty gives the closest to a 70% chance for this student.
4. Ties are broken by a shuffle seeded on (student, topic, check id).

**The formulas.** We put the student and the item on the same scale. The student's ability θ (theta) comes
from the estimate p; the item's difficulty is b. The bigger θ − b, the more likely a right answer:

```
ability of the student        θ = ln( p / (1 − p) )                 p = 0.50 → θ = 0;  p = 0.20 → θ = −1.39
chance of a right answer      P(right) = g + (1 − g) · 1 / (1 + e^−(θ − b))
                              g = the item's guess chance (an MCQ can be right by luck, so P never drops below g)
pick                          the unseen item with | P(right) − 0.70 | smallest

difficulty update (daily)     b ← b − K · (result − P(right))        K = 0.10, result = 1 right, 0 wrong
```

Example of the update: an item with b = 0 is answered right by a student with p = 0.60 (θ = 0.41, so
P(right) = 0.60 without guessing). The item was easier than we thought, so b moves to 0 − 0.10 × (1 − 0.60)
= **−0.04**. Over hundreds of answers, b settles on the item's real difficulty.

```mermaid
flowchart LR
  P["Estimate p<br/>from BKT"] --> TH["θ = ln(p / (1−p))"]
  SEED["Seed level + cognitive action<br/>b = −1, 0, +1 ± 0.25"] --> B["Difficulty b"]
  ELO["Daily Elo<br/>b ← b − K·(result − P)"] -. "after 30 answers" .-> B
  TH & B --> PR["P(right) = g + (1−g)·σ(θ − b)"]
  PR --> PICK["Unseen · new objective ·<br/>closest to 0.70 · seeded tie-break"]
  PICK --> ITEM(["Next item"])
```

**Why seeded?** The problem statement asks for repeatable results: the same inputs must give the same check.
A seeded shuffle looks random, but the same seed always gives the same order. Two different students still
get different questions.

### 2.4 Weighing each answer properly

**How BKT works today.** The estimate p is our belief that the student knows the topic. After each answer we
update it in two steps:

1. Ask: "if they knew it, how likely was this answer? And if they didn't?" Two numbers matter:
   - **guess**: the chance of a right answer *without* knowing. 0.25 on a four-option MCQ.
   - **slip**: the chance of a wrong answer *despite* knowing (a typo, misreading). 0.10.
   Bayes' rule then turns the old p into a new one.
2. Add a small bump (**learn**, 0.10) for the practice itself.

Today every MCQ uses the same guess and slip. We change that so each kind of item uses its own:

| Item | guess | slip | Why |
|---|---|---|---|
| MCQ, level 1 or "remember" | 0.30 | 0.08 | Recognising is easy to fake. Ruling out one silly option gets a third. |
| MCQ, level 2 | 0.25 | 0.10 | Today's values |
| MCQ, level 3 or "evaluate"/"create" | 0.20 | 0.12 | Options are closer together; slips are more common. |
| MCQ plus "why" (both right) | 0.08 | 0.10 | A right reason is hard to guess. |
| Written | 0.05 | 0.10 | You can't guess 300 words that tick the checks. |
| Practical | 0.03 | 0.10 | Hidden tests almost never pass by luck. |

**Partial credit.** Today a score is turned into right (≥ 0.70) or wrong before BKT sees it. Instead we give
BKT the score s itself, between 0 and 1:

```
how likely this score is, if they know it:   Y = s·(1 − slip) + (1 − s)·slip
how likely this score is, if they don't:     N = s·guess      + (1 − s)·(1 − guess)

belief after seeing the answer (Bayes):      q  = p·Y / ( p·Y + (1 − p)·N )
plus the practice bump:                      p′ = q + (1 − q)·learn          learn = 0.10
```

```mermaid
flowchart LR
  IN["Old estimate p<br/>score s · guess g · slip sl"] --> Y["If they know it<br/>Y = s(1−sl) + (1−s)sl"]
  IN --> N["If they don't<br/>N = s·g + (1−s)(1−g)"]
  Y & N --> Q["Bayes<br/>q = pY / (pY + (1−p)N)"]
  Q --> L["Practice bump<br/>p′ = q + (1−q)·0.10"]
  L --> OUT(["New estimate p′"])
```

You don't need the maths to see what it does:

- s = 1 gives exactly today's "right" update, and s = 0 exactly today's "wrong". **So MCQs behave exactly
  as before.**
- In between, the estimate moves in proportion. Example: a student at p = 0.50 writes an answer that earns
  0.65. Today that is "wrong" and the estimate falls to **0.19**. With partial credit it rises to **0.67**,
  which is fair: they got most of it.

**The "produce" rule. This is the most important change.** Different guess numbers alone do not fix
problem 2: four right level-1 MCQs still reach 0.976 under the new numbers. So we add one rule:

> A topic can only become **mastered** when, on top of today's rules (estimate ≥ 0.95, last three answers
> right, at least three answers), at least one **written** answer on it scored 0.50 or more, or a **practical** 0.70 or more (built 3 Dec 2026: the written mark was 0.70 in the plan),
> if the bank has one for that topic.

A topic with no written or practical items keeps today's rule. That's none today, but an admin could add one.
This rule is what makes "mastered" mean "can explain it or do it", not "recognised the definition".

### 2.5 "How sure are you?"

After each MCQ, three optional buttons: **Guessing**, **Fairly sure**, **Certain**. One tap. Code marks it,
not the model:

| Answer | Confidence | What we do |
|---|---|---|
| Wrong | Certain | **Misconception.** They firmly believe something false, which is worse than not knowing. Flag the topic on the Mastery page, tell the buddy, and start the next check with an "explain" item on the same objective. |
| Right | Guessing | Count it, but weakly: treat the guess chance as 0.5 for this answer. |
| anything | not given | No change from today. |

Over time we can show each student how often their "Certain" was right. That measures how well they judge
their own knowledge, which is a real difference between a beginner and a strong student.

### 2.6 An MCQ plus "why"

Outside AI-ML few items are written ones (AI-ML has one per module), but every MCQ already has an `explanation` in the bank. So:

1. **When the question bank is built, not while the app is running**, the question generator turns each
   explanation into one or two marking-guide checks. It uses the same format as the written items.
2. In a check, the student picks an option **and** writes a line or two on why.
3. The existing written grader ticks those checks, with its exact-quote rule. Code counts.
4. Right option, right reason: s = 1. Right option, wrong reason: s = 0.5. Wrong option: s = 0.

This would turn recognition questions into "explain" questions without new grading code. It is optional: AI-ML
does not need it, but it is rung 2 for topics in other domains that have no written item.

### 2.7 Catching cheating, cheaply

Today we already ignore repeats, answers under two seconds, and items the student saw as a worked example.
We add two more, both decided by code:

- **Pasted written answers.** More than 80% of the answer pasted within five seconds of opening the item, or
  steady typing faster than about 15 characters a second. We keep the answer and show the feedback, but it
  doesn't count. The student is told why, the same way as for a rushed MCQ.
- **Suspicious practicals.** A level-3 task fully passed on the first submit, with no test runs in the editor
  first. It counts, but is marked "unverified" and followed by an "explain" question about it.

We never block a student. We only decide what counts, as we do today.

### 2.8 One check, start to finish: a worked example

A student opens today's 10-minute check on a topic they have never been tested on, so p starts at
**0.20**. Every number below comes from the formulas above; you can re-run them in a few lines of Python.

```mermaid
sequenceDiagram
  autonumber
  actor S as Student
  participant C as checks.py
  participant G as Graders
  participant E as evidence.py (BKT)
  participant M as mastery.py

  S->>C: start the daily check (10 min)
  C->>C: p = 0.20 → θ = −1.39, pick the MCQ with P(right) closest to 0.70
  C-->>S: MCQ, level 1 "remember" (b = −1.25, P = 0.63)
  S->>C: right, "Fairly sure"
  C->>G: grade_mcq → s = 1
  G->>E: soft BKT, guess 0.30, slip 0.08
  E-->>C: p = 0.49
  C-->>S: MCQ, level 2 "apply" (b = 0, P = 0.62)
  S->>C: right
  C->>E: s = 1, guess 0.25 → p = 0.80
  C-->>S: MCQ, level 2 "understand" (b = −0.25, P = 0.88)
  S->>C: right
  C->>E: s = 1 → p = 0.94
  Note over C: last 2 right and p ≥ 0.60 → climb to rung 2
  C-->>S: written item, level 3 "evaluate"
  S->>C: 220 words
  C->>G: grade_written: model ticks 3 of 4 checks with quotes, code counts
  G->>E: s = 0.75, guess 0.05, slip 0.10
  E-->>C: p = 0.98
  C->>M: p ≥ 0.95 · last 3 right (0.75 ≥ 0.50) · 4 answers · a written s ≥ 0.50
  M-->>S: Topic mastered · shown by: recognise + explain · re-check in 7 days
```

The same check as a table:

| # | Item | b | P(right) before | Score s | guess / slip | p after |
|---|---|---|---|---|---|---|
| — | start | | | | | 0.20 |
| 1 | MCQ, level 1, remember | −1.25 | 0.63 | 1 | 0.30 / 0.08 | built 3 Dec 2026 |
| 2 | MCQ, level 2, apply | 0 | 0.62 | 1 | 0.25 / 0.10 | built 3 Dec 2026 |
| 3 | MCQ, level 2, understand | −0.25 | 0.88 | 1 | 0.25 / 0.10 | built 3 Dec 2026 |
| 4 | Written, level 3, evaluate | +1.25 | 0.83 | 0.75 (3 of 4 checks) | 0.05 / 0.10 | built 3 Dec 2026 |

Worked line for step 1, so you can follow the formula once by hand:

```
Y  = 1·(1 − 0.08) + 0·0.08          = 0.92
N  = 1·0.30       + 0·(1 − 0.30)    = 0.30
q  = 0.20·0.92 / (0.20·0.92 + 0.80·0.30) = 0.184 / 0.424 = 0.434
p′ = 0.434 + (1 − 0.434)·0.10       = 0.491
```

**What if the written answer is weak?** Say it earns only 1 of 4 checks, so s = 0.25. Without rounding,
p goes from 0.94 to about 0.88. The topic is **not** mastered: the estimate is under 0.95, and no written or
practical answer has passed yet (half marks for a written answer, 0.70 for a practical). Recognising the idea three times did not prove the student can explain
it. The planner keeps the topic's next module and the next check starts on rung 2 again, with a written item
the student hasn't seen. When the band has none left (50 of AI-ML's 331 modules have only one, mostly a big
topic's first module), rung 2 is skipped: the proof comes from a practical, whose retries count, or from the
next module's written item.

**The same student today.** Today's quiz would ask five MCQs in id order and treat them all alike. After
three right answers p = 0.948, and the fourth right MCQ (0.987) masters the topic. The student is never
asked to explain or do anything, so a student who can only recognise definitions gets exactly the same
result as one who can explain them.

```mermaid
flowchart LR
  subgraph TODAY["Today"]
    direction LR
    T1["MCQ ✓<br/>0.53"] --> T2["MCQ ✓<br/>0.82"] --> T3["MCQ ✓<br/>0.948"] --> T4["MCQ ✓<br/>0.987"] --> TM(["Mastered<br/>recognised only"])
  end
  subgraph AFTER["After"]
    direction LR
    A1["MCQ L1 ✓<br/>0.49"] --> A2["MCQ L2 ✓<br/>0.80"] --> A3["MCQ L2 ✓<br/>0.94"] --> A4{"Written"}
    A4 -- "s = 0.75" --> AM(["Mastered<br/>recognise + explain"])
    A4 -- "s = 0.25" --> AK(["Not yet<br/>p ≈ 0.88, explain again"])
  end
```

---

## 3. Can we trust the model's marking?

Written marking is the only place a language model touches a score. Since mastery will now depend on it, we
need to show it is consistent.

1. **What already protects us:**
   - The model runs at temperature 0, its least random setting.
   - It only ticks checks; it never gives a number.
   - Every tick needs a quote our code finds word for word in the answer (ignoring punctuation and fillers such as
     "uh"; a quote shortened with "…" counts only when every piece, of three words or more, is there in order).
   - Our code counts the points.
2. **A test set we already have.** Every marking guide comes with example answers, and for each one we know
   which checks it should earn. A new script, `scripts/eval_written_grader.py`, marks all of them and reports:
   - how often the model agrees with the known ticks. We want 90% or more.
   - the average error in the final score. We want 0.1 or less.

   In CI it runs on recorded model replies, so no network is needed. Anyone can run it against the live
   model.
3. **Mark twice when it matters.** When a written answer decides mastery, so inside a check but not in free
   practice, mark it twice. A point counts only if both runs give it. Any disagreement is logged. It costs one
   extra model call.
4. **No model configured?** Rung 2 is skipped and the check says so; the proof then has to come from a
   practical. The app keeps working without a model.

---

## 4. What changes for the student

| Place | Today | After |
|---|---|---|
| Daily "check" task | 5 MCQs in id order | 5–7 minutes inside the day's own study minutes: 3–4 MCQs in the module's band. The written answer comes once per module, at its end (rung 2) |
| Weekly check | 2 MCQs on each of 4 topics | 15 minutes across the week's topics, rungs 1–2 |
| Re-check | 1 MCQ | 1 explain item |
| Module check | MCQs | a check; the module is ticked only after a rung-2 answer |
| "Prove it" | none | once per topic, not daily: booked by the planner when the estimate reaches 0.85, on a day with room, in place of that topic's last practice session (one practical, 25–40 min). Skipping it leaves the topic at level 2 |
| Skill check at onboarding | adaptive MCQs | **unchanged**, because speed matters there. Its passes stay *provisional* until a check confirms them. |
| Timed sets and mocks | MCQs and tasks | unchanged, but marked with partial credit |
| Mastery page | state and estimate | adds "shown by: recognise / explain / do", misconception flags, and the confidence record |

**Time.** Checks come out of the minutes the student set for the day; they are planned like any other work, so a check never makes the day longer. The length follows the student's session-length setting (5–10, 15–30 or 30+ minutes).

After a check, the result screen shows each rung: what was asked, the score, and for a written answer which
checks were met or missed, quoting the student's own words. The student sees *why* they got the number.

---

## 5. What we change in the code

### 5.1 Database (migration `0037_checks`)

```sql
-- one row per check a student starts
CREATE TABLE checks (
  id          bigserial PRIMARY KEY,
  user_id     int REFERENCES users ON DELETE CASCADE,
  purpose     text NOT NULL,          -- daily | weekly | recheck | checkpoint | prove
  topics      text[] NOT NULL,
  budget_min  int NOT NULL,           -- the time budget in minutes
  seed        bigint NOT NULL,        -- makes the question order repeatable
  state       jsonb NOT NULL,         -- current rung, items asked, practicals waiting for the grader
  status      text NOT NULL,          -- open | grading | done | abandoned
  started_at  timestamp NOT NULL,
  finished_at timestamp
);

-- every answer already lives in `attempts`; it gains three columns
ALTER TABLE attempts
  ADD COLUMN check_id   bigint REFERENCES checks ON DELETE SET NULL,
  ADD COLUMN confidence smallint,     -- 0 guessing, 1 fairly sure, 2 certain; NULL = not asked
  ADD COLUMN reason     text;         -- the "why" line of an MCQ plus why

-- the measured difficulty of each item (section 2.2)
CREATE TABLE item_difficulty (
  question_id text PRIMARY KEY,
  b           real NOT NULL,          -- difficulty
  n           int NOT NULL,           -- answers it is based on
  version     int NOT NULL,
  at          timestamp NOT NULL
);
```

The reset command clears all three, like every other student table.

### 5.2 Backend

| File | What it does |
|---|---|
| `api/checks.py` (new) | The ladder, time budget, seeded choice of item, and the steps of a check: start, answer, submit a practical, finish, resume after a refresh |
| `api/routes/checks.py` (new) | `POST /checks`, `GET /checks/{id}`, `POST /checks/{id}/answer` (MCQ with confidence and reason, or a written answer), `POST /checks/{id}/submit` (a practical) |
| `api/roadmap/evidence.py` | Guess and slip per item, the partial-credit update `bkt_soft(p, s, guess, slip)`, and the "produce" rule in `add_answer` |
| `api/answers.py` | Answer events carry score, level, cognitive action and confidence. A new "pasted" reason. `save_written` takes a context. |
| `api/difficulty.py` (new) | Starting difficulty from the seed, and the daily Elo update |
| `api/routes/dashboard.py`, `api/next_action.py`, the roadmap planner | Link to checks instead of quizzes, and book "prove it" |
| `api/mastery.py` | "Shown by", misconceptions and confidence; the transfer rule can now be met |
| Question generator and `scripts/questions_to_seed.py` | Later, optional (§2.6): "why" checks for MCQs, for domains with few written items |
| `scripts/eval_written_grader.py` (new) | The marking test from section 3 |

### 5.3 Frontend

- `pages/check/`: one page runs every rung. It reuses today's quiz, written-answer and code-editor parts.
- The confidence buttons, the result screen, and "shown by" on the Mastery page.
- `/practice/quiz/...` links keep working and open a check on the same topic.

---

## 6. Order of work

Each phase is useful on its own, so we can stop after any of them.

| Phase | What | Why this order | Size |
|---|---|---|---|
| 0 | **Done:** question levels by module position, seeded picking, `module_id`; AI-ML questions to 8 per level | Stops advanced questions in early modules; no new screens | built |
| 0b | More questions: 8 per level per topic, AI-ML then the other domains | Checks need new questions to count | per domain |
| 1 | Partial credit, guess and slip per item, in **today's** quiz | No new screens. Wastes fewer questions and makes task scores fair at once. | built 3 Dec 2026 |
| 2 | The `checks` table and page with rungs 1–2 on the daily task, weekly check and re-checks, plus the "produce" rule | The main change: written answers join the daily path, and "4 easy MCQs = mastered" ends | built 3 Dec 2026 |
| 3 | Confidence buttons, misconception flags, "shown by" on Mastery | Cheap and very visible: shows how a beginner and a strong student differ | built 3 Dec 2026 |
| 4 | "Prove it" practicals booked by the planner | Hands-on work enters the daily path; the transfer rule can be met | built 3 Dec 2026 |
| 5 | The marking test and marking twice; MCQ plus "why" only for domains that need it | Shows the marking can be trusted before more depends on it | built 3 Dec 2026 ("why" not built: optional) |
| 6 | Difficulty measured from real answers (Elo) | Needs real answers first; the bank's levels work until then | built 3 Dec 2026 |

---

## 7. How we will know it works

- **Simulated students.** We extend `docs/personalisation/rules_sim.py` with three made-up students
  (beginner, intermediate, strong) whose real skill we set ourselves. We run them through the old and new
  checks and count:
  - **false mastery**: how often a topic is marked mastered while the student's real skill is under 0.6.
    Goal: under 5%.
  - **items to mastery** for the strong student. Goal: no more than today. Being stricter shouldn't make good
    students do busywork.
- **Marking test**: the numbers in section 3, run in CI.
- **Repeatability test**: the same student, topic, seed and bank version always give the same questions.
- **Network test**: run checks in Docker with only the model provider reachable, to prove nothing else is
  called.

---

## 8. Still to decide

1. **Should the daily task ever include a practical?** Proposed: no. Only the booked "prove it" task does, so
   the daily task stays under 15 minutes.
2. **What about a topic an admin adds with only MCQs?** Proposed: use MCQ plus "why" where its explanations
   allow, otherwise today's rule with the 0.98 bar.
3. **Should confidence be required?** Proposed: optional. Not answering changes nothing.

All three were built as proposed, except that a topic with only MCQs gets today's rule with the 0.98 bar
(no "MCQ plus why" yet).

---

## 9. As built (3 Dec 2026)

### 9.1 Where it lives

| Part | Files |
|---|---|
| Guess and slip per item, partial credit, the produce rule, confidence, misconceptions, "shown by" | `apps/api/src/api/roadmap/evidence.py` (`guess_slip`, `bkt_soft`, `add_answer`, `TopicState`); `roadmap/state.py` and `engine.py` pass the item's score, level, action and confidence and say which topics need a produced answer (`kb.produce`) or have only MCQs (`kb.mcq_only`) |
| What counts | `apps/api/src/api/answers.py`: practical retries (`practical_retry`: a day apart, 3 counted per task), "pasted" (`pasted`), "unverified" level-3 passes, and the event fields |
| The ladder | `apps/api/src/api/checks.py` (pure: purposes, budgets, picking, climbing, skipping) |
| Routes | `apps/api/src/api/routes/checks.py`: `POST /api/me/checks`, `GET /checks/{id}`, `POST /checks/{id}/answer`, `POST /checks/{id}/submit` (a practical), `POST /checks/{id}/finish` |
| Difficulty | `apps/api/src/api/difficulty.py`; `scripts/refresh_difficulty.py` runs it by hand |
| Marking twice | `apps/api/src/api/llm.py` (`guided_reply`, `agree`, `grade_written_twice`) |
| Marking test | `apps/api/scripts/eval_written_grader.py` (`--live`, `--replay`); its counting is tested in `tests/test_eval_written_grader.py` |
| "Prove it" | `apps/api/src/api/roadmap/build.py` (`prove_tasks`), checked by `roadmap/verify.py` |
| Database | `migrations/versions/0037_checks.py` |
| Pages | `apps/web/src/pages/check/page.tsx` (every rung; `/practice/quiz/<topic>` and `/check/<id>`); the task page takes `?check=`; the weekly panel opens checks; Mastery shows "shown by", misconceptions and the "certain" record |
| Tests | `tests/test_checks.py`, `tests/test_evidence.py` (partial credit, the worked example of §2.8, produce rule, confidence, "prove it" booking) |

### 9.2 Where it differs from the plan

- **Purposes.** A check has a purpose, which sets the rungs it reaches (`checks.py`):

  | Purpose | Opened from | Rungs |
  |---|---|---|
  | `daily` | the Dashboard's 3-question check | 1 only, 3–4 MCQs (§4: the written answer comes once per module) |
  | `checkpoint` | a roadmap module's or added test's `?task=` | 1, then always 2, even when the time is up; the step is ticked only after it (or when the band has no written item) |
  | `weekly` | the weekly panel (`?purpose=weekly`); a topic there only for its re-check becomes `recheck` | 1–2 within its share of 15 minutes |
  | `practice` | Mastery and My Journey | 1–2 within the session length |
  | `recheck` | Mastery's "Re-check", or the weekly panel | one written item at level 3; one level-3 MCQ when none is left |
  | `prove` | a "prove it" roadmap step | 3; rung 2 when the topic has no task to do |

  A topic with an open misconception or an unverified hands-on pass starts a `checkpoint`, `weekly` or
  `practice` check on rung 2.
- **Rung 3 runs on the task page.** The check links to `/practice/q/<id>?check=<id>`; the editor's runs are
  free, and the first full submit is posted to `/checks/{id}/submit`. The check waits in status `grading`
  and looks at the grader again whenever it is opened.
- **Database.** `attempts.signals jsonb` replaces `reason text` (no "MCQ plus why"): how a written answer was
  entered (`paste_share`, `cps`) and how many editor runs came before a practical's submit (`runs`). `checks`
  also has `task_id`, and `practice` is a purpose. `checks` and `attempts` go with Delete profile (their
  foreign keys to users); `item_difficulty` belongs to no student.
- **The Elo update is daily, not nightly.** There is no job runner: the first check started a day after the
  last update recomputes it (from every first answer, from scratch, under a lock), or
  `scripts/refresh_difficulty.py` does it by hand. Until an item has 30 first answers its level and action
  decide its difficulty.
- **"Prove it"** is booked as a roadmap extra task, `prove:<topic>:<n>`, 35 minutes, after the topic's last
  entry, for a goal topic that needs level 3, has a task in the bank, an estimate of 0.85 or more and no
  hands-on pass yet. Done and not passed, it is booked once more, up to three times.
- **Pass marks.** A written answer passes at **half its marks** (3 of 6 checks, 2 of 4), not 0.70: with 6
  checks, 0.70 meant 5 of 6, and marking twice drops any point the runs disagree on. A hands-on task still
  passes at **70%** of its hidden tests (`answers.WRITTEN_PASS`, `PRACTICAL_PASS`). Older written answers are
  judged again from their stored score. Below its pass mark an answer still moves the estimate (partial credit);
  the pass decides the produce rule, the "last three right" run and "shown by". The risk: if written items turn
  out about as easy as the MCQs, a lower mark lets more weak students through (the simulation puts beginners at
  1% with hard written items and noise 0.08, but 30% or more with medium ones), so the live marking test
  should be checked before relying on it.
- **Pasted answers.** The page sends the share of the answer that came from pasting (at any time, not only in
  the first five seconds) and the steady typing speed; over 80% pasted or over 15 characters a second is kept
  as practice.

### 9.3 Results

- **Tests.** The API suite passes with the database (451 tests).
- **Simulated students** (`python3 docs/personalisation/rules_sim.py`, the second table; a made-up answer
  model, so the numbers show the mechanism, not the classroom):

  | Student | Flow | False mastery | Median items | Median minutes |
  |---|---|---|---|---|
  | beginner | today's quiz | 90.7% | 14 | 14 |
  | beginner | check | 1.1% | 22 | 37 |
  | intermediate | today's quiz | 27.4% | 5 | 5 |
  | intermediate | check | 0.3% | 9 | 17 |
  | strong | today's quiz | 0.0% | 4 | 4 |
  | strong | check | 0.0% | 4 | 8 |

  With the written pass mark at half the marks. Both goals of section 7 are met: false mastery under 5%, and the strong student needs no more items than
  today (one of them is a written answer, so 4 more minutes).
- **Not yet run.** The marking test against the live model (`eval_written_grader.py --live`, it needs
  `LLM_MODEL` and makes one call per example answer, two with `--twice`), and the network test of section 7.
