# Learning Buddy: architecture diagrams

Thirteen diagrams in nine sections, each with a short explanation. They are the single source for the diagrams in
`docs/architecture/how-it-works.html`: edit them here, then run `python3 docs/architecture/build_how_it_works.py` to copy them into the page.

Colours used in the flows:

- **Student**: what the student does
- **Buddy · AI**: the language model writes words. It never decides
- **Buddy · rules**: fixed code grades, schedules and checks
- **Institute**: official records and calendar
- **Dashed**: in the journey design, not built yet

---

## 1. System architecture

The browser talks to the API, which holds every rule. Postgres keeps the facts, every accepted plan version,
the proposals, the question bank and the buddy's memory. Redis keeps login sessions, quizzes in progress and Study Circles' live updates.
Code, SQL and engineering submissions go to a separate grader, which runs them in sandboxed executors with no
network. The language model is reached through LiteLLM (GPT-5 by default) and only writes text. Study Together
video calls run on the stack's own LiveKit server. An assistant on the student's own computer can connect over MCP
(`POST /mcp`, with a token from Profile): it gets the chat's read tools, and its change tools only store a preview
that waits in the bell for the student.

<!-- id: system -->
```mermaid
flowchart LR
  B["Browser<br/>web · React 19 + Vite · :5173"]
  subgraph API["api · FastAPI · :8080"]
    direction TB
    R["Routes"]
    ENG["Roadmap engine<br/>pure function + verifier"]
    MAS["Mastery and checks<br/>evidence, BKT"]
    CHAT["Buddy chat<br/>tools → previews"]
    IS["Interview Studio"]
    PRO["Proactive loop<br/>every 15 min"]
    R --> ENG
    R --> MAS --> ENG
    R --> CHAT --> ENG
    R --> IS
  end
  subgraph GR["grader · internal only"]
    direction TB
    GA["grader-api + coordinator"]
    GRD[("grader Redis")]
    EX["executors · no network<br/>C++ · Python, SQL, notebooks<br/>DWSIM · FreeCAD · OpenFOAM"]
    GA --> GRD
    GA --> EX
  end
  PG[("Postgres<br/>facts · plans · proposals<br/>questions · buddy memory")]
  RD[("Redis<br/>sessions · quizzes · circles")]
  KB[["data/knowledge_base<br/>domains · catalogue · calendar<br/>question bank"]]
  LLM(["LLM via LiteLLM<br/>words only"])
  LK["LiveKit<br/>Study Together calls"]
  AS["Student's own assistant<br/>any MCP client"]

  B -- "/api · lb_session cookie" --> R
  AS -- "POST /mcp · token<br/>reads · previews only" --> R
  B <-->|WebRTC| LK
  R <--> PG
  R <--> RD
  ENG -. "reads at startup" .-> KB
  R -- "submissions" --> GA
  GA -. "unpacks practicals at startup" .-> KB
  CHAT & IS & PRO --> LLM
  PRO --> PG
  R -- "tokens · webhooks" --> LK
```

---

## 2. How evidence flows: written once, worked out on read

Each fact is written once, to one place. Everything in the middle column is recomputed every time it is
read and never saved. So a rule change, a reset or an admin correction is just a recompute. The only
output that is stored is the plan version the student accepts.

<!-- id: dataflow -->
```mermaid
flowchart TB
  subgraph DO["1 · The student does"]
    direction LR
    A1["Answers a question"]
    A2["Finishes a module<br/>with time taken"]
    A3["Says I know this"]
    A4["Opens a worked example"]
    A5["Sets goal, hours, breaks"]
  end
  subgraph FACTS["2 · Facts, written once"]
    direction LR
    T1[("attempts")]
    T2[("learner_events")]
    T3[("dashboard_state")]
    T4[("learner_settings<br/>student_courses")]
  end
  subgraph RULES["3 · Worked out on every read, never stored"]
    direction LR
    R1["Which answers count"] --> R2["One event log"] --> R3["build_state<br/>BKT · pace · spread"]
  end
  subgraph OUT["4 · What the student sees"]
    direction LR
    O1["Roadmap"]
    O2["Mastery"]
    O3["Recommendation"]
    O4["Buddy chat and bell"]
  end
  P[("plans<br/>accepted versions only")]
  A1 --> T1
  A2 & A3 --> T2
  A4 --> T3
  A5 --> T4
  T1 --> R1
  T2 & T3 --> R2
  T4 --> R3
  R3 --> O1 & O2 & O3 & O4
  O1 -- "on accept" --> P
```

