# Track: Product management - survey, personas, requirements, success metrics

Date of research: 2026-11-12.

## 0. How this was researched (read first)

- The session's web-search budget was exhausted after ONE search (the 5-user query). Everything else was done by
  opening known primary URLs directly (publisher pages, DOI metadata records at Semantic Scholar / OpenAlex /
  Europe PMC, NBER, NN/g, Pew, Cucumber docs, Google Research PDF). No firecrawl or other search fallback was used,
  because the budget notice forbids working around the limit through third-party search/reader services.
- Consequence: coverage of "published data on Indian engineering students' career intentions" is THIN. I could not
  search for recent surveys (institute exit surveys, placement RTI figures, AISHE, India Skills Report). What I
  opened is listed in section 6 with its limits. Treat the team's own one-week survey as the primary evidence.
- Things I could NOT open (403/404/paywall) and therefore cite at lower confidence: DPDP Act 2023 text (meity.gov.in
  403), Agile Business Consortium MoSCoW page (404; Wikipedia used instead), Amplitude North Star chapter body (only
  the landing page rendered), Jeff Patton story-mapping detail (landing page only), Rattan/Good/Dweck 2012 abstract
  (metadata verified, abstract paywalled), Lent/Brown/Hackett 1994 abstract (metadata only), Nylund-Gibson and Choi
  2018 body (metadata only), HBR jobs-to-be-done body (title/authors/date only), World Bank open-knowledge page for
  Blom and Saeki (403; RePEc record used).
- Numbers quoted below are only those that appeared on the opened page. Where I add a number from memory it is
  marked "(memory, unverified)".

---

## 1. Survey and interview methodology for one week

### 1.1 Decision
Run a **mixed-method sprint**: one anonymous 15-question survey (target 150 valid responses, quota-sampled) plus
**10-12 thirty-minute jobs-to-be-done interviews** (purposive, extreme-user sampling). Runner-up: survey only with
N of 300+. It lost because (a) a large N buys precision on questions the team does not yet know how to ask,
(b) interviews give the causal stories ("why did the plan break in week 3") that personas and edge cases need, and
(c) the product is judged by a rubric and simulated personas, not by survey precision.

### 1.2 Sample size
- Survey margin of error (95%, p = 0.5, with finite-population correction for a UG population of about 5,000):
  MOE = 1.96 * sqrt(0.25/n) * sqrt((N-n)/(N-1)).
  n = 100 -> +/-9.7 pts; n = 150 -> +/-7.9 pts; n = 200 -> +/-6.8 pts; n = 385 -> +/-4.8 pts.
  150 is enough to separate "most" from "few"; it is not enough for fine sub-group comparisons. Report every
  percentage with its n and a Wilson 95% interval and never report a cell with fewer than 5 respondents.
- Interviews: Guest, Bunce and Johnson (2006, Field Methods) analysed 60 in-depth interviews and found saturation
  "within the first twelve interviews", with the basic elements of meta-themes present by six. That is for a
  fairly homogeneous group; the team's population is heterogeneous on goal, so use 12 with deliberate spread
  (table below) and accept that rare segments (civil services, startup) get one voice each.
- Usability pilot (section 5): Nielsen's model, problems found = N(1-(1-L)^n) with L = 31%, gives about 85% with
  5 users, and he recommends three rounds of 5 over one round of 15, and 3-4 users per group when there are
  distinct user groups. Faulkner (2003) tested 60 users: random groups of 5 found between 55% and 99% of problems;
  with 10 users the minimum rose to 80%, with 20 to 95%. So: two rounds of 5 (fix in between), not one round of 5.

### 1.3 Sampling plan (quota, not random - say so in the report)
Strata to fill (minimum counts for n = 150):

| Stratum | Cells | Minimum per cell |
|---|---|---|
| Year | 2nd, 3rd, 4th (+ a few 1st / dual-degree 5th) | 35 each for years 2-4 |
| Programme group | target programme A (chemical), second programme, third programme, others | 30 for each target programme |
| Self-reported CGPA band | below 6.5, 6.5-8, above 8 | 25 each |
| Has active backlog | yes | 12+ (over-sample deliberately) |

Channels: hostel and department messaging groups, class representatives, one QR poster in the mess. Close quotas
when full so that 3rd-year placement-anxious students do not swamp the sample. Record the channel per response so
channel bias can be inspected.

Interview spread (12): 2 chemical -> SWE aspirants (one weak, one strong); 2 chemical -> core; 2 with backlogs;
1 near a minor/eligibility cut-off; 1 who changed goal in the last year; 1 higher-studies; 1 civil-services or
startup; 1 recently placed senior (retrospective); 1 faculty adviser or academic-office staff member (rules reality).

### 1.4 Question design rules (from the Pew Research "Writing Survey Questions" guidance, opened)
- Ask about the **last real instance**, not hypotheticals ("the last time you chose an elective...").
- Open-ended pilot first, then closed lists: Pew reports a 2008 item where 58% chose "the economy" from a list but
  only 35% volunteered it open-ended. Pilot the survey on 5 people and harvest their words for the option lists.
- No agree/disagree batteries (acquiescence bias); use forced choice between two concrete statements.
- No double-barrelled items ("courses and career"); split them.
- Randomise unordered option lists; keep demographics last; put engaging questions first.
- Social desirability: give face-saving options ("I did not make a plan" as a normal first option) and ask
  behaviour counts for last week, not "usually".
- Wording matters: Pew's Iraq example moved support from 68% to 43% with one added clause. So freeze wording after
  the pilot and do not edit mid-field.
- Never describe the product before the behavioural questions; concept reaction goes at the very end.

