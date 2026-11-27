# Track: Project, portfolio and goal-level mastery evaluation

Date of research: 2026-11-12.

## 0. Method note and limits (read first)

- The session's WebSearch budget was exhausted before this track ran (every search call returned "budget used up"). I did not route around it through another search service. All verification below was done by opening primary pages directly by known URL / DOI (arXiv, Semantic Scholar DOI records, Crossref, Europe PMC, 1EdTech, ABET, AAC&U, GATE 2026 official site, an IIT placement-office site, GitHub LICENSE files). About 45 direct page fetches, 0 searches.
- Consequence: literature coverage is the known canon I could address by identifier, not a fresh sweep of 2025-2026 work. Items I could not open are marked UNVERIFIED and carry lower confidence.
- Pages that failed: ETS RR-03-16 PDF (404), Wiley ECD page (403), ScienceDirect Jonsson and Svingby abstract (403), PubMed Miller (cookie wall), LWW Miller (redirect), Springer BMC full text (auth redirect; abstract obtained via Europe PMC), AAC&U how-to-cite page (404), AIChE design competition page (403), TCS NQT page (403), Amazon and Google hiring pages (rendered navigation only), ETS GRE structure page (header overflow).

## 1. The one-paragraph answer

Treat a project as a sequence of small, typed checkpoints, each graded by code, not by an LLM: (L1) structure checks, (L2) behaviour checks (hidden unit tests or a reference solver with numeric tolerance), (L3) an automatically generated "questions about your own artefact" mini-viva whose answer key is computed by static analysis / execution / the reference solver. The LLM only phrases feedback. Each checkpoint emits an evidence record with a source type and reliability weight; the authorship mini-viva scales that weight. Goal-level mastery is a conjunctive gate over evidence types arranged on Miller's pyramid (knows, knows how, shows how, does), mapped to the real hiring stages, with cut scores justified by a half-day modified-Angoff session stored in seed data.

## 2. Verified sources and what each actually says

### 2.1 Questions about Learners' Code (QLC)

| Paper | Verified facts |
|---|---|
| Lehtinen, Santos, Sorva. "Let's Ask Students About Their Programs, Automatically". IEEE/ACM ICPC 2021, pp. 467-475. arXiv:2103.11138. DOI 10.1109/ICPC52881.2021.00054 | Discussion / agenda paper, no numbers. Core claim: students can produce working code they do not comprehend (template, trial and error, plagiarism); after a program passes unit tests the system should ask automatically generated questions about that program. |
| Lehtinen, Lukkarinen, Haaranen. "Students Struggle to Explain Their Own Program Code". ITiCSE 2021, pp. 206-212. arXiv:2104.06710 | Open online intro course; questions asked 3 times; "one third of the students struggled to explain their own program code"; answer correctness correlated with success and retention. |
| Santos, Soares, Garrido, Lehtinen. "Jask: Generation of Questions About Learners' Code in Java". ITiCSE 2022. DOI 10.1145/3502718.3524761 (Semantic Scholar record) | System generates questions AND correct answers from the learner's own Java code. 123 intro students, 2,274 answers; low scores on program-dynamics questions. |
| Lehtinen, Seppala, Korhonen. "Automated Questions About Learners' Own Code Help to Detect Fragile (Prerequisite) Knowledge". ITiCSE 2023. arXiv:2306.16267, DOI 10.1145/3587102.3588787 (arXiv title omits "Prerequisite") | Rainfall problem: 90% solved it, yet 27% failed at least one generated question about their own code; those students had lower median course points. |
| Lehtinen, Koutcheme, Hellas. "Let's Ask AI About Their Programs: Exploring ChatGPT's Answers To Program Comprehension Questions". arXiv:2404.11734, related DOI 10.1145/3639474.3640058 (venue not named on arXiv page; DOI prefix is ACM; I believe ICSE-SEET 2024, unconfirmed) | GPT-3.5 / GPT-4 can write programs and trace execution but "easily succumb to similar errors that have previously been recorded for novice programmers". Implication: QLCs are a friction and a reliability signal, not proof of authorship. |