---

## 3. One topic: the six states

Each topic has one estimate, the chance the student knows it. It moves with each counted answer
(Bayesian knowledge tracing: learn 0.10; guess and slip per item, 0.25 / 0.10 for a level-2 multiple-choice
question, 0.05 for a written answer, 0.03 for a hands-on task; written and hands-on answers move it by their
partial marks). A topic the bank has written or hands-on items for is mastered only after one of them passed.
The state decides what the roadmap does with the topic.

<!-- id: states -->
```mermaid
stateDiagram-v2
  direction TB
  state "Needs refresh" as Refresh
  [*] --> Unknown
  Unknown --> Provisional: check 3/3 or strong grade
  Unknown --> Learning: first answer
  Provisional --> Learning: a wrong answer
  Provisional --> Mastered: confirmed
  Learning --> Mastered: last 3 right, p ≥ 0.95, one written or hands-on pass
  Learning --> Stuck: 10 answers
  Stuck --> Learning: worked example
  Mastered --> Refresh: 7 / 14 / 28 days
  Refresh --> Mastered: right
  Refresh --> Learning: wrong
  Mastered --> Learning: p under 0.40
```

---

## 4. The skill check (onboarding)

At most 24 questions. It probes MUST skills on 3 topics, SHOULD on 2 and COULD on 1, taking turns
across skills, most necessary first. Where it starts depends on the student's own rating, and each
result moves it halfway up or down.

<!-- id: skillcheck -->
```mermaid
flowchart TD
  S["Next skill's turn<br/>most necessary first"] --> ST["Start topic from the rating<br/>On my own: middle · Can teach: last · lower: first"]
  ST --> Q["Ask a question this student has never met"]
  Q --> RU{"Under 2 seconds?"}
  RU -- "yes, up to 3 times" --> Q
  RU -- no --> R{"Result on this topic"}
  R -- "3 correct" --> PASS["Pass: topic provisional<br/>earlier, easier topics inferred"]
  R -- "a wrong answer takes it under 0.40" --> MISS["Miss: the topic is a gap"]
  R -- "not decided yet" --> Q
  PASS --> UP["Move halfway towards the hardest topic"]
  MISS --> DOWN["Move halfway back towards the first"]
  UP --> END{"24 questions asked<br/>or every skill done?"}
  DOWN --> END
  END -- no --> S
  END -- yes --> PLAN["Build the first roadmap"]
```

---

## 5. Building the roadmap

A pure function: knowledge base, profile, event log and today in, a plan out. Every plan passes the
verifier before it can be saved.

<!-- id: roadmap -->
```mermaid
flowchart TD
  IN["Profile + event log + today"] --> ST["Student state<br/>levels, weak topics, pace, spread"]
  ST --> NEED["Needed modules<br/>up to the goal's level, not done, shown or covered<br/>+ prerequisites + reviews for weak topics"]
  NEED --> W["Weights<br/>own = skill necessity<br/>weight = max of own and its dependents<br/>MUST at least 75 · SHOULD at least 50 · COULD"]
  W --> ORD["Study order<br/>in progress, weight, skill, topic, level<br/>always prerequisites first"]
  ORD --> MIN["Minutes = module minutes x pace"]
  CAP["Daily capacity<br/>college share: 50% teaching · 0% recess<br/>exam pause: no roadmap work 7 days before and during exams<br/>2 rest days, then a ramp · break days: 0"] --> SCH
  MIN --> SCH["Schedule in order<br/>pieces of 30 min or more"]
  SCH --> FIT{"Fits?<br/>spare time ≥ buffer"}
  FIT -- yes --> VER["Verifier"]
  BUF["buffer = max of<br/>1.28 × √Σ(spread × m)²<br/>and 10% of the total"] -.- FIT
  FIT -- no --> OPT["Three ways out<br/>more minutes a day · later date · compress"]
  OPT --> CMP["Compress: exact optimiser<br/>MUST never cut · SHOULD kept before COULD<br/>shorten before drop · prerequisites kept"]
  CMP --> VER
  VER -- passes --> PREV["Preview with a line per change"]
  VER -- fails --> REJ["Rejected, never saved"]
  PREV -- "student accepts" --> SAVE[("New plan version")]
```