### 1.5 Anonymisation and consent
- Collect NO name, roll number, e-mail, hostel/room, or free-text identifiers. CGPA only in bands. Programme as
  group if any programme has fewer than about 30 students per year.
- Consent screen: purpose, voluntary, under 6 minutes, what is stored, who sees it, deletion date, contact. One
  required tick box ("I am 18+ and agree"). Interview volunteers sign up through a SEPARATE form so that survey
  answers cannot be linked to identities.
- Interviews: verbal consent recorded at the start, pseudonym IDs (P01...), audio deleted after notes are made,
  quotes checked for identifying details.
- India's Digital Personal Data Protection Act 2023: I could not open the Act text (403). From memory, unverified:
  consent must be free, specific, informed, unconditional and unambiguous with a clear affirmative action, and the
  implementing Rules were notified in November 2025 with phased commencement. The practical recommendation does
  not depend on the details: an anonymous survey that collects no personal data avoids the question. The team
  should ALSO ask whether the institute requires ethics-committee or dean's-office clearance for student surveys.
- The same discipline applies to the product's seed data: all persona profiles are synthetic, and say so.

### 1.6 Summarising
1. Frequency table per question with n and Wilson 95% CI.
2. Three cross-tabs only: goal x year, goal x CGPA band, plan-break reason x goal.
3. Interview synthesis: affinity map -> job statements in the form "When [situation], I want to [motivation], so I
   can [outcome]" -> forces (push of the situation, pull of the new solution, anxiety, habit).
4. One page "Top 5 pain points" each with one number and one quote.
5. A traceability table: insight ID -> survey question / interview ID -> persona attribute -> requirement ID.

---

## 2. From survey data to personas

### 2.1 Evidence on personas
- Chapman and Milham (2006, Proc. HFES): it is hard to tell how many users a persona represents, and personas
  "cannot be adequately verified or falsified"; they advise against personas as a means of communicating data.
- Friess (2012, CHI): discourse analysis at a top-tier design firm; designers who invested heavily in personas
  rarely invoked them in decision-making sessions. (The often-quoted "3% of decisions" figure is from the paper
  body, memory, unverified.)
- McGinn and Kotamraju (2008, CHI): personas are often not based on real customer data or on too little data;
  they propose statistical analysis of survey data to create and validate personas.
- Salminen, Guan, Jung, Chowdhury, Jansen (2020, CHI): review of 49 quantitative persona creation papers
  (2005-2019); stages Emergence, Diversification, Sophistication; sharing datasets/code is needed for maturity.
- Latent class analysis: Weller, Bowen, Faubert (2020, J. Black Psychology) is the best-practice guide;
  Nylund-Gibson and Choi (2018) the FAQ. Commonly cited guidance is a sample of roughly 300+ for stable class
  enumeration (memory, unverified - metadata only was opened).

### 2.2 Decision
**Two persona layers, both traceable.**

Layer A - 5 or 6 **research personas** (for the report and design decisions). Build qualitatively from the
interviews, then size and check them against the survey with simple clustering: one-hot/ordinal encode 6-8
behavioural variables (goal, goal stability, hours/week, plan-follow duration, advice source, CGPA band, backlog),
Gower distance, hierarchical (Ward-like on Gower) or k-modes, k from 3 to 7, choose by silhouette and
interpretability. Report cluster size as the persona's prevalence ("about 27% of respondents, n = 41").
Runner-up: latent class analysis. It lost because N of about 150 is too small for reliable class enumeration,
and it needs tooling and expertise the team does not have this month. If N exceeds 300, run LCA as a robustness
check only.

Layer B - 60-100 **simulation personas** (JSON seed profiles + scripted event streams). These are not invented
one by one. They are generated from a **persona grid** whose axes come from Layer A and whose level frequencies
come from the survey marginals, with an explicit edge-case overlay. This answers Chapman and Milham (each persona
has a stated prevalence and falsifiable attributes) and Friess (personas are executable test fixtures that run on
every build, so they cannot be ignored).

### 2.3 Persona grid (axes and levels)

| Axis | Levels | Source of weights |
|---|---|---|
| Programme x goal | chem->SWE, chem->core, prog2->own-field, prog3->data/ML, any->higher studies, any->civil services, any->startup | survey Q2 x Q4 |
| Semester at start | 3, 5, 7 | fixed design choice |
| Academic band | CGPA below 6.5, 6.5-8, above 8 | survey Q3 |
| Backlogs | 0, 1, 2+ | survey Q3 |
| Prior goal-skill | none, self-declared only, assessed | survey Q12 |
| Weekly hours available | 3, 6, 10, 15 | survey Q10 |
| Adherence (share of plan done) | 0.4, 0.7, 0.9 | survey Q11 |
| Goal stability | stable, switches once (sem 5), vague at start | survey Q5 |
| Interest vs evidence | aligned, interest above evidence, evidence above interest | interviews |
| Eligibility margin | comfortably eligible, within 0.1 CGPA of a cut-off, ineligible | rules data |
| Preferences | credit cap, "not together" pair, none | interviews |
| Behaviour toward advice | accepts, overrides, asks for impossible plan | interviews |
| Adversarial | none, off-topic, prompt injection | design choice |

Sizing: about 30 for chem->SWE, 30 for chem->core, 15 for the third programme, 15 across higher studies / civil
services / startup = 90. Do not take the full factorial; use a **pairwise (all-pairs) covering design** so every
pair of levels across axes appears at least once, then add 10-15 hand-written edge cases. Each persona carries an
event script per semester (quiz scores, attempts, time spent, missed weeks, admin-injected course, goal change).

