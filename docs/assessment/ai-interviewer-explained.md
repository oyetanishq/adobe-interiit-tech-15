# AI Interviewer, explained: how questions are made and how answers are marked

This is a picture-first guide for an engineer new to the project. It explains how the AI interviewer gets its
questions and how it marks an answer. The full design (modes, tables, order of work) is in
`docs/assessment/ai-interviewer.md`; this guide follows it and adds the "why".

**Built (5 Dec 2026).** The code is in `apps/api/src/api/interview/` (`items.py`, `parse.py`, `plan.py`, `run.py`,
`report.py`) and `apps/web/src/pages/interview-studio/`. The differences from the plan are listed in
`docs/assessment/ai-interviewer.md`, "As built". The three that matter for this guide:

- Lead-ins are written by code from the checked quotes, not by the model.
- There is no LangGraph: a session is a plain status column in Postgres.
- The marker was tested blind on the 101 seed items: it agreed with the authors on 95.2% of checks (target 90%),
  with a mean score error of 0.048 (target 0.1).

Colours used in the diagrams, the same as in `docs/architecture/architecture-diagrams.md`:

- **White**: what the student does
- **Blue (AI)**: the language model. It reads and writes text. It never decides anything.
- **Red (rules)**: our own code. It chooses, checks and counts.
- **Yellow**: a decision
- **Grey**: stored data

---

## 0. The one idea to keep in your head

> **The model reads and writes. Code chooses and counts.**

Why? The competition's organisers said this about mock interviews: *"Simply passing the data to an LLM and
asking it to grade is not acceptable. The method should be consistent and, to a reasonable extent,
deterministic."*

If you asked a model "score this answer out of 10", you could get 6 today and 8 tomorrow for the same answer,
and nobody could say why. So the design splits the work:

```mermaid
flowchart LR
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a

  subgraph M["The model is allowed to"]
    direction TB
    m1["Read a resume or JD into a fixed format"]:::ai
    m2["Write one sentence of context before a question"]:::ai
    m3["Say found or not found for each check, with a quote"]:::ai
    m4["Write 2 or 3 sentences of friendly feedback"]:::ai
  end
  subgraph C["Only code is allowed to"]
    direction TB
    c1["Choose every question and follow-up"]:::ru
    c2["Check that every quote is real"]:::ru
    c3["Count the points"]:::ru
    c4["Decide bands, verdicts and evidence"]:::ru
  end
```

### Words used in this guide

| Word | Meaning |
|---|---|
| **Item** | One question, stored with everything needed to mark it |
| **Marking guide** | The answer rubric: a list of criteria, each with exactly 2 checks |
| **Check** | One small thing a good answer contains, such as "says why that step came first". Worth 1 point. |
| **earns / not_enough** | Each check describes the answer that earns the point and the near miss that doesn't |
| **Examples** | Three answers written with each item (strong, middle and weak), with the checks each one earns. They show the model how strict to be. |
| **Quote** | Words copied exactly from the student's answer, proving that a check was earned |
| **Template** | A question with blanks (**slots**) such as `{project}`, filled in from a resume |
| **Seed** | The JSON files the content lives in, loaded into Postgres at startup |
| **Plan** | The ordered list of questions for one interview, decided by code before it starts |
| **Turn** | One question and its answer |

---

## 1. The big picture: build time and interview time

The most important thing to understand: **questions and rubrics are written before any interview runs**, at
build time. At interview time the system only *chooses* from what exists and *marks* against rubrics that
already exist. No rubric is invented while a student is waiting.