---

## 6. A change from chat: preview, then accept

The chat model can't change the plan. It calls a tool, which builds a preview and stores it as a proposal.
Only the student's click applies it, and only if nothing has moved underneath it in the meantime.

<!-- id: proposal -->
```mermaid
sequenceDiagram
  autonumber
  actor S as Student
  participant B as Buddy chat (LLM)
  participant T as Plan tools
  participant E as Roadmap engine
  participant D as Postgres
  S->>B: I can only do 1 hour on weekdays
  B->>T: set_hours for Monday to Friday
  T->>E: build with the new hours
  E-->>T: new plan and change list
  T->>E: verify the plan
  alt fits and passes the checks
    T->>D: proposal, pending, with a hash
  else does not fit or fails a check
    T->>E: fit options and a compressed plan
    T->>D: proposal, impossible, with alternatives
  end
  B-->>S: preview card, before and after
  S->>T: Accept
  T->>D: lock the student and re-check version, hash, rules
  alt nothing changed
    T->>D: save settings and the new plan version
  else the plan moved meanwhile
    T->>D: mark the proposal stale
    T-->>S: ask again for a fresh preview
  end
```

---

## 7. The proactive buddy (the bell)

Code decides when to speak and what is true. The model only words the message, and a fixed line is used
if the model is off. A chip that would change the plan opens the same preview as chat.

<!-- id: proactive -->
```mermaid
flowchart TD
  L["Every 15 minutes<br/>students active in the last 14 days"] --> TR["Collect triggers"]
  TR --> P["Keep the first in priority order<br/>calendar · welcome back · goal at risk · missed<br/>registration window · mood · escalate · stuck<br/>pattern · reassess · rethink · re-check · win"]
  P --> LIM{"Allowed now?"}
  LIM -- "asleep · daily cap reached (1 / 3 / 5)<br/>under 2 h since the last · same reason before<br/>this kind dismissed in the last 3 days<br/>a change turned down lately" --> SKIP["Stay quiet"]
  LIM -- yes --> W["Language model writes one short line<br/>from facts and memory"]
  W -- "model off or fails" --> FB["Fixed fallback line"]
  W --> BELL["Bell message with chips"]
  FB --> BELL
  BELL --> CH{"Student taps"}
  CH -- "Shift / Compress / Short set" --> PR["Preview card<br/>same as chat"]
  CH -- "Talk it through" --> CHAT["Opens chat"]
  CH -- "I'm fine / dismiss" --> REST["That kind rests 3 days"]
```

---

## 8. The student journey: day, week, semester, next plan

The journey design (`Personalised_Learning_Journey.html`) as the app runs it today. Dashed boxes are in
the design but not built yet.

### 8.1 Onboarding · once

<!-- id: journey_on -->
```mermaid
flowchart TB
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef inst fill:#f1f2f4,stroke:#8a8f99,color:#10131a,font-style:italic
  classDef gap fill:#ffffff,stroke:#c1121f,stroke-dasharray:5 4,color:#6b7280
  classDef dec fill:#fffbe8,stroke:#10131a,color:#10131a
  subgraph r1[" "]
    direction LR
    o1["Institute record<br/>programme · grades"]:::inst --> o2["Goal · date · hours<br/>skill ratings"]:::st --> o3["Skill check<br/>≤ 24 questions"]:::ru --> o4["Builds the roadmap"]:::ru
  end
  subgraph r2[" "]
    direction LR
    o5{"Fits by<br/>the date?"}:::dec -- yes --> o6["Reviews: accept<br/>or customise"]:::st --> o8["Plan v1 saved<br/>first task + reasons"]:::ru
    o5 -- no --> o7["More minutes · later date<br/>· compress"]:::ru --> o6
  end
  r1 --> r2
  style r1 fill:none,stroke:none
  style r2 fill:none,stroke:none
```