Benchmark pattern: **paired personas**. Same profile, two scripts (strong vs weak mid-semester quiz). Assert
directional (metamorphic) properties: weak script -> more remediation items, later milestone dates, never fewer
prerequisites; strong script -> acceleration or unchanged; both -> zero constraint violations.

### 2.4 Persona template (research persona, one page)

```
ID / name (fictional) / one-line archetype
Prevalence: 27% of survey (n = 41 of 152), cluster C2          [S:cluster]
Context: programme group, semester, CGPA band, backlogs        [S:Q1-Q3]
Goal and stability: stated goal; changed once in sem 4         [S:Q4,Q5]
Job to be done: "When ..., I want to ..., so I can ..."        [I:P03,P07]
Current behaviour: advice sources, hours/week, plan history    [S:Q7,Q10,Q11]
Evidence profile: grades (strong evidence), assessed skills,
  self-declared skills (weak evidence)                         [S:Q12][A]
Pains (top 3, each with a quote)                               [I:P03 "..."]
Constraints: credit cap, timetable, eligibility margin         [S:Q9][rules]
Success looks like: observable outcome in 4 weeks / 1 semester [I]
What makes them quit the product                               [S:Q14]
Linked requirements: R-03, R-07, R-11
Linked simulation personas: SIM-012 ... SIM-019
Assumptions not yet evidenced (to be tested in pilot)          [A]
```
Provenance tags: [S:Qn] survey question with % and n; [I:Pnn] interview ID; [A] assumption; [rules] academic
regulation source. A persona with more than a third of its lines tagged [A] is not ready to drive requirements.

---

## 3. Requirements prioritisation and acceptance criteria

### 3.1 Decision
**MoSCoW as the gate, a rubric-weighted RICE score to order items inside each bucket, a user-story map on the
six-stage loop as the layout, and Gherkin acceptance criteria that are executed against the simulation personas.**
Runner-up: Kano survey. It lost because it costs two survey questions per feature (functional + dysfunctional),
needs a decent N per feature, and the "must-be" set is already dictated by the brief and organiser
clarifications. Use a Kano-lite most/least question (survey Q13) only to pick one or two delighters.

- MoSCoW (Dai Clegg, 1994; used in DSDM): Must / Should / Could / Won't-this-time. Known weakness: no way to rank
  within a bucket and little rationale for must-vs-should. That is exactly what the score fixes.
- RICE (Sean McBride, Intercom, 2018): Reach x Impact x Confidence / Effort; Impact 3 / 2 / 1 / 0.5 / 0.25;
  Confidence 100% / 80% / 50%; Effort in person-months.
- Adaptation for a judged prototype ("rubric-weighted RICE"):
  score = (rubric points touched) x Impact x Confidence / Effort(person-days)
  where "rubric points touched" replaces Reach (e.g. a constraint checker touches Personalisation 15 +
  Adaptation 15 + Engineering 10 = 40). Confidence is 100% if backed by survey/interviews AND an organiser
  clarification, 80% if one of them, 50% if assumption.
- MUST rule: anything named in the hard constraints or organiser clarifications, or needed for a judge to run the
  demo, is Must regardless of score.
- Story map backbone: Assess -> Personalise -> Learn -> Practise -> Adapt -> Demonstrate mastery (+ Explain/Chat
  and Admin as cross-cutting rows). Three horizontal slices: Slice 1 walking skeleton (one persona end to end,
  week 1); Slice 2 judge-proof (constraints, admin re-processing, determinism, persona suite, weeks 2-3);
  Slice 3 delight (week 4, only if Slice 2 is green).
- Gherkin (Cucumber reference): Given = initial context, When = event/action, Then = expected outcome;
  Scenario Outline runs the same scenario with a table of values - use the persona table as the Examples table.

### 3.2 Worked pattern: prioritised requirements with acceptance criteria

| ID | User story | Source | MoSCoW | Rubric pts | I | C | Effort (pd) | Score |
|---|---|---|---|---|---|---|---|---|
| R-01 | As a student I get a multi-semester plan that violates no rule | brief; clar. (f) | Must | 40 | 3 | 1.0 | 8 | 15.0 |
| R-02 | Every recommended item exists in the catalogue and cites its code | clar. (e) | Must | 30 | 3 | 1.0 | 3 | 30.0 |
| R-03 | Grading the same answer repeatedly gives the same score | clar. (d) | Must | 25 | 3 | 1.0 | 5 | 15.0 |
| R-04 | An admin edit is reflected from my next question | clar. (f); hard constraint | Must | 25 | 3 | 1.0 | 4 | 18.8 |
| R-05 | Short adaptive diagnostic (12 items or fewer) sets my starting point | rubric Mastery | Must | 30 | 2 | 0.8 | 6 | 8.0 |
| R-06 | Plan changes after new evidence and tells me what changed and why | rubric Adaptation | Must | 30 | 3 | 0.8 | 6 | 12.0 |
| R-07 | When my request is impossible I am told why and offered the best valid option | rubric Adaptation | Must | 15 | 2 | 1.0 | 3 | 10.0 |
| R-08 | The buddy surfaces a gap between my stated goal and my evidence, and I choose | brief 4; interviews | Must | 30 | 2 | 0.8 | 4 | 12.0 |
| R-09 | I can enter each semester's courses, credits and grades by hand | clar. (i) | Must | 15 | 2 | 1.0 | 2 | 15.0 |
| R-10 | Side question is answered, then the chat returns to the plan | rubric UX | Should | 15 | 2 | 0.8 | 3 | 8.0 |
| R-11 | Weekly plan fits my declared weekly hours and timetable | survey Q10/Q11 | Should | 30 | 2 | 0.8 | 5 | 9.6 |
| R-12 | Timed mock test produces a goal-readiness estimate | brief 4 | Should | 15 | 2 | 0.8 | 6 | 4.0 |
| R-13 | Falling behind uses a visible slack budget; when it is gone the goal is re-discussed | interviews | Should | 30 | 2 | 0.5 | 4 | 7.5 |
| R-14 | Voice mock interview | brief 4 (optional form) | Won't (this time) | 15 | 1 | 0.5 | 10 | 0.8 |
| R-15 | In-browser code runner with test cases | team idea | Could | 15 | 1 | 0.5 | 8 | 0.9 |