```mermaid
flowchart TB
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a
  classDef db fill:#f1f2f4,stroke:#8a8f99,color:#10131a

  subgraph BUILD["BUILD TIME: offline, once, reviewed by people"]
    direction LR
    b1["Claude drafts items<br/>question + rubric + 3 examples"]:::ai --> b2["append_interview.py<br/>checks the shape"]:::ru --> b3["A second agent marks the<br/>examples without labels"]:::ai --> b4[("Seed files<br/>data/knowledge_base/questions/interview/*.jsonl")]:::db
  end

  subgraph RUN["INTERVIEW TIME: live, for each student"]
    direction LR
    r1["Student picks a mode<br/>and gives input"]:::st --> r2["Code builds the plan<br/>from existing items"]:::ru --> r3["Ask, answer, mark,<br/>maybe one follow-up"]:::ru --> r4["Report<br/>counted by code"]:::ru
  end

  b4 -- "API startup sync" --> DB[("Postgres<br/>interview_items + questions")]:::db
  DB --> r2
```

---

## 2. What one item looks like inside

Every interview question, HR or technical, has the same shape. It is the shape the question bank's written
items already use, so the existing marking code (`llm.guided_reply`, `llm.score_checks`) works on it unchanged.

```mermaid
flowchart TB
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef db fill:#f1f2f4,stroke:#8a8f99,color:#10131a
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a

  I["ITEM hr-chemical-ownership-01<br/>round: behavioural · competency: ownership<br/>track: chemical · level 2 · 180 s"]:::db
  I --> Q["statement_md<br/>Tell me about a time something went wrong<br/>because a step was skipped..."]:::st
  I --> G["marking: the rubric"]:::ru
  I --> F["follow_ups<br/>one question per check, written in advance"]:::st

  G --> C1["Criterion: context"]:::ru
  G --> C2["Criterion: action"]:::ru
  G --> C3["Criterion: result"]:::ru
  G --> EX["examples<br/>strong · middle · weak<br/>+ which checks each earns"]:::db

  C2 --> K1["Check action.first<br/>earns: stopped it, made it safe, told a supervisor<br/>not_enough: jumped straight to finishing the run"]:::ru
  C2 --> K2["Check action.reason<br/>earns: explains why safety came before the schedule<br/>not_enough: lists steps with no reason"]:::ru
```

So this item has 3 criteria × 2 checks = **6 points**. A score is simply *points earned ÷ 6*.

Why two checks per criterion, with an `earns` and a `not_enough` for each? Because "explains the action well"
is vague: two markers would disagree. "Says why that step came first", with the common near miss written out,
is narrow enough that a person and a model mostly agree, and we can measure how often they do (§9).

---

## 3. Where questions come from: three sources

```mermaid
flowchart LR
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef db fill:#f1f2f4,stroke:#8a8f99,color:#10131a

  S1[("1 · Question bank<br/>MCQs · written · practicals<br/>already has rubrics + hidden tests")]:::db
  S2[("2 · Interview seed NEW<br/>HR · pitch · motivation<br/>case · situational")]:::db
  S3[("3 · Templates NEW<br/>questions with slots,<br/>fixed rubric text")]:::db
  P["Planner<br/>code, seeded by session id"]:::ru
  S1 -- "technical rounds" --> P
  S2 -- "HR rounds" --> P
  S3 -- "resume and JD probes" --> P
  R["Resume / JD read by the model,<br/>every value checked by code"]:::ai -- "fills slots" --> S3
  P --> PLAN["The interview plan<br/>6 to 8 turns"]:::ru
```

| Source | Example | Rubric comes from | Marked by |
|---|---|---|---|
| **Question bank** | "Explain why an opt-in beta can't show causation" | Already in the bank | MCQ: answer key. Written: the guided marker. Code: grader with hidden tests. |
| **Interview seed** | "Tell me about a time you disagreed with a teammate" | Written at build time (§4) | The guided marker |
| **Template** | "In **{project}** you used **{tech}**. Why?" | Fixed text with the same slots, filled from the resume (§5) | The guided marker |

---

## 4. How a new question and its rubric are made (build time)

This is the content pipeline. It copies the one that produced the 485 AI-ML written items
(`scripts/append_written.py`), which already works.