### 8.2 One day

<!-- id: journey_day -->
```mermaid
flowchart TB
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef inst fill:#f1f2f4,stroke:#8a8f99,color:#10131a,font-style:italic
  classDef gap fill:#ffffff,stroke:#c1121f,stroke-dasharray:5 4,color:#6b7280
  classDef dec fill:#fffbe8,stroke:#10131a,color:#10131a
  d1["Plans today in free time"]:::ru --> d2["Bell reminder"]:::ai --> d3["Studies · ticks done · logs time"]:::st --> d4["Module check<br/>MCQs, then a written answer"]:::ru --> d5{"Result"}:::dec
  d5 -- mastered --> d6["Modules leave the plan<br/>re-check at 7/14/28 days"]:::ru
  d5 -- "weak, under 0.40" --> d7["Prerequisite review<br/>goes first"]:::ru
  d5 -- "stuck, 10 answers" --> d8["Offers a set or<br/>a worked example"]:::ai
  d5 -- "two ways in, no gain" --> d14["Escalates: another resource<br/>→ Study Circle → mentor"]:::ru
  d5 -- "check skipped" --> d9["Ask again ·<br/>morning warm-up"]:::gap
  d5 -- "fast and strong" --> d10["Skip a similar intro"]:::gap
  d6 & d7 & d8 & d14 --> d12["Evening check-in<br/>mood + reasons"]:::st --> d13["Day record"]:::ru
  d11["Doubt any time:<br/>Study Circle"]:::st
```

### 8.3 One week

<!-- id: journey_week -->
```mermaid
flowchart TB
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef inst fill:#f1f2f4,stroke:#8a8f99,color:#10131a,font-style:italic
  classDef gap fill:#ffffff,stroke:#c1121f,stroke-dasharray:5 4,color:#6b7280
  classDef dec fill:#fffbe8,stroke:#10131a,color:#10131a
  w1["Weekly check<br/>4 topics: MCQs, then a written answer<br/>+ up to 3 due re-checks"]:::ru --> w2{"2+ signals of one<br/>kind in 14 days?"}:::dec
  w2 -- yes --> w3["Asks: does that match?"]:::ai --> w4["One small change to the next activity<br/>for that cause · undoable"]:::ru
  w2 -- no --> w5{"Missed more than<br/>the spare time?"}:::dec
  w5 -- yes --> w6["Goal date at risk<br/>shift · keep date · talk"]:::ai
  w5 -- no --> w7["Fit it back in?<br/>shift · compress · myself"]:::ai
  w6 & w7 --> w8["Builds · verifies · explains"]:::ru --> w9["Accepts"]:::st --> w10[("New plan version")]
  w11["Catch-up slots<br/>80–85% fill"]:::gap
```

### 8.4 One semester

<!-- id: journey_sem -->
```mermaid
flowchart LR
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef inst fill:#f1f2f4,stroke:#8a8f99,color:#10131a,font-style:italic
  classDef gap fill:#ffffff,stroke:#c1121f,stroke-dasharray:5 4,color:#6b7280
  classDef dec fill:#fffbe8,stroke:#10131a,color:#10131a
  s1["Academic calendar"]:::inst --> s2["Exam pause: no roadmap work<br/>7 days before and during exams<br/>2 rest days, then a ramp"]:::ru
  s3["Timed goal proofs<br/>mocks · interview sets"]:::st --> s4["Ready-for-goal checks"]:::ru
  s5["Grades and CGPA"]:::inst --> s6["Grade sets the start<br/>flags eligibility, credits"]:::ru --> s7["Chooses an elective<br/>as a preview"]:::st --> s8["Official registration"]:::inst
  s5 --> s12["Minor or double major<br/>CGPA ≥ 8.0, in its window"]:::ru
  s13["Registration window<br/>bell 14 and 3 days before"]:::ai --> s7
  s10["Electives ranked by goal fit<br/>past students' reviews · clash check"]:::ru --> s7
  s14["Welcome back after 4 days away<br/>one small first task"]:::ru
  s9["60% restart after<br/>a silent week"]:::gap
```