(I = Impact, C = Confidence, pd = person-days. Numbers are illustrative; the team re-scores after the survey.)

Acceptance criteria examples:

```gherkin
Feature: Constraint-valid personalised plan  (R-01, R-02)

  Scenario Outline: Plan obeys every rule for every persona
    Given persona <persona_id> is loaded from seed data
    And the student preference "max credits per semester" is <cap>
    When the plan is generated
    Then every semester in the plan has total credits <= <cap>
    And every semester's credits are within the institute minimum and maximum
    And every planned course has all prerequisites completed or planned in an earlier semester
    And every planned course is offered in the semester it is planned for
    And every recommended item has a course or resource code present in the catalogue
    And no planned learning item targets only skills whose verified mastery is at or above threshold
    And the plan verifier reports 0 violations

    Examples:
      | persona_id | cap |
      | SIM-001    | 22  |
      | SIM-014    | 18  |
      | SIM-037    | 26  |

Feature: Deterministic grading  (R-03)
  Scenario: Same response graded ten times
    Given the question "Q-DS-017" and the stored response "resp-88"
    When the response is graded 10 times
    Then all 10 scores are identical
    And all 10 mastery updates are identical

Feature: Adaptation on evidence  (R-06)
  Scenario Outline: Paired mid-semester outcomes
    Given persona SIM-012 with plan version 1
    When a mid-semester quiz score of <score> on skill "data structures" is recorded
    Then plan version 2 <relation> remediation items for that skill than version 1
    And the milestone date for "timed mock test 1" is <date_change>
    And the change log names the triggering evidence and the rule that fired
    And the plan verifier reports 0 violations

    Examples:
      | score | relation        | date_change   |
      | 35    | contains more   | later or same |
      | 90    | contains fewer  | earlier or same |

Feature: Admin injection  (R-04)
  Scenario: New elective is picked up
    Given persona SIM-020 has a plan with an open elective slot in semester 6
    When an admin adds course "XX-4xx" mapped to a goal skill, offered in semester 6, prerequisites satisfied
    And the student sends any next message
    Then the reply reflects a re-evaluated plan
    And the plan either includes "XX-4xx" or states the rule or ranking reason for excluding it

Feature: Impossible request  (R-07)
  Scenario: Minor below CGPA cut-off
    Given persona SIM-044 has CGPA 0.1 below the minor eligibility cut-off
    When the student asks to add that minor
    Then the reply states it is not possible now and cites the rule and its source
    And the reply offers the best valid alternative from the catalogue
    And the plan is unchanged

Feature: Interest-evidence gap  (R-08)
  Scenario: Stated goal diverges from tested evidence
    Given persona SIM-031 states goal "SWE placement" with deadline in 2 semesters
    And 2 or more assessed attempts on goal-critical skills leave verified mastery below threshold
    And required progress rate exceeds 1.5 times the observed rate
    When the student opens the chat
    Then the buddy states the evidence, the projection, and at least 3 options
    And asks the student to choose, and records the decision with a plan version
    And the message contains no ability-labelling phrases from the banned list

Feature: Robustness  (Engineering)
  Scenario: LLM timeout
    Given the LLM provider does not respond within the timeout
    When the student asks "what should I do this week?"
    Then a templated answer built from the stored plan is returned within the latency budget
```

---

## 4. Product success metrics

### 4.1 Evidence
- HEART (Rodden, Hutchinson, Fu, CHI 2010; PDF read): Happiness, Engagement, Adoption, Retention, Task success,
  contrasted with PULSE (Page views, Uptime, Latency, Seven-day active users, Earnings). Process:
  Goals -> Signals -> Metrics. The paper says it is not always appropriate to use every category and that
  engagement may not be meaningful when use is expected; raw counts should be normalised to ratios/averages.
- Oreopoulos and Petronijevic (2019, NBER WP 26059): five years, nearly 25,000 students, three campuses; online
  and text-message coaching improved some mental-health and study-time measures but had NO significant effect on
  academic outcomes; students study 5-8 hours/week less than they plan. Implication: engagement and "planned
  hours" are not success; verified skill gain is. Also: plan for the planning fallacy (budget 60-70% of declared
  hours).
- Bettinger and Baker (NBER WP 16881, 2011; later EEPA 2014): randomised individual coaching (goal clarification,
  linking daily activity to goals, time management) raised persistence during treatment and one year after.
  (Effect size not on the abstract page; about 5 points, memory, unverified.)
- Chaturapruek, Dee, Johari, Kizilcec, Stevens (2018, L@S): a data-driven course-planning tool LOWERED GPA by
  0.28 SD on average; a second experiment tied the harm to access to course grade information. Implication:
  a guardrail metric on GPA risk, and do not rank courses by historical grade leniency.
- SUS (Sauro, MeasuringU, 2011): 10 items, 5 options; odd items minus 1, even items 5 minus response, sum x 2.5;
  average 68 (about 500 studies); above 80.3 is an A (top 10%); usable with very small samples but report a
  confidence interval.