```mermaid
flowchart TB
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef dec fill:#fffbe8,stroke:#10131a,color:#10131a
  classDef db fill:#f1f2f4,stroke:#8a8f99,color:#10131a
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a

  A["Pick a cell in the content grid<br/>competency × track<br/>e.g. ethics × finance"]:::st
  A --> B["Claude drafts the item<br/>question · 2-4 criteria · 2 checks each<br/>follow-ups · strong/middle/weak examples"]:::ai
  B --> V["append_interview.py --dry-run"]:::ru
  V --> D1{"Shape OK?<br/>2 checks per criterion<br/>follow-ups name real checks<br/>strong earns all, weak earns at most a quarter"}:::dec
  D1 -- no --> B
  D1 -- yes --> BL["A second agent marks the 3 examples<br/>WITHOUT seeing their labels"]:::ai
  BL --> D2{"Does it find the same checks<br/>the author said each example earns?"}:::dec
  D2 -- "no: a check is ambiguous" --> RW["Reword the check or the example"]:::st --> BL
  D2 -- yes --> W["Append to data/knowledge_base/questions/interview/hr.jsonl<br/>with id + content hash"]:::ru
  W --> E["eval_written_grader.py<br/>target: 90% agreement on checks,<br/>average score error 0.1 or less"]:::ru
  E --> DB[("Synced into Postgres<br/>at API startup")]:::db
```

**Why the blind marking step matters.** If a second marker, with no hints, can't find the same checks in the
example answers, then the live model won't find them reliably in students' answers either. The check is
ambiguous, so we rewrite it *before* any student sees it.

### 4.1 The content grid: what to write

Behavioural rubrics are built in **three layers**, which is how one guide can cover 125 items without each one
being invented from scratch:

```mermaid
flowchart LR
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a

  L1["Layer 1 · Structure<br/>the same for every story question<br/>context → action → result"]:::ru
  L2["Layer 2 · Competency<br/>10 of them: ownership, conflict,<br/>failure, ethics, ambiguity..."]:::ru
  L3["Layer 3 · Track<br/>SDE · AI-ML · Chemical ·<br/>Finance · Business"]:::st
  L1 --> ITEM["One item's rubric<br/>2-4 criteria"]:::ru
  L2 --> ITEM
  L3 -- "sets the wording<br/>and examples" --> ITEM
```

For example, "failure" is asked differently per track: a bug you shipped (SDE), a model that did worse in
production (AI-ML), a deviation in a lab or plant (Chemical), a number you got wrong in a report (Finance), a
launch that missed (Business). The structure and competency checks stay the same; the setting changes.

### 4.2 Rules for writing a good check

