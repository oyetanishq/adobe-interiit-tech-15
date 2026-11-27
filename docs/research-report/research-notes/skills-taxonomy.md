# Track: Skill taxonomy, goal-to-skill maps, prerequisite graph

Date of research: 2026-11-12. All URLs below were opened in this session unless marked NOT OPENED.

Research-process caveat: the shared web-search budget for this session ran out after 6 searches
(of the planned 10-15). Everything after that was done by opening known primary URLs directly.
Gaps caused by this are listed in section 11. Nothing below is cited from memory without a flag.

---------------------------------------------------------------------------------------------------

## 0. Decisions in one screen

| Decision | Pick | Runner-up and why it lost |
|---|---|---|
| Backbone | Own compact taxonomy authored from the institute syllabi, with crosswalk IDs to open frameworks | Adopting ESCO wholesale: far too large and too coarse for DSA / ChemE topics, not aligned to modules |
| Crosswalk targets | CS2023 KA codes (SWE), GATE CH section numbers (ChemE), O*NET-SOC codes (occupations), ESCO URIs (optional), Washington Accord WA1-WA11 (transversal) | SFIA / SWEBOK / Lightcast / roadmap.sh: licence blocks redistribution in a shipped seed file |
| Granularity | 3 tiers: 8 domains > 30 skills > 150-200 topics (4-8 per skill). Mastery tracked per topic, rolled up to skill | Flat 30-skill list: too coarse to drive quizzes or "topics repeatedly missed" |
| Level scale | 5-point 0-4, Bloom-derived, each level defined by the evidence type that proves it | SFIA 7 levels: levels 5-7 are organisational responsibility, plus licence; Dreyfus: not testable |
| Goal -> skills | Rule-based triangulation over 3 source classes, stored as rows with source ids | LLM-written "what does an SWE need" list: not traceable, not reproducible |
| Course -> skill | Derived by aggregation from module -> topic tags (the only hand-verified primitive) | Tagging courses directly with skills: cannot be audited, no weights |
| Tagging method | Offline: embedding shortlist -> LLM picks from CLOSED topic list with quoted span -> 2 human annotators | Free-text LLM skill generation: 35-56 percent agreement with experts in the literature |
| Prereq graph | Catalogue course prereqs (hard) + module order (soft) + LLM pairwise proposals with human check (soft) | Learning prereqs from student data: no data exists |
| Runtime | Graph and maps are frozen seed data. No LLM builds graph edges at runtime | Runtime LLM graph extraction: non-deterministic, violates organiser clarification (d) |
| Third programme | The programme that owns the CS minor / CS electives (CSE or equivalent) | A second core branch (e.g. Mechanical): adds 10+ new skills and no reuse |

---------------------------------------------------------------------------------------------------

## 1. Frameworks: what each one is, licence, how to get it

### 1.1 Usable in shipped seed data

**ESCO (European Commission), v1.2.1, last update 10/12/2025**
- Licence (FAQ, opened): "the ESCO classification can be downloaded, used, reproduced and reused for
  any purpose and by any interested party free of charge" under Commission Decision 2011/833/EU.
  Conditions: acknowledgement statement "This service uses the ESCO classification of the European
  Commission." and "Any modified or adapted version of ESCO must be clearly indicated as such."
- Download: https://esco.ec.europa.eu/en/use-esco/download - formats RDF, TTL, ODS, CSV, XML, JSON-LD;
  CSV per language; requires entering an email to receive the link. Versions v1.0.3 to v1.2.1.
- API: hosted web service plus a downloadable local API (EUPL 1.2). Not usable at runtime (no
  outbound calls), so use the CSV at build time only.
- Use: optional crosswalk column `esco_uri` for transversal and digital skills. Do not adopt its
  hierarchy. ESCO skill count was NOT verified in this session.
- https://esco.ec.europa.eu/en/about-esco/faq

**O*NET 31.0 Database (US Department of Labor)**
- Licence (opened): "the content of the O*NET 31.0 Database is licensed under a Creative Commons
  Attribution 4.0 International License."
- Required attribution: "This page includes information from the O*NET 31.0 Database by the U.S.
  Department of Labor, Employment and Training Administration (USDOL/ETA). Used under the CC BY 4.0
  license. O*NET(R) is a trademark of USDOL/ETA." A modified-use variant adds that USDOL/ETA "has not
  approved, endorsed, or tested these modifications."