- Think-aloud (Nielsen 2012): recruit representative users, give representative tasks, stay quiet; cheap, robust,
  flexible; downsides: unnatural, filtered statements, facilitator bias.

### 4.2 Decision: north-star metric
**Verified readiness gain per active student per 4 weeks** = change in the goal-readiness index, where the index
is the weighted share of goal-required skills whose mastery is backed by TESTED evidence (quiz, timed test,
project checkpoint), not by completion or self-report.
Why: it is the only candidate that encodes the brief's distinction between "completed" and "demonstrated
proficiency", cannot be raised by chatting more, and is computable in simulation.
Runner-up: 4-week plan adherence. It lost because it rewards easy plans and compliance, and the nudging
literature shows activity gains without outcome gains. Adherence stays as the main leading input.
Rejected: daily active users / chat turns (PULSE-style, ambiguous).

### 4.3 Metric tree

```
NORTH STAR: verified readiness gain per active student per 4 weeks
|
+- Activation (leading)
|    time to first valid plan (median, minutes and chat turns)
|    diagnostic completion rate; diagnostic length (items)
|    share of profile items with a recorded source and reliability weight
|
+- Plan quality (leading, deterministic, measured on persona suite)
|    constraint-violation rate (target 0)
|    catalogue-grounding rate (target 100%)
|    redundancy rate: share of items on already-mastered skills (target 0)
|    explanation coverage: share of plan items with a stated reason
|
+- Adherence (leading -> lagging)
|    week-1 adherence; 4-week adherence (planned items completed / planned)
|    weekly return rate; planned-vs-actual hours ratio
|
+- Mastery evidence (lagging)
|    diagnostic re-test improvement on targeted skills
|    mastery velocity: skills moved to verified per 4 weeks
|    timed mock-test score trend; project checkpoint pass rate
|    grading repeatability (identical on re-run, target 100%)
|
+- Adaptation quality (measured on paired personas)
|    directional correctness: share of paired scenarios where the plan moved the right way
|    stability: share of no-new-evidence re-runs with identical plan (target 100%)
|    time to re-plan after evidence or admin edit (next message)
|    gap-surfacing recall on mismatch personas; false alarms on aligned personas
|    impossible-request handling: correct refusal + valid alternative rate
|
+- Happiness (pilot)
|    usefulness rating per recommendation (thumbs or 1-5)
|    "I would follow this plan" (1-5); SUS (report mean and CI)
|
GUARDRAILS (must not get worse)
     planned weekly workload <= declared available hours (P95)
     credits per semester within cap; CGPA-risk flag rate (heavy load given to low-CGPA or backlog students)
     backlog-clearance never deprioritised below optional goal items
     student overrides honoured or explained (100%)
     ability-labelling or discouraging phrases in messages (0)
     LLM tokens per session; P95 latency; fallback (LLM-down) rate; off-topic/injection containment rate
```

HEART mapping (Goals -> Signals -> Metrics):

| Category | Goal | Signal | Metric |
|---|---|---|---|
| Happiness | Student trusts the plan | rating after a plan or re-plan | mean usefulness; SUS |
| Engagement | Student works the plan, not the chat | planned items done | 4-week adherence (per student average) |
| Adoption | A new student gets value in one sitting | first valid plan created | time to first plan; diagnostic completion |
| Retention | Student comes back each week | weekly check-in | week-over-week return rate |
| Task success | The plan is right and mastery is real | verifier passes; tested evidence | violation rate; verified readiness gain |

### 4.4 Evaluating with no real usage
1. **Simulation (primary, automated, every build)**: 60-100 personas x scripted multi-semester events. Report
   plan-quality and adaptation-quality metrics as a table per persona class (beginner / intermediate / strong;
   edge cases). Use paired scripts for directional tests and repeated runs for determinism.
2. **Pilot (secondary, one week)**: two rounds of 5 think-aloud sessions, at least 3 students from each of the
   beginner / strong groups across the two rounds. Tasks: (i) get a plan for your real goal, (ii) enter last
   semester's grades, (iii) take the diagnostic, (iv) ask for something impossible, (v) ask a side question and
   come back. Measure task success, time to first plan, errors, SUS, and "would follow this plan". Fix between
   rounds.
3. **Optional 2-week diary** with 10-15 volunteers for week-1 and week-2 adherence. Be honest in the report that
   4-week adherence and re-test improvement are DESIGNED metrics with simulated values, not observed outcomes.

---

## 5. Weighing and communicating conflicting signals (stated interest vs evidence)

### 5.1 Evidence
- Zell and Krizan (2014, Perspectives on Psychological Science): meta-synthesis of 22 meta-analyses; mean
  correlation between self-evaluated and measured ability r = .29 (SD .11; range .09 to .63); higher when the
  self-evaluation is domain-specific and the task is objective and familiar. -> Self-declared skill is weak
  evidence; ask specific, behavioural self-ratings ("I can implement BFS without notes") not global ones.
- Nye, Su, Rounds, Drasgow (2012, Perspectives on Psychological Science): 60 studies, about 568 correlations;
  interests are related to performance and persistence in work and academic settings, and interest-environment
  congruence predicts better than interest scores alone. -> Interest is real evidence about persistence and fit,
  not about current proficiency. Keep it; do not average it with skill.
- Kluger and DeNisi (1996, Psychological Bulletin): 607 effect sizes, 23,663 observations; feedback improves
  performance on average (d = .41) but over one-third of feedback interventions DECREASED performance;
  effectiveness falls as feedback moves attention from the task toward the self. -> Task-level wording only.