| Rule | Bad check | Good check |
|---|---|---|
| Must be quotable | "Shows confidence" | "Says what they would do differently next time" |
| One idea per check | "Explains the problem and the fix" | Two checks: one for the problem, one for the fix |
| Never reward the story being true (we can't verify it) | "Really led the team" | "Says which decision they personally made" |
| Never reward length | "Gives a detailed answer" | "Names one concrete metric" |
| Write the near miss down | `not_enough` left empty | `not_enough`: "'I learned to be more careful', with no specific practice" |

---

## 5. Templates: questions about a resume nobody has seen yet

A resume grill can't use pre-written questions, because we don't know the student's projects. So we write
**templates**: questions with blanks, whose rubric text has the **same blanks**.

The risk: the model could invent a project the student never did. The fix: **every value that fills a slot
must be a quote that code finds in the resume.**

```mermaid
sequenceDiagram
  autonumber
  participant S as Student
  participant API as API (code)
  participant LLM as Model (via LiteLLM)

  S->>API: Uploads resume.pdf
  API->>API: pypdf turns it into text on our server
  API->>LLM: Read this text into projects, techs, claims, each WITH a quote
  LLM-->>API: project "Campus food app", techs ["Redis", "FastAPI", "Kafka"]
  API->>API: Is "Campus food app" in the resume text? yes, keep
  API->>API: Is "Redis" in the resume text? yes, keep
  API->>API: Is "Kafka" in the resume text? NO, the model made it up, drop
  API->>API: Map Redis to a skill using the tech-name list (code first, model only if missing)
  API-->>S: This is what we read. You may remove items, not add them.
```

Then the planner fills a template with the checked values:

```mermaid
flowchart LR
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef db fill:#f1f2f4,stroke:#8a8f99,color:#10131a
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a

  T[("Template tpl-resume-tech-choice<br/>Q: In PROJECT you used TECH. Why?<br/>check: names a requirement of PROJECT that TECH met")]:::db
  V["Checked slot values<br/>PROJECT = Campus food app<br/>TECH = Redis"]:::ru
  T --> FILL["Code fills the blanks<br/>(plain string replace)"]:::ru
  V --> FILL
  FILL --> OUT["Ready item<br/>Q: In Campus food app you used Redis. Why?<br/>check: names a requirement of Campus food app<br/>that Redis met"]:::st
```

The rubric is still **fixed text written by people at build time**. Only the nouns change. The template's
examples were written for a made-up project and carry `from_task: true`, which tells the marker "use these to
see how strict to be, not what to look for".

### 5.1 Checking that a claim holds up

A resume says "built a REST API with Redis caching". The interviewer then asks a **bank** question on that
skill, which has a real answer key or hidden tests, so the claim is tested against ground truth:

```mermaid
flowchart LR
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef dec fill:#fffbe8,stroke:#10131a,color:#10131a
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a

  CL["Claim, quoted from the resume<br/>Redis caching"]:::st --> SK["Skill id<br/>sde_systems_and_databases"]:::ru
  SK --> BQ["Bank question on that skill<br/>at the student's level"]:::ru
  BQ --> SC["Score, counted by code"]:::ru
  SC --> D{"Written ≥ 0.50 or<br/>practical ≥ 0.70?"}:::dec
  D -- yes --> H["Held up"]:::ru
  D -- "partly" --> P["Partly"]:::ru
  D -- no --> N["Not shown"]:::ru
```

---

## 6. Building the plan for each mode

The **planner** is plain code. It takes the mode and the checked inputs and returns an ordered list of turns.
Its random picks are **seeded with the session id**, so the same inputs and seed always give the same
interview. This is the "consistent and deterministic" part.

```mermaid
flowchart TB
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a
  classDef db fill:#f1f2f4,stroke:#8a8f99,color:#10131a

  M{{"Mode"}}:::st
  M --> R1["Resume grill"]:::st --> RP["Model reads resume<br/>code checks quotes"]:::ai
  M --> R3["JD interview"]:::st --> JP["Model reads JD:<br/>must-have skills, competencies<br/>code checks quotes + ids"]:::ai
  M --> R2["HR round"]:::st --> HP["Track only<br/>no reading needed"]:::ru
  M --> R4["Opportunity"]:::st --> OP[("opportunities.json<br/>required skills + type<br/>no reading needed")]:::db
  M --> R5["DSA round"]:::st --> DP["Student's choices:<br/>topics, level, problems, minutes"]:::ru

  RP --> PL["PLANNER (code)<br/>seed = session id"]:::ru
  JP --> PL
  HP --> PL
  OP --> PL
  DP --> PL
  MA[("Student's mastery estimates")]:::db -- "sets question levels<br/>(not in the DSA round)" --> PL
  SEEN[("Items already answered")]:::db -- "never repeat" --> PL
  PL --> PLAN["Plan: e.g.<br/>1 pitch · 3 behavioural · 1 situational<br/>· 5 rapid-fire MCQs · 1 coding task"]:::ru
```

HR, opportunity and DSA interviews need **no model at all** to build. That is why the plan builds them first: they
still work when no model is configured.

The **DSA round** is the one plan the student chooses outright: the topics (any number, or every topic), the level
(easy, medium, hard, or getting harder), how many problems (1 to 3) and the minutes for each. Their mastery
estimates play no part. Each problem is a coding task from the bank, solved in an editor inside the call and graded
by its hidden tests; "explain your solution" follows each, out loud, if they chose it. See `docs/assessment/ai-interviewer.md`,
"The DSA round".

Stuck on a problem, the student can ask for a **hint**, out loud ("I'm stuck", "can I get a hint") or with a
button. It follows the rule of the whole studio: the model writes, code decides. The model writes each hint at the
moment it's asked, looking at the problem, its reference solution and the student's code as it stands. Code
decides whether one may be given (three per problem, none after the time is up), refuses a reply with code in it
or a first hint that names the technique outright, and counts the cost: 10%, then 15%, then 25% of that problem's
score. While they code, the microphone listens only for requests like these, and "how much time do I have?";
thinking aloud is never taken for an answer.

---

## 7. Marking one answer (the core of it)

This is the part most people get wrong when they first think about "AI grading". Read it slowly.

```mermaid
sequenceDiagram
  autonumber
  participant S as Student
  participant API as API (code)
  participant LLM as Model (temperature 0)

  API->>S: The question, shown word for word
  S->>API: Answer (typed, or spoken and turned into text in the browser)
  API->>LLM: Question + the checks + 3 example answers + the student's answer
  Note over LLM: Must NOT give a score. For each check: found true/false<br/>(interview items: or "partly")<br/>and, if found, copy a short passage word for word.
  LLM-->>API: action.first found, quote "I shut the feed valve and called my supervisor"<br/>action.reason found, quote "safety comes before finishing the run"
  API->>API: score_checks: is each quote really in the answer? at least 8 characters?
  Note over API: action.first: quote found in the answer, 1 point<br/>action.reason: quote NOT in the answer, 0 points
  API->>API: Count the points that survived, divide by total
  API->>S: Score + earned checks with their quotes + missed checks with what would earn them
```

Each check is decided like this. Notice that the model's "found" is **not enough on its own**:

```mermaid
flowchart TB
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef dec fill:#fffbe8,stroke:#10131a,color:#10131a

  A["The model says<br/>found: true, quote: '...'"]:::ai --> B{"Is the quote at least<br/>8 characters?"}:::dec
  B -- no --> X["0 points"]:::ru
  B -- yes --> C{"Is the quote really in the answer?<br/>ignoring case, punctuation and 'uh'/'um';<br/>a quote cut with '…': every piece of 3+ words, in order"}:::dec
  C -- "no: invented quote" --> X
  C -- "yes, found" --> Y["1 point"]:::ru
  C -- "yes, partly (interview items)" --> H["½ point"]:::ru
```

**Why the quote rule matters.** The model cannot give a point for something the student did not write, because
it must prove the point with the student's own words, and code checks the proof. This one rule removes most of
the risk of "AI grading".

**When an answer counts toward mastery** (a technical bank question), it is marked **twice**. A point counts
only if *both* runs give it, each with a real quote (`llm.agree`). Disagreements are logged.

```mermaid
flowchart LR
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a

  ANS["Student's answer"] --> M1["Marking run 1"]:::ai
  ANS --> M2["Marking run 2"]:::ai
  M1 --> AND["Point counts only if<br/>BOTH runs found it<br/>with a real quote"]:::ru
  M2 --> AND
  AND --> SC["Score"]:::ru
  AND --> LOG["Disagreements logged"]:::ru
```

### 7.1 Technical questions take different routes

```mermaid
flowchart LR
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef dec fill:#fffbe8,stroke:#10131a,color:#10131a

  T{"Kind of item?"}:::dec
  T -- MCQ --> K["Code compares with the answer key<br/>no model"]:::ru
  T -- "Practical: code, SQL, notebook" --> G["Grader runs hidden tests in a sandbox<br/>no model, no network"]:::ru
  G --> EXP["Then: Walk me through your approach<br/>marked against the explain template<br/>+ the reference solution"]:::ai
  T -- "Written or spoken" --> W["Guided marker<br/>model ticks, code counts"]:::ai
  K --> S["Score 0..1"]:::ru
  G --> S
  EXP --> S
  W --> S
```

---

## 8. Follow-ups: chosen by code, written in advance

Real interviewers probe what you missed. Ours does too, but **code** picks the probe, from questions written
at build time:

```mermaid
stateDiagram-v2
  [*] --> Asked
  Asked --> Marked: student answers
  Marked --> Done: every check earned
  Marked --> PickFollowUp: some checks missed
  PickFollowUp --> Done: no follow-up written for any missed check
  PickFollowUp --> FollowUpAsked: code takes the first missed check<br/>(in rubric order) that has a follow-up
  FollowUpAsked --> FollowUpMarked: student answers
  FollowUpMarked --> Done: marked against the checks missed or partly made,<br/>each earned here counts three quarters
  Done --> [*]
```

At most **one** follow-up per question. A check earned only after a hint counts three quarters, so a complete
first answer always scores higher than a prompted one. A skipped question is counted on the report but left out of
the score; any skip keeps the signal from "Ready".

---

## 9. One answer, start to finish (with numbers)

A Chemical core student gets `hr-chemical-ownership-01` (6 checks). They answer:

> "During my third-year unit-ops lab the distillation column's reboiler pressure kept rising because nobody
> logged the steam valve setting. I was the one on the readings that day. I shut the feed valve and called my
> supervisor before touching anything else. We restarted the next morning and the run was fine. I am more
> careful now."

| Check | Model says | Quote | Code's decision |
|---|---|---|---|
| context.specific | found | "distillation column's reboiler pressure kept rising" | in the answer → **1** |
| context.role | found | "I was the one on the readings that day" | in the answer → **1** |
| action.first | found | "I shut the feed valve and called my supervisor" | in the answer → **1** |
| action.reason | found | "safety comes before finishing the run" | **not in the answer**: the student never wrote it. The model filled in a reason it expected. Code rejects the quote → **0** |
| result.outcome | found | "We restarted the next morning and the run was fine" | in the answer → **1** |
| result.change | not found | | "I am more careful now" is exactly the check's `not_enough` case. The model was shown that, and the weak example, so it says not found → **0** |

**First score:** 4 of 6 = **0.67** → band **Good**. Notice the action.reason row: without the quote rule,
the model's guess would have given a point the student never earned.

**Follow-up:** the missed checks are `action.reason` and `result.change`. Both have follow-ups; code takes the
first in rubric order, so it asks *"Why that step first, rather than finishing the run?"*

> "Because a rising reboiler pressure can lift the relief valve. Safety first, then the data."

`action.reason` is earned in the follow-up → **+0.5**. **Final:** 4.5 of 6 = **0.75** → band **Strong**.

Delivery notes, counted by code and never scored: 4 "I" to 1 "we" (clear personal role), 63 words, no paste.

---

## 10. From scores to the report and to mastery

```mermaid
flowchart TB
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef db fill:#f1f2f4,stroke:#8a8f99,color:#10131a
  classDef dec fill:#fffbe8,stroke:#10131a,color:#10131a

  T["Turn scores"]:::ru --> R["Round score = mean"]:::ru
  R --> B["Bands by fixed cut-offs<br/>≥0.75 Strong · ≥0.50 Good<br/>≥0.25 Developing · else Not yet"]:::ru
  R --> SIG["Overall signal<br/>Ready · Close · Keep practising"]:::ru
  T --> K{"What kind of item?"}:::dec
  K -- "technical, from the bank" --> MAS[("Ordinary attempt:<br/>updates the topic's mastery<br/>estimate (BKT)")]:::db
  K -- "HR, from the interview seed" --> COMP[("Competency profile<br/>no effect on mastery")]:::db
  K -- "claim check" --> CLM[("Claim verdict<br/>held up · partly · not shown")]:::db
  B --> REP["Report"]:::ru
  SIG --> REP
  CLM --> REP
  FB["2-3 sentences of feedback<br/>written by the model"]:::ai --> REP
  REP --> NEXT["Next steps: roadmap change offered<br/>(student accepts or not) + items to practise"]:::ru
```

HR answers never touch mastery, because they belong to no roadmap topic. Technical answers given in an
interview are treated exactly like answers anywhere else in the app.

---

## 11. Where everything is stored

```mermaid
erDiagram
  INTERVIEW_ITEMS ||--o{ INTERVIEW_TURNS : "asked in"
  QUESTIONS ||--o{ INTERVIEW_TURNS : "asked in"
  INTERVIEW_SESSIONS ||--|{ INTERVIEW_TURNS : has
  INTERVIEW_SESSIONS ||--o{ INTERVIEW_CLAIMS : has
  INTERVIEW_TURNS ||--o| INTERVIEW_CLAIMS : "checks"

  INTERVIEW_ITEMS {
    text id PK
    text round
    text competency
    text_array tracks
    jsonb marking
    jsonb follow_ups
    text hash
  }
  QUESTIONS {
    text id PK
    text kind
    text topic_id
    jsonb marking
  }
  INTERVIEW_SESSIONS {
    uuid id PK
    uuid user_id
    text mode
    text track
    text input_text
    jsonb parse
    jsonb plan
    int seed
    text status
  }
  INTERVIEW_TURNS {
    uuid session_id FK
    int position
    text item_id
    jsonb slots
    text answer
    jsonb marking
    bool follow_up
  }
  INTERVIEW_CLAIMS {
    uuid session_id FK
    text quote
    text skill_id
    text verdict
  }
```

---

## 12. What talks to what (the egress rule)

The only call that leaves our system goes to the configured model, through LiteLLM. Everything else stays
inside.

```mermaid
flowchart LR
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a
  classDef db fill:#f1f2f4,stroke:#8a8f99,color:#10131a

  subgraph BROWSER["Student's browser"]
    UI["Interview screen"]:::st
    STT["Speech to text<br/>Moonshine, in the browser"]:::st
    TTS["Read aloud<br/>local voices only"]:::st
  end
  subgraph OURS["Our servers"]
    API["API<br/>planner · marker · pypdf"]:::ru
    PG[("Postgres")]:::db
    GR["Grader + sandboxes<br/>no network"]:::ru
  end
  LLM["Model provider<br/>via LiteLLM"]:::ai

  UI <--> API
  STT --> UI
  TTS --> UI
  API <--> PG
  API <--> GR
  API -- "the only outside call" --> LLM
```

No model configured? HR, opportunity and graded rounds still run: questions are shown word for word, and MCQs
and practicals are marked by code. Written answers are saved and marked later.

---

## 13. Questions new engineers usually ask

**"Why not let the model write the follow-up questions live? It would sound more natural."**
Then each student would get a different question, and we could no longer say the interview is the same test
for everyone. The model may add a short reference to what the student said; the probe itself is fixed.

**"Why not ask the model to write a rubric for each resume?"**
A rubric invented at interview time has never been checked by anyone. Templates give us rubrics that were
tested with blind marking, with only the nouns changing.

**"Isn't 'found plus a quote' still the model judging?"**
Partly, yes. That is why we (1) keep each check narrow, (2) write the near miss down, (3) show the model marked
examples, (4) require a real quote, (5) mark twice when it matters, and (6) measure agreement against known
answers (`scripts/eval_written_grader.py`, target 90%). We can say exactly how reliable it is, which is the
point.

**"Where do I start if I'm adding questions?"**
Pick a cell in the competency × track grid, draft the item in the format of §2 (or give an agent a prompt
from `questions-generator/part-c/prompts/`, which follow `questions-generator/part-c/BRIEF.md`), and run
`append_interview.py --dry-run`. Then do the blind marking step. Don't edit `data/knowledge_base/questions/interview/*.jsonl` by
hand: the script sets the id and the content hash.

**"Where's the code?"** Not written yet. The planned files are listed at the end of `docs/assessment/ai-interviewer.md`.
The marker it reuses is in `apps/api/src/api/llm.py` (`guided_reply`, `score_checks`, `agree`).