Tool: qlcpy (https://github.com/teemulehtinen/qlcpy), MIT License, "Copyright (c) 2022 Teemu Lehtinen". Python library + CLI. Question types seen in README: VariableNames, ParameterNames, LoopEnd, VariableDeclaration, ExceptSource, LinePurpose, VariableRole, LoopCount, VariableTrace. CLI: `qlcpy <program>` with `--call`, `-n`, `--unique`, `--types`, `--lang`, `--json`, `--list-types`. API: `qlcpy.generate(src, [qlcpy.QLCRequest(...)], call=...)` then `to_dict()`. Not verified: last commit date, dependency list, maintenance status. Vendor and pin it.

### 2.2 Assessment in the generative-AI era, oral / viva assessment

| Paper | Verified facts |
|---|---|
| Kannam, Yang, Dharm, Lin. "Code Interviews: Design and Evaluation of a More Authentic Assessment for Introductory Programming Assignments". SIGCSE TS 2025. arXiv:2410.01010 | Action research; TA sections converted into code interviews for five take-home assignments; four qualitative themes (pushes students to discuss own work; peer learning; workload; less TA feedback time). No quantitative effect sizes on the abstract page. |
| Ohmann. "An Assessment of Oral Exams in Introductory CS". SIGCSE 2019. DOI 10.1145/3287324.3287489 | Oral exams with a simplified rubric for on-the-fly grading; instructor time similar to written exams; students positive. No numbers in abstract. |
| Smith, Zilles. "Code Generation Based Grading: Evaluating an Auto-grading Mechanism for Explain-in-Plain-English Questions". arXiv:2311.14903 (2023) | LLM turns the student's prose explanation into code, then test cases grade it. Result: only "moderate agreement with human graders"; lenient to line-by-line descriptions. Supports: do not let an LLM path gate mastery. |
| Prather et al. (15 authors). "The Robots are Here: Navigating the Generative AI Revolution in Computing Education". ITiCSE 2023 working-group report. arXiv:2310.00658, DOI 10.1145/3623762.3633499 | 71 primary articles reviewed; survey across 20 countries; 22 educator interviews; LLM capability on computing-education datasets "rapidly improving". |
| Denny et al. (10 authors). "Computing Education in the Era of Generative AI". Communications of the ACM (contributed article). arXiv:2306.02608 | Code-generation models solve typical intro programming problems; challenges and opportunities for educators. |

Design consequence: an unproctored take-home artefact alone is weak evidence in 2026. Pair it with (a) process evidence inside the product (timed, in-app) and (b) a comprehension check on the student's own artefact.

### 2.3 Rubrics

- Brookhart, "Appropriate Criteria: Key to Effective Rubrics", Frontiers in Education 2018 (open access, opened). 46 higher-education studies (2005-2017), 51 rubrics. 36/51 (71%) had descriptive performance-level language; 7/51 (14%) rating-scale / counting language; 8/51 (16%) were not rubrics at all. 35 general analytic, 5 general holistic. Reliability and validity "showed no discernible pattern by rubric type". 13 studies on learning / motivation, all positive. Conclusion: "appropriate criteria are the key to the effectiveness of a rubric". Analytic is better for feedback, holistic for a single grade decision.
- Jonsson and Svingby, "The use of scoring rubrics: Reliability, validity and educational consequences", Educational Research Review 2(2):130-144, 2007. Bibliographic data verified via Crossref and Semantic Scholar (1,511 citations). ABSTRACT NOT OPENED (403). From memory, unverified: review of 75 studies; reliable scoring is enhanced by rubrics especially when analytic, topic-specific, and complemented with exemplars and/or rater training. Treat as medium confidence.
- AAC&U VALUE rubrics (opened landing page and one rubric page). Seventeen rubrics listed under a "16 rubrics" heading (Quantitative Literacy and Quantitative Literacy 2.0 both listed). Page says they are "freely available for educators to adapt and use in courses, programs, and institutional assessment efforts", that AAC&U "provides guidance on referring to, citing, and reproducing VALUE rubrics", and footer "(c) 2026 American Association of Colleges and Universities". No named open licence found. The Problem Solving page says VALUE rubrics are meant for institutional evaluation and discussion of student learning, not for grading. Level names / 4-point scale not shown on the pages I could open (commonly Capstone 4, Milestones 3-2, Benchmark 1; unverified here).
- ABET Criteria for Accrediting Engineering Programs 2025-2026 (opened). Student Outcomes 1-7: (1) solve complex engineering problems, (2) engineering design with public health, safety, welfare, global, cultural, social, environmental, economic factors, (3) communication, (4) ethics, (5) teamwork, (6) experimentation and data analysis, (7) acquire and apply new knowledge. Chemical programme criteria: mathematics incl. differential equations and statistics; chemistry and physics; engineering application to "design, analysis, and control of processes, including the hazards associated with those processes". No 2026-27 document linked on that page; proposed changes may first apply in 2026-27.

Rubric decision: analytic, task-specific, observable criteria written by the team; cite VALUE and ABET as the origin of the dimension names; do not copy VALUE descriptor text into seed data.

### 2.4 Frameworks

- Evidence-centred design: Mislevy, Almond, Lukas, "A Brief Introduction to Evidence-Centered Design", ETS Research Report RR-03-16, 2003, DOI 10.1002/j.2333-8504.2003.tb01908.x. Title, authors, year verified via Semantic Scholar; CONTENT NOT OPENED (404 / 403). From memory: conceptual assessment framework = student (proficiency) model, evidence model (evidence rules + measurement model), task model, assembly model, presentation model; four-process delivery = activity selection, presentation, evidence identification (response scoring), evidence accumulation (summary scoring).
- Miller's pyramid: G. E. Miller, "The assessment of clinical skills/competence/performance", Academic Medicine, 1990, DOI 10.1097/00001888-199009000-00045 (bibliographic record verified, 4,904 citations; abstract not available). Levels from memory: knows, knows how, shows how, does.
- Open Badges 3.0 (opened https://www.imsglobal.org/spec/ob/v3p0/): "Open Badges Specification v3.0", Final Release, document version 1.4.5, date issued June 29, 2026 (recent revision: re-check before quoting field names). Data model includes AchievementCredential, Achievement, Alignment, Criteria, Evidence ("Information supporting a claim such as a URL to an artifact produced by the Learner"), Result, ResultDescription ("Describes a possible achievement result. A result description may contain a rubric."), RubricCriterionLevel. Under 3.0 an assertion is a W3C Verifiable Credential. IPR: use to develop products is governed by a 1EdTech licence; member commitments listed as RF RAND.
- Comprehensive Learner Record 2.0 (opened https://www.imsglobal.org/spec/clr/v2p0/): Final Release, document version 1.1, issued October 14, 2025. A ClrCredential packages a learner's set of assertions (same assertion definition as OB 3.0) with optional associations between them.
- Standard setting: George, Haque, Oyebode, "Standard setting: comparison of two methods", BMC Medical Education 6:46, 2006 (abstract opened via Europe PMC). 78 fourth-year medical students, one MCQ paper. Norm-referenced (mean - 1 SD) pass rate 85% (66/78); modified Angoff pass rate 100% (78/78); agreement 78% (95% CI 69-87%); Angoff inter-rater reliability 0.81-0.82; test-retest 0.59-0.74. Reading: Angoff is reliable across judges, only moderately stable over time, and can come out lenient.

### 2.5 Campus hiring in India

Verified (IIT Kanpur Students' Placement Office public pages, https://spo.iitk.ac.in/companies and /students, opened 2026-11-12):
- Company flow: Job Announcement Form (JAF) / Internship Proforma -> Pre-Placement Talk ("A company will only be allowed to hold its PPT after filling up the job announcement form"; PPTs between 10 August and mid-November) -> students submit resumes, company returns shortlist -> company "may hold tests beforehand to shortlist candidates" -> group discussions / personal interviews in allotted slots (8 hours for placements) -> sealed offers plus waitlist, "No 'On the Spot' offers should be made" -> "One Student, One Job Policy".
- "The recruitment season is held in December each year." Summer internships for pre-final-year students "can be converted into a pre placement offer".
- Student flow: master resume with proofs and PVFs (Project Verification Forms) submitted by deadline -> resume verification by an assigned point of contact -> apply to eligible companies -> hiring events listed as "PPTs / Tests / GDs" -> account frozen on offer.
- Not on those pages: the content of company tests (aptitude vs coding vs technical), CPI cut-offs, backlog rules.

Verified (GATE 2026 official site, IIT Guwahati, https://gate2026.iitg.ac.in/ and /question-paper-pattern.html):
- 30 test papers; exam on 7, 8, 14, 15 February 2026; results 19 March 2026; score valid "THREE years from the date of announcement of results".
- Pattern: 3 hours, 100 marks, General Aptitude 15 marks; CH paper = GA 15 + subject 85 (including Engineering Mathematics 13). Question types MCQ, MSQ, NAT. Negative marking: MCQ 1/3 for 1-mark and 2/3 for 2-mark; none for MSQ and NAT; no partial marks for MSQ.
- PSU notices on the site listing the CH paper: Engineers India Limited (CH, ME, CE, EE), GAIL (CH, EE, ME, IN), NPCIL (CE, CH, EC, EE, IN, ME). "Qualifying does not guarantee admission, scholarship, or a job."
- GATE 2027 organising institute and any pattern change: NOT CHECKED. The team must re-verify for the 2027 cycle.

UNVERIFIED (general knowledge, could not open a primary page; confidence low to medium):
- Software on-campus hiring typically runs: CGPA / branch eligibility filter -> resume shortlist -> online assessment (aptitude MCQ + 2-3 coding problems on a proctored platform, 60-120 min) -> 2-4 technical interviews (data structures and algorithms, CS fundamentals such as OS / DBMS / networks / OOP, project deep dive, sometimes system design) -> HR / behavioural round.
- Core chemical hiring typically runs: CGPA cut-off -> aptitude + technical written test on core subjects -> sometimes group discussion -> technical interview (material and energy balances, thermodynamics, fluid mechanics, heat and mass transfer, reaction engineering, process control, plant design, safety) -> HR. PSU route: GATE score shortlist -> group discussion / personal interview.
- UPSC Civil Services: Preliminary (General Studies + CSAT qualifying) -> Mains (essay, 4 GS papers, 2 optional papers, language papers) -> personality test. I believe Chemical Engineering is not on the CSE optional list (Chemistry, Mathematics, Physics and three other engineering branches are). Verify against the current official notification before encoding it.
- GRE General Test: Verbal, Quantitative, Analytical Writing; shortened in 2023 to under 2 hours. Could not open the ETS page.

Action: the team should confirm test composition from their own placement cell's public brochure or senior interviews and store it as seed data with a source field; the product should not assert these stage details without a seed record.

### 2.6 Sandbox licences

- Piston (https://github.com/engineer-man/piston): MIT text, "Copyright (c) 2018-2021 Brian Seymour, Thomas Hobson, EMKC Contributors".
- Judge0 (https://github.com/judge0/judge0): "GNU General Public License ... Version 3, 29 June 2007".
- From prior knowledge, not re-verified today: both rely on the `isolate` sandbox and need privileged containers / cgroup access, and their language images are large. That is a poor fit for "docker compose up, under 5 GB, starts in minutes".

## 3. Evidence model (ECD applied)

ECD gives the vocabulary judges will recognise and gives a clean LLM vs deterministic split.

- Student model: per-skill mastery estimate with uncertainty (owned by the mastery track), plus per-goal readiness vector.
- Task model: project templates and checkpoint specs in seed JSON (what the student must produce, in which form).
- Evidence model, part A, evidence rules: deterministic checks that turn an artefact into observables (pass/fail, numeric score). Part B, measurement model: observable -> skill update with a reliability weight.
- Assembly model: which checkpoint or mock to schedule next (bottleneck stage first).
- Four-process loop maps to code modules: select activity -> present (chat / form) -> identify evidence (checkers) -> accumulate evidence (mastery update, readiness recompute).

Miller level per evidence type:

| Miller level | Evidence type in product | Typical source weight w (design default, not from literature) |
|---|---|---|
| Declared (below pyramid) | self-declared skill / interest; pasted project link | 0.10 / 0.20 |
| Knows | course grade (course-level, decays), concept quiz | grade 0.6 per mapped skill; quiz 0.7 |
| Knows how | applied / numeric problem sets, untimed coding exercise with hidden tests | 0.75 |
| Shows how | timed mock test; project checkpoint with tests + own-artefact viva; structured mock interview | 0.9; 0.8; 0.8 |
| Does | internship / completed BTP / competition result entered by admin with document reference | 0.9 (admin-entered), 0.3 (self-entered) |

Rule shown to the student: a goal cannot be marked "demonstrated" on evidence below "shows how", however much of it there is. This is the "completed the course is not the same as demonstrated proficiency" requirement in one sentence.

## 4. Minimal algorithmic project-checkpoint evaluation

### 4.1 Seed data

```json
{
  "project_id": "PRJ-SWE-02",
  "title": "URL shortener service with rate limiting",
  "goal_tags": ["swe_placement"],
  "skills": ["SK-HASHING", "SK-API-DESIGN", "SK-TESTING", "SK-COMPLEXITY"],
  "source": "team-authored", "licence": "CC-BY-4.0",
  "milestones": [
    {"id": "M1", "kind": "design_form", "weight": 0.15, "checks": ["fields_present", "keyed_mcq"]},
    {"id": "M2", "kind": "code", "weight": 0.35, "checks": ["structure", "hidden_tests", "qlc"]},
    {"id": "M3", "kind": "code", "weight": 0.35, "checks": ["structure", "hidden_tests", "complexity_probe", "qlc"]},
    {"id": "M4", "kind": "report", "weight": 0.15, "checks": ["sections", "numbers_match_run", "perturbation_viva"]}
  ],
  "cut": {"method": "angoff", "value": 0.70, "raters": 3, "rated_on": "2026-11-20"}
}
```

Recommended starting set: 3 software projects, 2 chemical-engineering design mini-projects, 1 data-analytics project, each with 3-4 milestones (about 20 checkpoints total). All team-authored so licensing is clean.

### 4.2 Artefact intake (no outbound network)

- Paste box or file upload (single file or zip, cap 1-2 MB, extension allow-list, zip-slip check).
- Structured forms for non-code work (stream table, equipment sizing numbers, assumptions list). Structured input is what makes chemical-engineering work machine-checkable.
- A repository URL may be stored and displayed as a link, tagged source = self_declared, w = 0.2. It is never fetched.
- Every artefact stored with sha256; grading results are keyed by (artefact_hash, checkpoint_id, rubric_version). Re-grading returns the stored result, so ten gradings give one answer by construction.

### 4.3 Check layers

L1 Structure (pure Python, milliseconds)
- Code: parses (ast.parse), required function / class signatures exist, banned imports absent, has at least N test functions if the milestone asks for tests, cyclomatic complexity bound (optional).
- Report / design form: required sections or fields present, units present, word-count window, every number in the summary table is a number.

L2 Behaviour (deterministic)
- Software: hidden unit tests in the runner container; score = passed / total; a small set of "must pass" tests.
- Complexity probe: run on n and 4n inputs, check time ratio under a bound (coarse, but catches O(n^2) where O(n log n) is required). Use operation counters rather than wall time where possible to stay deterministic.
- Data analytics: student submits predictions / summary statistics for a seeded dataset bundled in the image; compare with reference within tolerance.
- Chemical engineering: per-student parametrised instance (seed = hash(student_id, checkpoint_id)) of a flowsheet problem; reference solver in Python computes the truth. Checks: overall and component mass balance closure |in - out| / in <= 1%; energy balance closure <= 2%; degrees-of-freedom count correct; key design values within tolerance (for example 5%); safety checklist items present (ABET chemical criteria name process hazards explicitly); cost estimate inside a plausible band.

L3 Understanding / authorship mini-viva (deterministic key)
- Code: run qlcpy inside the runner on the submitted file, 4-5 questions, mixed static (VariableRole, LinePurpose, LoopEnd) and dynamic (LoopCount, VariableTrace with an input chosen by the system). Options and correct answer come from the tool. 45 s per question, no paste, one attempt.
- Non-code: perturbation questions computed by the reference solver from the student's own instance: "your feed is 120 kmol/h at 40% A; if the feed rate rises 10% at the same recovery, what is the new distillate flow?" Numeric answer with tolerance, or MCQ with distractors generated from classic slips (forgot recycle, wrong basis, unit error).
- Viva score v in [0, 1].

L4 Optional LLM evidence extraction (advisory only, capped)
- For prose criteria that code cannot see (for example "states a limitation"). LLM must return a verbatim quote; code verifies the quote is a substring of the submission; else the criterion is "not evidenced". Temperature 0, result cached by artefact hash. Cap at 15-20% of checkpoint score and never part of a "must" criterion. If the LLM is down, these criteria are reported as "not assessed" and the score is renormalised.

### 4.4 Scoring

```
s_struct   = fraction of L1 criteria met
s_behav    = fraction of L2 tests met (must-pass tests all required)
v          = L3 viva score
raw        = 0.2*s_struct + 0.6*s_behav + 0.2*v          # weights per checkpoint in seed
passed     = must_criteria_all_met and raw >= cut(checkpoint)
authorship = 1.0 if v >= 0.8 else 0.6 if v >= 0.5 else 0.3
evidence_w = source_weight(kind) * authorship
flag       = "works_but_not_explained" if s_behav >= 0.8 and v < 0.5
```

- The flag is surfaced to the student in plain words ("your code passes, but you missed 3 of 5 questions about it; this counts as weak evidence until you retake the viva on a new variant") and is one of the interest-vs-evidence gap signals.
- Attempts: best-of is not used; the latest attempt counts, with an attempt penalty on evidence weight after the third attempt (w * 0.9 per extra attempt, floor 0.5) so repeated guessing does not look like mastery.
- Evidence record written per skill mapped to the checkpoint:

```json
{"student_id": "...", "skill_id": "SK-HASHING", "source_type": "project_checkpoint",
 "checkpoint_id": "PRJ-SWE-02/M2", "score": 0.86, "weight": 0.8, "authorship": 1.0,
 "miller_level": "shows_how", "artefact_sha256": "...", "rubric_version": "1.2",
 "checks": {"structure": "9/10", "hidden_tests": "17/20", "qlc": "4/5"}, "ts": "..."}
```

### 4.5 Runner (sandbox)

Decision: a tiny self-written runner service, Python-only in v1.
- Separate compose service, attached only to an `internal: true` network, non-root user, read-only root filesystem, tmpfs work dir, `cap_drop: ALL`, `pids_limit`, memory and CPU limits, per-run subprocess with RLIMIT_CPU / RLIMIT_AS / RLIMIT_NPROC / RLIMIT_FSIZE and a wall-clock kill, `python -I -S` style isolation, fresh temp dir per run.
- No package installs at runtime; a fixed whitelist of stdlib plus numpy if needed.
- Runner-up: Piston (MIT) or Judge0 (GPL-3.0). They lose on image size, privileged-container requirements and start-up complexity, and Judge0 adds copyleft questions. Multi-language support is not worth it for a recommender whose judges test planning, not a judge platform.

### 4.6 Portfolio export (cheap differentiator)

Emit each passed project as an Open Badges 3.0 shaped JSON object (achievement with criteria and skill alignment, evidence list, result with rubric level). No signing, no issuer registry; label it "OB 3.0-shaped, unsigned". A set of them is a CLR-shaped bundle. This mirrors the "Project Verification Form" the placement office already demands with the master resume, which is a story judges from a campus will recognise.

## 5. Structured mock interview (text, deterministic)

- Text chat only. Speech-to-text is cut: server-side models cost image size and CPU; the browser speech API depends on the browser vendor's cloud service and behaves differently across browsers (from prior knowledge, not re-verified). Nice-to-have behind a flag at most.
- Interview = fixed blueprint of 6-8 items drawn from the KB bank by stage and skill: 1 warm-up concept MCQ, 2 coding or numeric problems (tests / reference solver), 2 fundamentals items (keyed MCQ or numeric), 2 project deep-dive items (QLC / perturbation on the student's own passed checkpoint), 1 behavioural prompt (not scored for mastery; a STAR-structure checklist is shown as advice).
- The LLM plays interviewer voice and asks one clarifying follow-up; scoring uses only the keyed items. Timer per item. Result = per-dimension rubric level computed from item scores.

## 6. Standard setting: Angoff-lite

- For each mock test and checkpoint, 3-4 raters (team members plus, ideally, one placed senior or TA) independently estimate, per item, the probability that a "just ready" candidate gets it right. Cut = mean over raters of the sum of item probabilities, divided by max marks.
- Store ratings in seed data (item_id, rater_id, p). The cut score is computed, not typed, and the admin panel can edit a rating and watch readiness recompute.
- Guard against leniency (George et al. 2006: Angoff passed 100% where norm-referencing passed 85%): floor every cut at 0.60 and add a second condition (two consecutive passes, or pass on two different forms).
- Runner-up: Bookmark method. It needs items ordered by empirical difficulty (IRT), which needs response data the team does not have. After the persona simulation produces response data, a bookmark-style sanity check can be shown as future work.

## 7. Mastery-criteria templates

All thresholds are design defaults to be replaced by Angoff ratings; each lives in seed data as `{criterion, evidence_type, threshold, source}` so judges can inspect and edit. Readiness per goal = min over stage scores (bottleneck), not the mean, and "demonstrated" requires every MUST row.

### 7.1 Software placement

| Hiring stage | Readiness measure | Evidence type (Miller) | Default threshold | MUST |
|---|---|---|---|---|
| Eligibility | CGPA vs company-tier cut-off, active backlogs | institute record | CGPA >= seed cut-off for target tier; backlogs = 0 | yes |
| Resume shortlist | verified projects, internship | project checkpoints, admin-entered internship (does) | >= 2 projects fully passed with authorship >= 0.6; 1 internship or equivalent is a bonus | yes (projects) |
| Online assessment: coding | timed coding mock, original problems, hidden tests | shows how | >= 2 of 3 problems fully solved in 90 min on 2 consecutive forms, or score >= Angoff cut | yes |
| Online assessment: aptitude | timed aptitude mock | shows how | >= Angoff cut (floor 60%) | no |
| Technical interview: DSA | skill mastery on must-have DSA skills | quiz + exercises + mock | every must-have skill >= 0.75, mean >= 0.80 | yes |
| Technical interview: CS fundamentals | OS, DBMS, networks, OOP clusters | quizzes from course content | each cluster >= 0.65 | yes |
| Technical interview: project deep dive | own-artefact viva | QLC score | >= 0.8 on the latest two checkpoints | yes |
| HR / behavioural | structured mock interview completed | checklist | completed once; advisory only | no |

### 7.2 Core chemical-engineering placement / GATE

| Stage | Readiness measure | Evidence type | Default threshold | MUST |
|---|---|---|---|---|
| Eligibility | CGPA cut-off, backlogs | institute record | seed cut-off; backlogs = 0 | yes |
| Aptitude + technical written test | timed core mock (original questions from course content) | shows how | >= Angoff cut on 2 forms | yes |
| Core knowledge | eight clusters: material and energy balances, thermodynamics, fluid mechanics, heat transfer, mass transfer, reaction engineering, process control, plant design and economics / safety | grades (decayed) + quizzes + numeric problem sets | each cluster >= 0.60, mean >= 0.75 | yes |
| Technical interview | design mini-project with perturbation viva | shows how | all milestones passed, balance closure within tolerance, viva >= 0.8 | yes |
| GATE route (optional branch of the goal) | GATE-pattern mock: 3 h, 100 marks, GA 15, Engineering Mathematics 13, MCQ negative marking 1/3 and 2/3, MSQ and NAT without negative marking | shows how | target score stored in seed with source (previous official qualifying mark plus a margin chosen by the student for PSU vs M.Tech) | yes if GATE branch chosen |
| Does | core internship / plant training | admin-entered | bonus | no |

Scope guard: GATE support = pattern-faithful mock assembled from course-content questions plus competency mapping to courses. No GATE question bank, no previous-year papers.

### 7.3 Higher studies and research

| Dimension | Evidence type | Default threshold | MUST |
|---|---|---|---|
| Academic standing | CGPA, grades in target-area courses | CGPA >= seed threshold; >= 3 target-area electives with grade >= 8/10 | yes |
| Depth in target area | advanced-topic quizzes and numeric sets | area clusters >= 0.75 | yes |
| Research skill: reproducible analysis | data-analytics project checkpoints (tests on seeded data) | all milestones passed, viva >= 0.8 | yes |
| Research skill: literature and writing | report checkpoint: structure checks, reference list well-formed, every in-text citation resolves to the list; analytic checklist (question stated, method, result with number, limitation) with quote-verified LLM extraction | structure 100%; advisory items reported, not gated | structure only |
| Does | BTP / research internship / paper entered by admin | recorded with document reference | bonus, strongly weighted |
| Admission tests | competency mapping only (quantitative and verbal reasoning electives; GATE branch reuses 7.2) | coverage listed, no readiness claim | no |

### 7.4 Civil services alongside the degree

| Dimension | Evidence type | Default threshold | MUST |
|---|---|---|---|
| Degree safety | CGPA trend, backlogs, credits on track | no backlog; CGPA not below student's own floor; credits on track | yes |
| Competency coverage | completed humanities / social-science / open electives mapped to broad competencies (polity and governance, economy, history and society, ethics, environment, quantitative reasoning, writing) | >= 5 of 7 competencies covered by a completed course with grade >= 7/10 | yes |
| Comprehension and reasoning | short timed reading / reasoning quiz built from course material | >= Angoff cut | no |
| Writing | essay checkpoint with structure checks (thesis, 3 arguments, counter-view, conclusion; word window) | structure 100%; quality advisory | no |
| Time feasibility | weekly hours available vs plan load | plan load <= declared hours | yes |

The product states "competency coverage achieved", never "exam ready". This follows the organiser clarification that out-of-curriculum goals get broad competency mapping only.

## 8. Readiness shown per stage (UI idea)

- One row per hiring stage with a traffic light, the evidence behind it, the Miller level reached, and the single next action that would move the bottleneck stage.
- Horizon: the placement season is fixed (December at the site I opened; PPTs from August). The plan therefore has a hard end date; within the last 6 weeks the system stops adding new topics and schedules only mocks and revision of the weakest must-have skills. Before that, a missed checkpoint is rescheduled at most twice, then the system proposes dropping a non-must item and shows the readiness cost.

## 9. Ideas that are unlikely to be common across teams

1. Own-artefact viva with a computed answer key after every checkpoint (QLC for code, perturbation questions for chemical design). Research-backed, deterministic, about two days of work.
2. "Works but not explained" as a first-class evidence state that lowers evidence weight instead of failing the student.
3. Stage-mapped readiness with bottleneck (min) aggregation and a Miller-level ceiling.
4. Angoff ratings stored as seed data so every threshold is explainable and editable in the admin panel.
5. Verified project card (Open Badges 3.0-shaped JSON) echoing the placement office's project verification step.
6. "Grade it 10 times" admin button that shows identical hashes: a direct answer to the organisers' determinism remark.
7. Per-student parametrised design instances so two students cannot share answers and re-attempts are new variants.

## 10. Effort (4-6 students, 3-4 weeks)

| Item | Effort |
|---|---|
| Runner service + hidden tests harness | 2-3 person-days |
| qlcpy integration + timed viva UI | 2 person-days |
| 6 project templates, about 20 checkpoints, reference solvers for 2 chemical projects | 5-6 person-days |
| Goal templates as seed JSON + readiness computation | 2 person-days |
| Angoff session + storing ratings | 0.5 day for 3-4 people |
| Text mock interview blueprint | 2 person-days |
| OB 3.0-shaped export | 0.5-1 person-day |
| Optional LLM quote-verified extraction | 1 person-day, last |

## 11. Open risks

- qlcpy maintenance status unknown; Python only. Pin, vendor, run only inside the runner.
- QLCs can be answered by an LLM (Lehtinen et al. 2024); timers and per-student dynamic values reduce but do not remove this. Present it as reliability weighting, not cheating detection.
- Hiring-stage composition for software and core roles is unverified from primary sources in this pass.
- GATE 2027 details not checked; pattern values above are for GATE 2026.
- Open Badges 3.0 document was revised on June 29, 2026; re-check field names.
- VALUE rubric reuse terms beyond "freely available for educators to adapt and use" were not found; do not copy descriptor text.
- Self-written sandbox is defence in depth, not a security boundary proven against a determined attacker; acceptable for a competition demo if the runner has no secrets and no network.

## 12. URL list

- https://arxiv.org/abs/2103.11138
- https://arxiv.org/abs/2104.06710
- https://api.semanticscholar.org/graph/v1/paper/DOI:10.1145/3502718.3524761
- https://arxiv.org/abs/2306.16267
- https://arxiv.org/abs/2404.11734
- https://arxiv.org/abs/2311.14903
- https://arxiv.org/abs/2410.01010
- https://api.semanticscholar.org/graph/v1/paper/DOI:10.1145/3287324.3287489
- https://arxiv.org/abs/2310.00658
- https://arxiv.org/abs/2306.02608
- https://www.frontiersin.org/journals/education/articles/10.3389/feduc.2018.00022/full
- https://api.crossref.org/works/10.1016/j.edurev.2007.05.002
- https://api.semanticscholar.org/graph/v1/paper/DOI:10.1002/j.2333-8504.2003.tb01908.x
- https://api.semanticscholar.org/graph/v1/paper/DOI:10.1097/00001888-199009000-00045
- https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:10.1186/1472-6920-6-46&format=json&resultType=core
- https://www.imsglobal.org/spec/ob/v3p0/
- https://www.imsglobal.org/spec/clr/v2p0/
- https://www.aacu.org/initiatives/value-initiative/value-rubrics
- https://www.aacu.org/initiatives/value-initiative/value-rubrics/value-rubrics-problem-solving
- https://www.abet.org/accreditation/accreditation-criteria/criteria-for-accrediting-engineering-programs-2025-2026/
- https://gate2026.iitg.ac.in/
- https://gate2026.iitg.ac.in/question-paper-pattern.html
- https://spo.iitk.ac.in/companies
- https://spo.iitk.ac.in/students
- https://github.com/teemulehtinen/qlcpy
- https://raw.githubusercontent.com/teemulehtinen/qlcpy/main/LICENSE
- https://raw.githubusercontent.com/engineer-man/piston/master/license
- https://raw.githubusercontent.com/judge0/judge0/master/LICENSE