- Rattan, Good, Dweck (2012, J. Experimental Social Psychology; metadata verified, abstract not opened):
  "It's ok - not everyone can be good at math": comfort-oriented feedback from instructors holding a fixed view
  of ability demotivates students. -> Never console by lowering the bar or steering away on ability grounds.
- Yeager et al. (2014, JEP: General): "wise feedback" (high standards + assurance the student can reach them)
  increased essay revision and quality in three field experiments. -> Message template below.
- Yeager et al. (2019, Nature): a short (under one hour) online growth-mindset intervention improved grades among
  lower-achieving students in a nationally representative US sample. Sisk et al. (2018, Psychological Science):
  two meta-analyses (k = 273, N = 365,915; k = 43, N = 57,155) found overall effects weak, with some benefit for
  low-SES / at-risk students. -> Use growth framing in wording, but do not build a "mindset module" or claim it
  moves grades.
- Self-determination theory: Leach and Patall (2016, NACADA Journal), longitudinal, 145 undecided students:
  need-supportive advising at the start of the year predicted greater autonomy and competence in choosing a major
  by year end. Bureau et al. (2022, Review of Educational Research): 144 studies, 79,000+ students; teacher
  autonomy support is the stronger predictor of need satisfaction; competence is the strongest predictor of
  self-determined motivation. Howard et al. (2021): 344 samples, 223,209 participants; identified regulation is
  highly related to persistence; external regulation is not associated with performance or persistence and is
  associated with lower well-being. -> The student decides; the system informs, offers options and a rationale.

### 5.2 Decision: two ledgers, one gap rule, one message pattern
1. **Never merge interest and proficiency into one score.** Keep an interest ledger (what the student wants;
   source: stated, with behavioural corroboration such as voluntary time spent) and a proficiency ledger
   (grades and assessed results strong; self-declared weak until tested). Interest selects the goal; proficiency
   selects the starting point, the timeline and the feasibility statement.
   Runner-up: a single weighted "fit score". It lost because it hides the disagreement the brief wants surfaced
   and invites the system to overrule the student silently.
2. **Gap rule (deterministic).** Surface a gap only when all hold: (a) at least 2 assessed attempts on
   goal-critical skills, (b) verified mastery below threshold on them, (c) required progress rate to the goal
   deadline exceeds k times the observed rate (start with k = 1.5). Also the reverse gap: evidence strong in an
   area the student has not named (offer, do not push).
3. **Slack budget instead of endless re-planning.** Every goal with a date carries buffer weeks. Missed work is
   first absorbed by re-scheduling inside the buffer (at most 2 silent re-schedules per module); then by dropping
   items tagged optional; when buffer is zero the system stops silently adjusting and opens a goal-reassessment
   conversation with a projection. This answers "we cannot keep adjusting forever".