### 8.5 Next cycle · continuous

<!-- id: journey_next -->
```mermaid
flowchart TB
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  classDef inst fill:#f1f2f4,stroke:#8a8f99,color:#10131a,font-style:italic
  classDef gap fill:#ffffff,stroke:#c1121f,stroke-dasharray:5 4,color:#6b7280
  classDef dec fill:#fffbe8,stroke:#10131a,color:#10131a
  subgraph r1[" "]
    direction LR
    n1["Pace and spread updated"]:::ru --> n2["Mastery map recomputed"]:::ru --> n3["Update roadmap preview<br/>a line per change"]:::ru
  end
  subgraph r2[" "]
    direction LR
    n4["Accepts"]:::st --> n5[("Next plan version")] -.-> n6["Back to One day"]:::st
  end
  subgraph r3[" "]
    direction LR
    n7["Postponed topics first"]:::gap
    n8["Advice from semester patterns"]:::gap
  end
  r1 --> r2
  r2 ~~~ r3
  style r1 fill:none,stroke:none
  style r2 fill:none,stroke:none
  style r3 fill:none,stroke:none
```


---

## 9. How mastery is checked today

Since 3 Dec 2026 a *check* replaces the quiz. It climbs a ladder: recognise (multiple choice, marked by code),
explain (a written answer, marked by the model against a guide, twice), do (a hands-on task, run against hidden
tests in the sandbox). Its purpose decides how far up it may climb. Every answer goes through the same counting
rules, and each counted answer moves the topic's estimate by its partial marks. The timed sets' own pass or fail
feeds the goal's proof and a skill's transfer rule.

<!-- id: assess -->
```mermaid
flowchart LR
  classDef st fill:#ffffff,stroke:#5b6170,color:#10131a
  classDef ai fill:#edf3f9,stroke:#0b4f8a,color:#10131a
  classDef ru fill:#fbeff0,stroke:#c1121f,color:#10131a
  subgraph WHERE["Where the student meets it"]
    direction TB
    C0["Skill check · onboarding<br/>≤ 24 MCQ, adaptive by topic"]:::st
    C1["daily · Home<br/>rung 1: 3–4 MCQ"]:::st
    C2["checkpoint · end of a module<br/>rung 1, then always rung 2"]:::st
    C3["weekly · practice<br/>rungs 1–2 in the time"]:::st
    C4["recheck<br/>one level-3 written item"]:::st
    C5["prove it · roadmap step<br/>rung 3: one hands-on task"]:::st
    C6["test-out · a passed course<br/>up to 6 MCQ, 70% to pass"]:::st
    C7["Timed sets<br/>coding mock · interview · SQL<br/>mixed · skill quiz"]:::st
  end
  subgraph GRADE["Graded by"]
    direction TB
    G1["Option match<br/>in the API"]:::ru
    G2["Grader + sandbox<br/>hidden tests, rubric %"]:::ru
    G3["Model ticks checks with quotes, twice<br/>code counts points both runs gave"]:::ai
  end
  subgraph COUNT["Counting rules"]
    direction TB
    K1{"First attempt? not rushed?<br/>not a worked example? not pasted?"}:::ru
    K2["pass: written ≥ half the marks<br/>hands-on ≥ 70%"]:::ru
  end
  C0 & C1 & C6 --> G1
  C2 & C3 --> G1 & G3
  C4 --> G3
  C5 --> G2
  C7 --> G1 & G2 & G3
  G1 & G2 & G3 --> K1
  K1 -- yes --> K2 --> B["One BKT step by the marks<br/>guess 0.20–0.30 MCQ · 0.05 written · 0.03 task"]:::ru
  K1 -- no --> P["Kept as practice"]:::st
  B --> M["Topic state · level 2 or 3<br/>skill rules · goal gap"]:::ru
  C7 -- "set passed" --> M
```