- The CC BY licence covers the downloadable database files only, not all site content.
- Use: occupation anchors for goals. 15-1252.00 Software Developers (67 technology-skill categories,
  152 Hot Technologies, 30 In-Demand; Job Zone Four; 85 percent of respondents say a bachelor's is
  required). 17-2041.00 Chemical Engineers (tasks: develop safety procedures, troubleshoot processes,
  monitor and analyse process data, evaluate equipment/processes, design equipment layout; tech
  skills MATLAB, AutoCAD, SQL, C/C++, Excel; knowledge: Engineering and Technology, Chemistry,
  Mathematics, Design, Physics; Job Zone Four; 91 percent bachelor's).
- Caveat: US labour market, not India. Use as one of three source classes, never alone.
- https://www.onetcenter.org/license_db.html
- https://www.onetonline.org/link/summary/15-1252.00
- https://www.onetonline.org/link/summary/17-2041.00

**GATE Chemical Engineering (CH) syllabus (GATE 2026, IIT Guwahati organising institute)**
- Opened the official PDF. Nine sections:
  1. Engineering Mathematics (Linear Algebra, Calculus, Differential Equations, Complex Variables,
     Probability and Statistics, Numerical Methods)
  2. Process Calculations and Thermodynamics
  3. Fluid Mechanics and Mechanical Operations
  4. Heat Transfer
  5. Mass Transfer
  6. Chemical Reaction Engineering
  7. Instrumentation and Process Control
  8. Plant Design and Economics
  9. Chemical Technology
- Use: this IS the ChemE core skill backbone. Section number goes into `xwalk_gate_ch`. Section
  topic lists give the topic tier almost verbatim (cite as fact with source, re-word the topic names).
- Re-check against the GATE 2027 syllabus before freeze: the organising institute changes each year.
- https://gate2026.iitg.ac.in/doc/GATE2026_Syllabus/CH_2026_Syllabus.pdf

**CS2023 (ACM / IEEE-CS / AAAI Computer Science Curricula 2023)**
- Opened the Body of Knowledge PDF. 17 knowledge areas, 162 knowledge units, 270 CS-core hours:

  | Code | Knowledge area | KUs | CS core h | KA core h |
  |---|---|---|---|---|
  | AI | Artificial Intelligence | 12 | 12 | 18 |
  | AL | Algorithmic Foundations | 5 | 32 | 32 |
  | AR | Architecture and Organization | 11 | 9 | 16 |
  | DM | Data Management | 13 | 10 | 26 |
  | FPL | Foundations of Programming Languages | 22 | 21 | 19 |
  | GIT | Graphics and Interactive Techniques | 12 | 4 | 70 |
  | HCI | Human-Computer Interaction | 6 | 8 | 16 |
  | MSF | Mathematical and Statistical Foundations | 5 | 55 | 145 |
  | NC | Networking and Communication | 8 | 7 | 24 |
  | OS | Operating Systems | 14 | 8 | 13 |
  | PDC | Parallel and Distributed Computing | 5 | 9 | 26 |
  | SDF | Software Development Fundamentals | 5 | 43 | - |
  | SE | Software Engineering | 9 | 6 | 21 |
  | SEC | Security | 7 | 6 | 35 |
  | SEP | Society, Ethics, and the Profession | 11 | 18 | 14 |
  | SF | Systems Fundamentals | 9 | 18 | 8 |
  | SPD | Specialized Platform Development | 8 | 4 | - |
  | | Total | 162 | 270 | n/a |

- Licence: no open-licence grant found on csed.acm.org. A search summary (not an opened page)
  reports a 2024 copyright notice by ACM, IEEE and AAAI with permissions contacts. Treat as
  all-rights-reserved: reference KA CODES and hour counts as cited facts, do not copy topic text.
- The CS-core hours give a defensible, citable weight for the SWE goal profile (section 5).
- The CS2023 skill-level vocabulary (Explain / Apply / Evaluate / Develop) is recalled from memory;
  the pages opened in this session did not show it. Verify in section 3 of the report before quoting.
- https://csed.acm.org/wp-content/uploads/2024/04/3.1-Body-of-Knowledge-1.pdf
- https://csed.acm.org/final-report/  and  https://dl.acm.org/doi/book/10.1145/3664191 (NOT OPENED)

**Washington Accord graduate attributes (IEA GAPC v2021.1, approved version 4, 21 June 2021)**
- Opened the PDF. WA1 Engineering Knowledge, WA2 Problem Analysis, WA3 Design/development of
  solutions, WA4 Investigation, WA5 Tool Usage, WA6 The Engineer and the World, WA7 Ethics,
  WA8 Individual and Collaborative Team work, WA9 Communication, WA10 Project Management and
  Finance, WA11 Lifelong learning.
- Footer: "(c) Copyright International Engineering Alliance. All rights reserved June 2021."
  So cite codes and short titles only.
- Use: crosswalk for the 3 transversal skills and for civil-services / startup / higher-studies
  competency mapping (WA9 communication, WA10 project management and finance, WA4 investigation).
- https://www.internationalengineeringalliance.org/assets/Uploads/Documents/IEA-Graduate-Attributes-and-Professional-Competencies-2021.1-Sept-2021.pdf

**ABET Criterion 3 student outcomes 1-7 (2025-2026 cycle)** and the Chemical programme criteria
- Outcomes (paraphrased from the opened page): 1 solve complex engineering problems; 2 engineering
  design with public health/safety/societal factors; 3 communicate; 4 ethics and professional
  responsibility; 5 teamwork; 6 experimentation and data analysis; 7 acquire and apply new knowledge.
- Chemical programme criteria: mathematics incl. differential equations and statistics; chemistry and
  physics, some advanced; application to "design, analysis, and control of processes, including
  their associated hazards".
- Use: justification for including Process Safety and Process Control as ChemE core skills, and a
  second crosswalk for transversal skills. WA and ABET overlap; store WA as primary (India is a
  Washington Accord signatory via NBA - recalled, not opened).
- https://www.abet.org/accreditation/accreditation-criteria/criteria-for-accrediting-engineering-programs-2025-2026/

**OSSU computer-science curriculum** - MIT licence (opened LICENSE: "Permission is hereby granted,
free of charge, to any person obtaining a copy"). This is the openly licensed replacement for
roadmap.sh as a SWE learning-path ordering source. https://github.com/ossu/computer-science/blob/master/LICENSE

### 1.2 Do NOT put in seed data

**roadmap.sh / developer-roadmap** - licence file opened (repo now redirects to
nilbuild/developer-roadmap, licence last updated Oct 22, 2025):
"Everything including text and images in this project are protected by the copyright laws. You are
allowed to use this material for personal use but are not allowed to use it for any other purpose
including publishing the images, the project files or the content in the images in any form either
digital, non-digital, textual, graphical or written formats. You are allowed to share the links to
the repository or the website roadmap.sh but not the content ..."
The site FAQ says the same. Verdict: a clickable link is allowed; node lists, orderings and text
are not. A SourceForge mirror labels it MIT - that is wrong, ignore it.
https://github.com/kamranahmedse/developer-roadmap/blob/master/license

**SFIA 9** - free "For personal career development and for the majority of internal use for staff
management"; paid licence for products/services, and "you cannot sub-licence SFIA". Redistribution
to another organisation needs a licence. Verdict: do not embed skill text or level descriptors.
Level names (1 Follow, 2 Assist, 3 Apply, 4 Enable, 5 Ensure/advise, 6 Initiate/influence, 7 Set
strategy/inspire/mobilise) may be mentioned in the report as a comparison only.
https://sfia-online.org/en/about-sfia/licensing-sfia

**SWEBOK Guide v4.0a (2024, minor revision 25 Sep 2025)** - 18 knowledge areas (Requirements,
Architecture, Design, Construction, Testing, Operations, Maintenance, Configuration Management,
Management, Process, Models and Methods, Quality, Security, Professional Practice, Economics,
Computing Foundations, Mathematical Foundations, Engineering Foundations). Terms: made available
"exclusively for your own individual, non-commercial purposes"; public posting, altering and
commercial reuse of significant portions are prohibited; non-profit educational use with full
citation is allowed if not materially altered. Verdict: cite KA names as a reference for the
"Software engineering practice" skill; do not import content.
https://www.computer.org/education/bodies-of-knowledge/software-engineering

**Lightcast Open Skills** - FAQ (opened): "API access is now available on a contract basis";
"We offer an API, rather than a downloadable list"; "Your use of the taxonomy is determined by the
type of license you request." The free-API doc page returned 404 and the full terms were not
retrieved. A search summary says free API access is limited to approved non-profit / public-good
use with about 50 extraction calls a month. Verdict: API-only + contract = unusable offline. Skip.
https://lightcast.io/open-skills/faqs

### 1.3 Not verified this session (search budget exhausted)
- AIChE / IChemE body-of-knowledge or accreditation learning-outcome documents: NOT OPENED.
  GATE CH + ABET chemical programme criteria cover the same ground for this prototype.
- NIH proficiency scale page returned HTTP 403. Krathwohl (2002) page returned HTTP 403.
  Dreyfus (1980) not opened. These are named in the level-scale section as recalled background only.

---------------------------------------------------------------------------------------------------

## 2. Granularity

Three tiers. Only the topic tier is tagged by hand; everything above is aggregation.

```
domain (8)  >  skill (30)  >  topic (150-200, 4-8 per skill)
                                 ^            ^
                           module_topic   question_topic
                     (100-300 modules)   (100+ questions, 1 primary topic each)
```

Why 30 skills: the brief asks for 20-30; 30 fits two deep cases plus a third programme if 5
foundation skills are shared. Why 4-8 topics per skill: a 5-8 question adaptive diagnostic can hit
each skill at least once, and "topics repeatedly missed" needs something finer than a skill.
Minimum question coverage rule: every topic has >= 3 questions across >= 2 levels, else the topic
is marked `assessable=false` and mastery for it can only come from grades.

Proposed skill list (30). Crosswalk in brackets.

Foundation (5, shared by all programmes)
- F1 Engineering mathematics: linear algebra, calculus, differential equations [GATE-CH 1, CS2023 MSF, WA1]
- F2 Probability and statistics [GATE-CH 1, CS2023 MSF]
- F3 Numerical methods and scientific computing [GATE-CH 1]
- F4 Programming fundamentals [CS2023 SDF]
- F5 Discrete mathematics and logic [CS2023 MSF]

Chemical engineering core (11)
- C1 Process calculations: material and energy balances [GATE-CH 2]
- C2 Chemical engineering thermodynamics [GATE-CH 2]
- C3 Fluid mechanics [GATE-CH 3]
- C4 Mechanical operations [GATE-CH 3]
- C5 Heat transfer [GATE-CH 4]
- C6 Mass transfer and separations [GATE-CH 5]
- C7 Chemical reaction engineering [GATE-CH 6]
- C8 Instrumentation and process control [GATE-CH 7]
- C9 Plant design and process economics [GATE-CH 8]
- C10 Chemical technology [GATE-CH 9]
- C11 Process safety and hazard analysis [ABET chemical programme criteria "associated hazards"; O*NET 17-2041.00 task 1]

Software engineering (10)
- S1 Data structures [CS2023 AL, SDF]
- S2 Algorithms and complexity [CS2023 AL]
- S3 Object-oriented programming and design [CS2023 FPL, SDF]
- S4 Databases and SQL [CS2023 DM]
- S5 Operating systems [CS2023 OS]
- S6 Computer networks [CS2023 NC]
- S7 Software engineering practice: version control, testing, code review [CS2023 SE; SWEBOK KAs]
- S8 Web and backend development [CS2023 SPD]
- S9 System design fundamentals [CS2023 SF, PDC]
- S10 Machine learning fundamentals [CS2023 AI]

Transversal (4)
- T1 Technical communication [WA9, ABET 3]
- T2 Teamwork and project management [WA8, WA10, ABET 5]
- T3 Quantitative aptitude and logical reasoning [placement-test pattern; source to be collected locally]
- T4 Economics, society and ethics [WA6, WA7; civil-services / startup competency mapping]

Distinctive point to show judges: 5 foundation skills + C-skills that feed S-skills
(F3 numerical methods -> F4 programming; C8 process control -> S9 systems thinking is weak and
should be recorded as `related`, not `prereq`). The Chem -> SWE persona therefore never starts
from zero and the plan never re-assigns mastered foundation topics.

---------------------------------------------------------------------------------------------------

## 3. Level scale

One 0-4 scale for both target levels and achieved levels. Each level is defined by the kind of
evidence that can prove it, which is what makes "completed the course" differ from "demonstrated
proficiency".

| Level | Name | Bloom band | Evidence that can prove it | Typical item |
|---|---|---|---|---|
| 0 | None | - | nothing, or only a self-declaration with no backing | - |
| 1 | Aware | remember / understand | concept MCQs, course pass grade | "which statement about X is true" |
| 2 | Apply | apply | standard exercises solved, untimed; course grade B or better | textbook numerical, simple coding task |
| 3 | Analyse | analyse / evaluate | timed mixed test, unseen multi-step problems | timed mock, design trade-off question |
| 4 | Create | create | project checkpoint or mock-interview rubric, deterministic rubric | project milestone, mock interview |

Rules
- A course grade alone can lift a skill to at most level 2. Level 3 and 4 need tested evidence.
  This single rule implements "completed vs demonstrated".
- Self-declared level is stored as `claimed_level` with reliability 0.2 and never raises
  `achieved_level`; it only chooses the starting difficulty of the diagnostic.
- Skill level = the highest level L such that the question-weighted share of the skill's topics at
  or above L is >= 0.7. Deterministic, no LLM.
- The numeric mastery model (per-topic probability) belongs to the mastery track; this scale is the
  discretisation used for goal targets and explanations.

Why not the others: SFIA has 7 levels and levels 5-7 describe organisational accountability, which
no student reaches, and the descriptors are licence-restricted. Dreyfus stages (novice to expert,
recalled, not opened) describe intuition and are not test-operational. The NIH 5-point scale
(recalled; page returned 403) is a self-rating instrument, the weakest evidence class in this
product.

---------------------------------------------------------------------------------------------------

## 4. Schema

All tables are CSV/JSON seed files. Every edge row carries provenance.

```
source(source_id, kind, title, publisher, url, licence, version, retrieved_on, notes)
   kind in {catalogue, syllabus, regulation, framework, occupation_db, exam_syllabus,
            job_posting_sample, expert, llm_proposal}

domain(domain_id, name)
skill(skill_id, domain_id, name, description, kind{foundation|core|swe|transversal}, status)
skill_xwalk(skill_id, framework{CS2023|GATE_CH|ONET|ESCO|WA|ABET|SWEBOK}, ref_code, source_id)
topic(topic_id, skill_id, name, description, max_level, assessable, source_id)

module_topic(module_id, topic_id, role{primary|secondary}, level_taught, evidence_span,
             method, confidence, source_id, annotator_a, annotator_b, adjudicated_by, status)
question_topic(question_id, topic_id, role, level, source_id, verified_by)

topic_prereq(from_topic, to_topic, strength{hard|soft}, method, confidence, evidence_span,
             source_id, verified_by, verified_on, status)
course_prereq(from_course, to_course, kind{prereq|coreq|anti}, source_id)     # catalogue only

goal(goal_id, name, family{placement|core|higher_studies|exam|startup}, horizon_semesters)
goal_skill_req(goal_id, skill_id, target_level, weight, n_source_classes, rationale)
goal_skill_source(goal_id, skill_id, source_id, quote_or_metric)

-- derived, recomputed on every admin edit (never hand-edited)
course_skill(course_id, skill_id, weight, level_taught, n_modules)
skill_prereq(from_skill, to_skill, support)      # lifted from topic_prereq
```

`method` vocabulary and default reliability used when weighing an edge:

| method | meaning | confidence |
|---|---|---|
| catalogue | stated in the institute catalogue / regulations | 1.00 |
| expert | entered or confirmed by a faculty member or senior | 0.90 |
| admin | entered through the admin panel at runtime | 0.90 |
| llm_verified | LLM proposal accepted by two annotators | 0.80 |
| syllabus_order | implied by module order inside one course | 0.60 |
| auto_embedding | runtime embedding match, not yet confirmed | 0.30 |
| llm_unverified | LLM proposal with no human check | not shipped |

Derived course -> skill weight (so it is explainable and recomputable):

```
w(course c, skill s) = sum over modules m of c of  hours(m) * share(m, s)  /  sum of hours(m)
share(m, s)          = (1.0 * primary tags of m in s + 0.5 * secondary tags of m in s) / (all tag mass of m)
level_taught(c, s)   = max level_taught over the module_topic rows of c that fall in s
```

Runtime path for a judge-injected course (must be deterministic, no LLM needed):
1. If the admin row has `skills` and `prerequisites` fields, use them, method=admin.
2. Else embed the syllabus text with EMBEDDING_MODEL, take topics with cosine >= threshold
   (top 5), write module_topic rows with method=auto_embedding, status=unconfirmed, and show them
   on the admin page for one-click confirmation.
3. Recompute course_skill, skill_prereq, run validators, bump `kb_version`, re-plan affected students.
4. If the embedding call fails, fall back to keyword overlap (BM25 over topic names + aliases).

---------------------------------------------------------------------------------------------------

## 5. Goal -> required skills with target levels

Principle: a goal profile is a table of rows, each row backed by at least two of three source
classes. No row is authored by an LLM.

Source classes
- A. Authoritative curriculum or exam framework: CS2023 KA core hours; GATE CH sections; the
     civil-services syllabus; the institute's own programme outcomes.
- B. Occupational data: O*NET occupation profile (15-1252.00, 17-2041.00).
- C. Local demand evidence: a hand-coded sample of 40-60 public entry-level job postings and the
     institute's public placement brochure / published test patterns. Store only the coded
     counts and the posting URL, never the posting text.

Rule (deterministic)
```
n = number of source classes in which the skill appears
target_level = 3 if n >= 2 and the skill is tested in the selection process (written test / interview)
               2 if n >= 2 and it is not directly tested, or n == 1 and it is tested
               1 if n == 1
weight       = normalise( 0.5 * A_weight + 0.2 * B_flag + 0.3 * C_frequency )
```
- A_weight for SWE = CS-core hours of the mapped CS2023 KA / 270 (AL 32, SDF 43, MSF 55, FPL 21,
  SF 18, DM 10, OS 8, NC 7, SE 6). For core ChemE = equal weight per GATE section unless the team
  finds the official section-wise mark distribution.
- C_frequency = share of sampled postings that mention the skill.
- The three coefficients are a design choice, not from the literature. State that in the report
  and show a sensitivity check: the top-8 skills should not change when coefficients move +-0.1.

Goal profiles to ship
| Goal | Depth | Skills (target) | Mastery demonstration |
|---|---|---|---|
| SWE placement | deep | S1 3, S2 3, F4 3, S3 2, S4 2, S5 2, S6 2, S7 2, F5 2, T3 3, S9 1, T1 2 | timed mock test + project |
| Core chemical career | deep | C1-C8 at 3, C9 2, C10 2, C11 2, F1 2, F3 2, T1 2 | timed mock test + design project checkpoint |
| Higher studies (GATE route) | medium | GATE-CH sections 1-9 at 3 | timed sectional mocks from KB questions |
| Data / analytics role | medium | F2 3, F4 3, S4 2, S10 2, F1 2 | project |
| Civil services | broad | T4 2, T1 3, F2 1 + elective mapping only | none beyond elective completion |
| Startup | broad | T2 2, T4 2, S8 1, C9 2 | project checkpoint |
(Target levels above are a starting draft for the team to replace with rule output.)

Interest-evidence mismatch then becomes a number: gap(goal) = sum of weight * max(0, target - achieved).
Compare gap across goals to say "your evidence fits goal B better than stated goal A".

What was NOT found: no opened source this session gives an India-specific entry-level software
job-posting analysis. The Stack Overflow 2025 survey (opened) gives global usage only:
JavaScript 66 percent, HTML/CSS 61.9, SQL 58.6, Python 57.9; PostgreSQL 55.6, MySQL 40.5;
AWS 43.3. It supports "SQL is near-universal" but is not India- or fresher-specific.
https://survey.stackoverflow.co/2025/technology

---------------------------------------------------------------------------------------------------

## 6. Course -> skill mapping: what the literature says and the protocol

Evidence
- Moore, Schmucker, Mitchell, Stamper (L@S 2024): GPT-4 generated knowledge components for MCQs;
  it matched the human-assigned KC for 56 percent of Chemistry and 35 percent of E-Learning
  questions; for the mismatches, three domain experts per subject preferred the LLM KC about two
  thirds of the time. Reading: free-text LLM tags disagree with an existing human taxonomy about
  half the time, so they cannot be accepted unreviewed, but they are good enough as proposals.
  https://arxiv.org/abs/2405.20526
- Course-Skill Atlas (Javadian Sabet, Bana, Yu, Frank; Scientific Data 2024): 3,162,747 syllabi
  (Open Syllabus v2.1), sentences embedded with SBERT all-mpnet-base-v2, cosine similarity to
  O*NET DWAs and Tasks, syllabus score = max over sentences; logistics filter removed 85.82
  percent of sentences. No human validation or annotator agreement is reported; data is released
  only aggregated at institution-major-year level (Figshare 10.6084/m9.figshare.25632429).
  Stated limits: "teaching does not necessarily equate to learning"; O*NET describes workers, not
  learning outcomes. Reading: the embedding-max method is a legitimate shortlist step and a
  citable precedent, not a ground truth. https://arxiv.org/abs/2404.13163
- Clavie and Soulie (RecSys in HR 2023): for matching text to ESCO skills, synthetic training data
  gives +10 RP@10 over distant supervision and "Adding GPT-4 re-ranking improves RP@10 by over 22
  points over previous methods". Reading: retrieve-then-LLM-rerank beats either alone.
  https://arxiv.org/abs/2307.03539
- Nguyen, Zhang, Montariol, Bosselut (NLP4HR at EACL 2024): few-shot LLMs for skill extraction are
  "not being on par with traditional supervised models in terms of performance" across 6 datasets.
  https://arxiv.org/abs/2402.03832
- Ozyurt, Feuerriegel, Sachan (arXiv 2410.01727, v2 2025): LLM annotates knowledge concepts per
  solution step; improves 15 knowledge-tracing models on two maths datasets (numbers not on the
  abstract page). https://arxiv.org/abs/2410.01727

Protocol (offline, build time only)
1. Closed vocabulary. The LLM may only choose topic_ids from the frozen topic list.
2. Shortlist. For each module, embed "title + syllabus lines" and take the top 10 topics by cosine.
3. LLM pick. Prompt: choose 1 primary and up to 2 secondary topic_ids from the shortlist, give
   level_taught and a verbatim syllabus span that justifies each. Temperature 0. Reject any answer
   whose span is not a substring of the syllabus (deterministic hallucination filter).
4. Two annotators independently mark every proposed row accept / reject / replace. They do not see
   each other's marks. About 300 modules x 2 tags = 600 rows; at 20-30 s per row that is 3.5-5
   hours per annotator.
5. Agreement. Cohen's kappa on accept/reject for the primary tag, per domain. Gate: kappa >= 0.70
   (conventional "substantial agreement" band; convention recalled, not opened). Below the gate,
   the topic definitions are ambiguous: fix the definitions, re-annotate that domain.
6. Adjudication. A third person resolves disagreements; rows get status=verified and both
   annotator ids. Report: n rows, raw agreement, kappa, LLM acceptance rate, per domain.
7. Publish these four numbers in the data card. This is direct evidence for the 15-point
   Data and Knowledge Base criterion.

---------------------------------------------------------------------------------------------------

## 7. Prerequisite graph

### 7.1 What the literature supports
- Le and Abel (arXiv 2507.18479, Jul 2025): ESCO-PrereqSkill, 3,196 skills, ground truth = inverse
  of ESCO isEssentialSkillFor; 13 LLMs zero-shot. Best BERTScore F1 0.8347 (LLaMA4-Maverick),
  best semantic similarity 0.7140 (Claude-3-7-Sonnet); Qwen2-72B 0.8262 / 0.7005. These are soft
  text-overlap metrics, not exact edge precision, and the "prerequisite" label is a proxy relation.
  Reading: LLMs propose plausible prerequisites; nothing here licenses skipping human review.
- Yang et al. (arXiv 2402.14293, 2024): zero-shot LLM concept-graph recovery is "competitive with
  supervised methods", average +3 percent F1; TutorQA benchmark, 5 tasks, 500 QA pairs.
- Yang et al., Graphusion (arXiv 2407.10794, 2024): expert ratings 2.92 / 3 for concept
  extraction but 2.37 / 3 for relation recognition; link prediction up to +10 percent accuracy
  over supervised baselines. Reading: relations are the weak part, so review edges, not nodes.
- AlRabah, Kargupta, Han, Alawini, InstructKG (arXiv 2602.17111, 2026): combines the order in
  which concepts appear in lecture materials with LLM judgement to build part-of / depends-on
  graphs. A search summary states that LLM extraction without instructor-grounded signals does not
  give accurate pedagogical graphs. Reading: module order is a first-class signal.
- Pan, Li, Li, Tang (ACL 2017): prerequisite relations among MOOC concepts from course-structure
  features; F1 improved by 5.9 to 48.0 percent over prior methods on three Coursera datasets.
- Liang, Wu, Huang, Giles (EMNLP 2015) "Measuring Prerequisite Relations Among Concepts", and
  Talukdar and Cohen (BEA 2012) "Crowdsourced Comprehension: Predicting Prerequisite Structure in
  Wikipedia": metadata verified, results not shown on the pages opened.
- NOT OPENED (recalled): Liang et al., AAAI 2017, recovering concept prerequisites from university
  course dependencies. Do not cite until someone opens it.

### 7.2 Method
Three edge sources, in descending reliability:
1. `catalogue`: official course prerequisites. These stay at COURSE level as hard constraints for
   the planner. They are never invented and never softened.
2. `syllabus_order`: inside one course, module i precedes module j, so primary_topic(i) ->
   primary_topic(j) is a candidate soft edge. Keep only if the LLM or an annotator also agrees
   (order alone over-generates).
3. `llm_verified`: pairwise proposals. Candidate pairs = topic pairs in the same skill + topic
   pairs across two skills whose courses are linked by a catalogue prerequisite. For about 180
   topics this is roughly 600-900 pairs, not 32,000.
   Prompt per pair, both directions, temperature 0, 3 runs: "Must a student know A before
   learning B? yes / no / unrelated + one-line reason". Keep A -> B only when A->B is yes in
   >= 2 of 3 runs AND B->A is not yes. Then one human reviewer accepts or rejects each kept edge;
   a second reviewer checks a 25 percent random sample.

Lifting: skill_prereq(X -> Y) exists when >= 2 verified topic edges go from X to Y and none go
back; `support` = count. Skill-level edges are for display; the planner and the diagnostic
back-off use topic edges.

Hard vs soft at use time
- hard (catalogue, course level): the constraint solver refuses a plan that violates it.
- soft (topic level): ordering penalty in the plan score; used by the diagnostic to step back to a
  prerequisite topic after two misses; used in explanations ("recommended before ... because ...").

### 7.3 Validators (one script, run in CI, on startup and after every admin edit)
```
V1  DAG:            networkx.is_directed_acyclic_graph(G); on failure print find_cycle(G)
V2  no self loops, no duplicate edges, both endpoints exist and are active
V3  reduction:      store transitive_reduction(G); flag edges implied by a 2-hop path
V4  consistency:    if course A is a catalogue prerequisite of course B, no topic taught only in B
                    may be a prerequisite of a topic taught only in A
V5  depth:          longest path <= 8 topics (deeper usually means over-chaining)
V6  coverage:       each skill has 4-8 topics; each topic has >= 1 module and >= 3 questions
                    or assessable=false; each goal skill is taught by >= 1 course or resource
V7  provenance:     no row with null source_id; no shipped row with method=llm_unverified
V8  crosswalk:      every skill has >= 1 skill_xwalk row
V9  reachability:   for each goal, every required topic is reachable from topics with no
                    prerequisites without passing through an inactive node
```
Cycle repair rule: drop the lowest-confidence edge on the cycle, log it, never drop a catalogue edge.

Expert spot-check: 50 random edges per domain shown to one faculty member or senior student as
"A before B: agree / disagree / unsure". Target >= 90 percent agree; report the number and the
95 percent Wilson interval (at n=50 and 45 agreeing, roughly 0.79 to 0.96, so say "about 90
percent", not more).

---------------------------------------------------------------------------------------------------

## 8. One-week build plan (3 people: X = data lead, Y and Z = annotators; one faculty/senior for 1 h)

| Day | Output | Who | Done when |
|---|---|---|---|
| 1 | source registry; 8 domains, 30 skills, about 180 topics drafted from GATE-CH PDF, CS2023 KA codes and institute syllabi; schema frozen | X, Y, Z | every skill has a definition, 4-8 topics and >= 1 crosswalk row |
| 2 | module -> topic proposals for ChemE (embedding shortlist + LLM pick, offline); Y and Z annotate independently | X runs, Y+Z annotate | all ChemE rows have two marks |
| 3 | same for SWE and the third programme; kappa per domain; adjudication; question -> topic tags | X, Y, Z | kappa >= 0.70 or definitions fixed and re-run |
| 4 | prerequisite edges: import catalogue prereqs, module-order candidates, LLM pair proposals; review | X runs, Y reviews, Z 25 percent sample | V1-V5 pass |
| 5 | goal profiles: code 40-60 postings, pull O*NET rows, CS2023 hours, GATE sections; run the rule; 6 goal profiles | Z leads | every goal_skill_req row has >= 1 source row, deep goals >= 2 classes |
| 6 | validators V1-V9 as a script; derived tables; fix findings; runtime ingest path for admin-added courses | X | script exits 0; injected test course appears in a plan |
| 7 | expert spot-check (50 edges per domain), freeze taxonomy v1.0, write data card with all agreement numbers | all + expert | data card committed; seed files tagged |

Effort check: tagging 600 rows x 2 annotators is about 8-10 person-hours; edge review about 4;
posting coding about 6; the rest is scripting. This fits one week for three people working part time.

---------------------------------------------------------------------------------------------------

## 9. Ideas that other teams are unlikely to have

1. Provenance on every edge, surfaced in chat: "S2 Algorithms is required at level 3 for this goal
   because: CS2023 AL = 32 of 270 core hours; O*NET 15-1252.00; 41 of 50 sampled postings."
2. Evidence-typed levels: a grade can never certify above level 2. One rule, visible to judges,
   answers the "completed vs demonstrated" criterion.
3. Published inter-annotator agreement and expert spot-check numbers in a data card.
4. Goal-fit gap as a number across all goals, used to surface interest-evidence mismatch.
5. Bridge skills: foundation skills shared between ChemE and SWE, so the cross-branch persona is
   credited for what the home curriculum already taught.
6. Coverage-gap report per goal: which required skills no institute course teaches, hence which
   need a minor, an open elective or an NPTEL resource. This is the honest answer to "what can the
   institute curriculum not give you".
7. Deterministic ingest of admin-added courses with an explicit unconfirmed state, instead of a
   silent LLM guess.

---------------------------------------------------------------------------------------------------

## 10. Risks

- Institute anonymisation vs traceability: source rows must keep real provenance while public
  codes are anonymised. Keep a private `source_map` file outside the image, or anonymise the URL
  host in the shipped source table and say so.
- CS2023, IEA, SWEBOK are copyrighted. Codes, titles and hour counts are cited as facts; no
  descriptive text is copied. If judges ask, show the crosswalk table and the licence column.
- The 30-skill cap is tight for three programmes. If the third programme needs more than 4 new
  skills, cut S10 and T4 before exceeding 32.
- kappa below 0.70 on first pass is likely for SWE topics (S1/S2 boundaries). Budget a re-run.
- LLM proposals depend on whichever model the team uses offline. Because results are frozen into
  seed data, runtime model choice does not matter, but record model name and date in `source`.

---------------------------------------------------------------------------------------------------

## 11. Gaps from the exhausted search budget (to close before the report is final)

1. India-specific entry-level software job-posting analysis or employer skill survey: not found.
   Until closed, source class C must come from the team's own coded sample.
2. Published placement-test patterns: none opened.
3. Civil-services syllabus: not opened.
4. A paper measuring LLM syllabus-to-skill tagging accuracy against human annotators on university
   courses specifically: not found; Moore et al. (question -> KC) is the nearest verified proxy.
5. AIChE / IChemE body of knowledge: not opened.
6. Lightcast full terms, CS2023 copyright page, Bloom / Dreyfus / NIH primary pages: not opened.
7. GATE 2027 CH syllabus: only the GATE 2026 PDF was opened.

---------------------------------------------------------------------------------------------------

## 12. All URLs

Opened
- https://esco.ec.europa.eu/en/about-esco/faq
- https://esco.ec.europa.eu/en/use-esco/download
- https://www.onetcenter.org/license_db.html
- https://www.onetonline.org/link/summary/15-1252.00
- https://www.onetonline.org/link/summary/17-2041.00
- https://github.com/kamranahmedse/developer-roadmap/blob/master/license
- https://sfia-online.org/en/about-sfia/licensing-sfia
- https://sfia-online.org/en/sfia-9/responsibilities
- https://www.computer.org/education/bodies-of-knowledge/software-engineering
- https://lightcast.io/open-skills/faqs
- https://lightcast.io/open-skills/access
- https://csed.acm.org/ , https://csed.acm.org/final-report/
- https://csed.acm.org/wp-content/uploads/2024/04/1.1-Executive-Summary.pdf
- https://csed.acm.org/wp-content/uploads/2024/04/3.1-Body-of-Knowledge-1.pdf
- https://gate2026.iitg.ac.in/doc/GATE2026_Syllabus/CH_2026_Syllabus.pdf
- https://www.abet.org/accreditation/accreditation-criteria/criteria-for-accrediting-engineering-programs-2025-2026/
- https://www.internationalengineeringalliance.org/assets/Uploads/Documents/IEA-Graduate-Attributes-and-Professional-Competencies-2021.1-Sept-2021.pdf
- https://github.com/ossu/computer-science/blob/master/LICENSE
- https://survey.stackoverflow.co/2025/technology
- https://arxiv.org/abs/2507.18479 , https://arxiv.org/html/2507.18479v1
- https://arxiv.org/abs/2402.14293
- https://arxiv.org/abs/2407.10794
- https://arxiv.org/abs/2602.17111
- https://arxiv.org/abs/2404.13163 , https://arxiv.org/html/2404.13163v2
- https://arxiv.org/abs/2405.20526
- https://arxiv.org/abs/2410.01727
- https://arxiv.org/abs/2307.03539
- https://arxiv.org/abs/2402.03832
- https://aclanthology.org/P17-1133/
- https://aclanthology.org/D15-1193/
- https://aclanthology.org/W12-2037/

Failed to open
- https://docs.lightcast.io/lightcast-api/docs/free-api-access (404)
- https://hr.nih.gov/working-nih/competencies/competencies-proficiency-scale (403)
- https://www.tandfonline.com/doi/full/10.1207/s15430421tip4104_2 (403)
- https://pmc.ncbi.nlm.nih.gov/articles/PMC11452558 (browser check)
- https://www.nature.com/articles/s41597-024-03931-8 (login redirect)
- https://csed.acm.org/wp-content/uploads/2025/11/CS2023-Report.htm (truncated)