4. **Message pattern (wise + autonomy-supportive, task-level):**
   Evidence ("On 3 timed sets on recursion you solved 4 of 15") ->
   Standard ("The placement-readiness bar in this plan is 11 of 15") ->
   Projection ("At the current rate you reach it about 7 weeks after your target date") ->
   Assurance tied to an action ("Students who close this gap usually do it with X hours/week on Y; that is
   reachable if ...") ->
   Options (A keep goal, add hours / B keep goal, move date or narrow role set / C add a parallel track that
   keeps core options open / D reassess goal) -> Ask -> Record the choice as a plan version with reason.
   Banned: ability labels ("weak student", "not suited"), consolation that lowers the bar, unexplained refusals.
5. Do not display historical grade distributions as a course-selection aid (Chaturapruek et al. 2018).

---

## 6. Published data on Indian engineering students (secondary evidence) - what was actually opened

| Source | What it gives | Limits |
|---|---|---|
| Loyalka et al. 2021, Nature Human Behaviour 5(7):892-904 | Longitudinal data on tens of thousands of CS and EE students in China, India, Russia, US; students in India show no critical-thinking gains over four years but do gain academic skills in the first two years | Abstract only; CS/EE only; not about career intent |
| Loyalka et al. 2019, PNAS 116(14):6732-6736 | US CS seniors outperform seniors in China, India, Russia by 0.76-0.88 SD; comparable to seniors at elite institutions in those countries | Pooled comparison, not India-specific number |
| Blom and Saeki 2011, World Bank PRWP 5640 | 64% of employers hiring fresh engineering graduates are only somewhat satisfied or worse; largest gaps in higher-order thinking skills; soft skills rated very important | 2011; employer-side; RePEc record opened, not the paper |
| Gokuladas 2010, Career Development International | 560 engineering students with multiple offers from four software-services firms; first-career choice driven more by intrinsic than extrinsic/interpersonal reasons; differs by branch and location | Three South Indian colleges; software-services context |
| A student-media senior survey at one IIT, 2008 edition (insightiitb.org) | 301 respondents (184 B.Tech, 117 dual degree); 43% wanted a job at entry; at graduation 68% were taking jobs, "split equally between tech and non-tech"; MS-PhD 18%, about 10 points lower than at entry | 2008; informal; one institute |
| Same outlet, 2026 edition (seniorsurvey2026.insightiitb.org) | 144 respondents of 2,400+ graduating; asks about redoing branch selection, when plans were figured out, whose plan it is, importance of interest/skill alignment, where learning actually came from; 25.5% "not fixed yet" on where they are heading | Results are in chart images that could not be machine-read; page itself says the sample is too small for significance |

Assessment: there is NO strong, recent, citable dataset here on "branch vs career mismatch", "sources of advice"
or "elective discovery" for Indian engineering undergraduates. What exists supports three framing claims only:
(1) plans shift substantially between entry and graduation; (2) a large share of jobs taken are outside the
branch's technical field; (3) employers and assessments find skill gaps despite degree completion - i.e.
"completed" is not "proficient". Everything specific must come from the team's own survey. The 2026 senior-survey
question list is a useful model for wording. A team member should open its charts by hand and transcribe numbers.

---

## 7. Deliverables

### 7.1 Survey instrument outline (15 questions, under 6 minutes)

Consent screen (purpose, anonymous, voluntary, 18+, deletion date).

A. Behaviour and context first
1. Which year are you in? (single choice)
2. Which programme group? (grouped list; "prefer not to say")
3. Current CGPA band, and number of active backlogs (two short single-choice items on one screen)
4. What is your main goal after graduating, as of today? (single: software job / core-branch job / data-ML /
   finance-consulting / higher studies in India / higher studies abroad / civil services / start-up / undecided /
   other) [randomise order, "undecided" and "other" fixed last]
5. Has that goal changed since you joined? (no / once / more than once) -> if changed: in which semester?
6. Two separate 1-5 scales: "How sure are you about this goal?" and "How prepared do you feel for it today?"

B. Last real decision (jobs to be done)
7. Think of the LAST time you chose an elective, minor or optional course. Which of these did you actually use?
   Pick up to three. (seniors / friends in my batch / faculty adviser / official course page or bulletin /
   timetable-slot fit / reputation for grading / professor reputation / relevance to my goal / online forums /
   I did not really choose)
8. Looking back, how well did that choice serve you? (1-5) and one optional line: "what do you wish you had known?"
9. Have you ever found out too late about a rule that affected your plan? (prerequisite / credit limit / CGPA
   cut-off for a minor or programme / slot clash / online-course credit rules / never happened)

C. Self-study reality
10. LAST WEEK, about how many hours did you spend on goal-related preparation outside coursework?
    (0 / 1-3 / 4-7 / 8-14 / 15+)
11. The last time you made a study plan for this goal, how long did you follow it? (never made one / under a week /
    1-2 weeks / 3-4 weeks / over a month) -> main reasons it broke (up to two: exams and quizzes / too ambitious /
    did not know what to do next / no feedback on progress / lost interest / other commitments / health / it did
    not break)
12. How do you currently judge whether you are ready? (tick all: mock tests or contests / seniors' opinion /
    grades / projects / internships / I do not have a way)

D. Reaction (only now mention the idea, in one neutral sentence)
13. From this list of six things a planning assistant could do, which ONE would help you most and which ONE least?
    (rule-checked semester course plan / weekly plan that fits my timetable / short test to find my level /
    honest estimate of how ready I am / reasons for every suggestion / re-plan when I fall behind)
14. What would make you stop using such a tool? (up to two: wrong information about rules / too much workload /
    generic advice / too many tests / privacy worries / preachy tone / other)
15. Open text: "Describe the last time you felt unsure what to study next or which course to take. What happened?"

Closing: thank-you + link to a SEPARATE interview sign-up form.

Wording checks: no "would you use...", no agree/disagree grids, no "and" joining two ideas, behavioural items
anchored to "last week" / "last time".

### 7.2 Interview guide (30 minutes, jobs-to-be-done style)

Rules for the interviewer: no pitching; ask about specific past events; follow the timeline; ask "what happened
next?" and "what did you do then?"; let silences run; write down exact phrases; two people (one asks, one notes).

0. Consent and warm-up (2 min): purpose, recording, pseudonym. "Which semester are you in, and what does this
   week look like?"
1. The last course decision (8 min): "Tell me about the last time you had to pick an elective or decide on a
   minor. When did you first think about it? Who did you talk to? What did you look at? What nearly made you
   choose differently? What happened after?" Probe: rule surprises, slot clashes, what the adviser did.
2. The goal (6 min): "When did you first decide on [goal]? What was happening then? Has it changed? What made
   you doubt it? Who knows about it?" Probe: push (what is wrong with the current path), pull (what attracts),
   anxiety (what could go wrong), habit (what keeps the old way).
3. The last plan that broke (6 min): "Tell me about the last study plan you made. Show me if you still have it.
   Which week did it stop? What did you do the day you fell behind? What did you drop first?"
4. Knowing where you stand (4 min): "How did you last find out you were better or worse at something than you
   thought? What did you do with that?" Probe: reaction to hard feedback; who is allowed to say it.
5. Concept reaction, LAST (3 min): show one screenshot or describe in one sentence. "What would you expect it to
   do? What would make you distrust it? What should it never do?"
6. Wrap (1 min): "What should I have asked?" Thank; no promises.

After each interview (10 min, same day): fill a one-page snapshot - situation, job statement, 3 quotes, forces,
surprises, edge cases for the simulator.

### 7.3 Persona template - see section 2.4. Simulation persona JSON sketch:

```json
{
  "id": "SIM-031",
  "class": "chem_to_swe/intermediate/interest_above_evidence",
  "provenance": {"cluster": "C2", "survey_weight": 0.11, "interviews": ["P03","P07"], "assumptions": ["adherence"]},
  "profile": {"programme": "PROG-A", "semester": 5, "cgpa": 7.1, "backlogs": 0,
              "goal": {"text": "software placement", "deadline_semester": 7, "stability": "stable"},
              "weekly_hours": 6, "preferences": {"max_credits": 22, "not_together": [["XX-301","XX-305"]]}},
  "evidence": [{"item": "grade:XX-102", "value": "B", "source": "transcript", "reliability": "strong"},
               {"item": "skill:python", "value": "intermediate", "source": "self", "reliability": "weak"}],
  "behaviour": {"adherence": 0.6, "override_rate": 0.2},
  "script": [{"week": 6, "event": "quiz", "skill": "data_structures", "score": 35, "attempts": 2, "minutes": 50},
             {"week": 9, "event": "missed_week"},
             {"semester": 6, "event": "admin_add_course", "course": "XX-4xx"}],
  "expected": {"gap_surfaced_by_week": 10, "violations": 0, "direction_after_quiz": "more_remediation"}
}
```

### 7.4 Requirements table pattern - see section 3.2.
### 7.5 Metric tree - see section 4.3.

---

## 8. One-week research calendar (sized for 2 people part-time)

| Day | Activity |
|---|---|
| 1 | Draft survey + interview guide; pilot on 5 students (think-aloud on the questionnaire); fix wording; freeze |
| 2 | Launch survey through quota channels; schedule 12 interviews; ask about ethics/dean clearance |
| 3-4 | 8 interviews; daily snapshot write-ups; monitor quotas and close full cells |
| 5 | 4 interviews; survey closes at night |
| 6 | Tables + CIs; clustering; affinity map; draft 5-6 research personas with provenance tags |
| 7 | Persona grid weights -> generate simulation personas; requirements re-scored; one-page findings |

---

## 9. Source list (all opened unless marked)

- Nielsen 2000, Why You Only Need to Test with 5 Users: https://www.nngroup.com/articles/why-you-only-need-to-test-with-5-users/
- Faulkner 2003 (Europe PMC record): https://link.springer.com/article/10.3758/BF03195514
- Nielsen 2012, Thinking Aloud: https://www.nngroup.com/articles/thinking-aloud-the-1-usability-tool/
- Sauro 2011, Measuring Usability with SUS: https://measuringu.com/sus/
- Rodden, Hutchinson, Fu 2010 (PDF read): https://research.google/pubs/measuring-the-user-experience-on-a-large-scale-user-centered-metrics-for-web-applications/ ; https://research.google.com/pubs/archive/36299.pdf
- Pew Research, Writing Survey Questions: https://www.pewresearch.org/writing-survey-questions/
- Guest, Bunce, Johnson 2006: https://doi.org/10.1177/1525822X05279903 (abstract via OpenAlex)
- Salminen et al. 2020: https://doi.org/10.1145/3313831.3376502 (Semantic Scholar record)
- Chapman and Milham 2006: https://doi.org/10.1177/154193120605000503 (abstract via OpenAlex)
- Friess 2012: https://doi.org/10.1145/2207676.2208572 (abstract via OpenAlex)
- McGinn and Kotamraju 2008: https://doi.org/10.1145/1357054.1357292 (abstract via OpenAlex)
- Weller, Bowen, Faubert 2020: https://doi.org/10.1177/0095798420930932 (abstract via OpenAlex)
- Nylund-Gibson and Choi 2018: https://doi.org/10.1037/tps0000176 (metadata only)
- McBride 2018, RICE: https://www.intercom.com/blog/rice-simple-prioritization-for-product-managers/
- MoSCoW: https://en.wikipedia.org/wiki/MoSCoW_method (secondary; DSDM page 404)
- Kano model: https://en.wikipedia.org/wiki/Kano_model (secondary)
- Gherkin reference: https://cucumber.io/docs/gherkin/reference/
- Christensen et al. 2016, HBR: https://hbr.org/2016/09/know-your-customers-jobs-to-be-done (intro only)
- Amplitude North Star Playbook: https://amplitude.com/books/north-star (landing page only)
- Oreopoulos and Petronijevic 2019: https://www.nber.org/papers/w26059
- Bettinger and Baker 2011: https://www.nber.org/papers/w16881
- Chaturapruek et al. 2018: https://doi.org/10.1145/3231644.3231668 (Semantic Scholar record)
- Zell and Krizan 2014: https://doi.org/10.1177/1745691613518075 (Europe PMC record)
- Nye et al. 2012: https://doi.org/10.1177/1745691612449021 (Europe PMC record)
- Kluger and DeNisi 1996: https://doi.org/10.1037/0033-2909.119.2.254 (abstract via OpenAlex)
- Rattan, Good, Dweck 2012: https://doi.org/10.1016/j.jesp.2011.12.012 (metadata only)
- Yeager et al. 2014: https://doi.org/10.1037/a0033906 (Europe PMC record)
- Yeager et al. 2019: https://www.nature.com/articles/s41586-019-1466-y (Europe PMC record)
- Sisk et al. 2018: https://doi.org/10.1177/0956797617739704 (Europe PMC record)
- Leach and Patall 2016: https://doi.org/10.12930/NACADA-15-035 (abstract via OpenAlex)
- Bureau et al. 2022: https://doi.org/10.3102/00346543211042426 (Europe PMC record)
- Howard et al. 2021: https://doi.org/10.1177/1745691620966789 (Europe PMC record)
- Lent, Brown, Hackett 1994: https://doi.org/10.1006/jvbe.1994.1027 (metadata only)
- Loyalka et al. 2021: https://www.nature.com/articles/s41562-021-01062-3 (Europe PMC record)
- Loyalka et al. 2019: https://doi.org/10.1073/pnas.1814646116 (Europe PMC record)
- Blom and Saeki 2011: https://ideas.repec.org/p/wbk/wbrwps/5640.html
- Gokuladas 2010: https://doi.org/10.1108/13620431011040941 (abstract via OpenAlex)
- Senior survey 2008: https://insightiitb.org/volume-10-4-where-are-we-headed/
- Senior survey 2026: https://seniorsurvey2026.insightiitb.org/ (text only; charts unread)
