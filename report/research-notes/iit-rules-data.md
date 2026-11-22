# Track notes: public IIT curricula and academic rules, rules-as-data, data-quality protocol

Date of research: 2026-11-12.

## 0. Method and limits (read first)

- The session's WebSearch budget was already exhausted when this track started, so NO web searches were run.
  I did not route around that through other search services. Everything below comes from directly fetching
  official URLs (institute sites, UGC gazette copy, W3C, OMG, arXiv, GitHub) and extracting PDF text locally
  with pdftotext.
- Opened and read (text extracted): IIT Delhi Courses of Study 2025-26 "UG Programme Rules" and "General Rules"
  (file dated 03-02-2026); IIT Bombay UG Rule Book (file dated 14.08.2026); IIT Kanpur UG Manual; IIT Madras
  B.Tech Ordinances 2015; IIT Guwahati B.Tech Ordinances (2010 file, page warns "Several clauses ... are amended");
  IIT Kharagpur UG Rules and Regulations ("Updated January 2024", applies up to admission batch 2023);
  IIT Kanpur class-scheduling slots (odd semester 2026); IIT Madras slot timetable page; UGC SWAYAM Regulations 2021.
- Not opened / failed: IIT Roorkee (all guessed URLs 404), IIT BHU (not attempted), IIT Hyderabad (landing page only;
  no rule text), AICTE SWAYAM gazette (link found, not read), ISO/IEC 25012 on iso.org (403), ACM DL (403),
  Degree Works / uAchieve / Stellic documentation (not opened; statements about them are from prior knowledge, low confidence).
- Paper discovery was limited to papers whose identifiers I already knew; no literature search was possible.

## 1. What IITs publish openly (no login) - verified URLs

| Institute | Document | URL | Opened? |
|---|---|---|---|
| IIT Delhi | Curriculum index (CoS by year, prospectus) | https://home.iitd.ac.in/curriculum.php | yes |
| IIT Delhi | CoS 2025-26 UG Programme Rules | https://home.iitd.ac.in/uploads/UG%20Programme%20Rules/CoS-02025-26__UG-Programme-Rules__03-02-2026.pdf | yes, read |
| IIT Delhi | CoS 2025-26 General Rules (credit definition, grades, prerequisites, registration limits) | https://home.iitd.ac.in/uploads/General%20Information/CoS-02025-56__General-Rules__03-02-2026.pdf | yes, read |
| IIT Delhi | CoS 2024-25 course descriptions | https://www.iitd.ac.in/uploads/Course%20Descriptions/CoS%202024__Course%20Descriptions%20Changed.pdf | link only |
| IIT Delhi | Course catalogue site referenced in rules | https://courses.iitd.ac.in/ | not opened |
| IIT Bombay | Rules index | https://acad.iitb.ac.in/academics/rules | yes |
| IIT Bombay | UG Rule Book | https://acad.iitb.ac.in/sites/default/files/UG_RULE%20BOOK_14.08.2026.pdf | yes, read |
| IIT Bombay | Calendar and timetable | https://acad.iitb.ac.in/academics/calendar-and-timetable | link only |
| IIT Bombay | Course listing (ASC) | https://portal.iitb.ac.in/asc/Courses | link only |
| IIT Bombay | ASP / academic probation | https://acad.iitb.ac.in/academics/arp | link only |
| IIT Kanpur | DoAA index | https://www.iitk.ac.in/doaa/ | yes |
| IIT Kanpur | UG Manual | https://www.iitk.ac.in/doaa/data/UG_Manual.pdf | yes, read |
| IIT Kanpur | Courses of study | https://www.iitk.ac.in/doaa/courses-of-study | link only |
| IIT Kanpur | Course templates (Y22+) | https://www.iitk.ac.in/doaa/course-templates | link only |
| IIT Kanpur | Class scheduling slots (odd / even) | https://www.iitk.ac.in/doaa/data/Class_schedule_2026_Odd.pdf , https://www.iitk.ac.in/doaa/data/Class_schedule_2026_EVEN.pdf | odd: read |
| IIT Kanpur | Course schedule 2026-27-I | https://www.iitk.ac.in/doaa/data/Course_Schedule_2026-27-1.pdf | link only |
| IIT Kanpur | Minors list | https://www.iitk.ac.in/doaa/data/minors-at-iitk-updated.pdf | link only |
| IIT Madras | Ordinances index | https://www.iitm.ac.in/academics/academic-services/ordinances | yes |
| IIT Madras | B.Tech ordinance 2015 | https://www.iitm.ac.in/sites/default/files/Ordinances/b.tech-2015.pdf | yes, read |
| IIT Madras | Slot timetable | https://www.iitm.ac.in/academics/academic-services/timetable | yes, read |
| IIT Madras | Academic curricula / calendar | https://www.iitm.ac.in/academics/academic-curricula , https://www.iitm.ac.in/academics/academic-calendar | link only |
| IIT Guwahati | Academic section index | https://www.iitg.ac.in/acad/ | yes |
| IIT Guwahati | B.Tech/B.Des ordinances | https://iitg.ac.in/acad/pdfs/ordinances/BTechOrdinances2010.pdf | yes, read |
| IIT Guwahati | Offered courses, timetable, calendar, B.Tech structures | https://iitg.ac.in/acad/offered_courses.php , https://iitg.ac.in/acad/time_table.php , https://iitg.ac.in/acad/academic_calendar.php , https://iitg.ac.in/acad/programmes/bachelors.php | link only |
| IIT Kharagpur | Academics nav | https://www.iitkgp.ac.in/navpage/academics | yes |
| IIT Kharagpur | UG Rules and Regulations | https://www.iitkgp.ac.in/assets/pdf/stu_ad.pdf | yes, read |
| IIT Kharagpur | UG curricula, calendar | https://www.iitkgp.ac.in/curricula-ug , https://www.iitkgp.ac.in/academic-calendar-ug | link only |
| IIT Hyderabad | Academics landing | https://www.iith.ac.in/academics/ (calendars: https://iith.ac.in/academics/calendars-timetables/) | landing only |
| UGC | SWAYAM credit framework regs 2021 (gazette copy hosted by SWAYAM) | https://storage.googleapis.com/swayam2_central/swayam1/UGC_Gazette-Credit_Framework_for_Online_Courses_through_SWAYAM.pdf | yes, read |
| SWAYAM | About page (links UGC and AICTE gazettes) | https://swayam.gov.in/about | yes |

Observation: every surveyed IIT publishes (a) a rule book / ordinance PDF, (b) a curriculum document with L-T-P-C and
prerequisites, (c) a slot grid and semester course schedule, (d) an academic calendar. Some course-syllabus pages are
intranet-only (IIT Guwahati "Courses & Syllabi" and "General Time Table" point to intranet.iitg.ac.in). For the team's own
institute the same four document types are what to mine.

## 2. Rule taxonomy with real example values

All values below were read from the extracted PDF text. Use them as REALISTIC RANGES for sanity checks; the product
must load its own institute's values.

### 2.1 Credit unit and workload (L-T-P-C semantics)

| Institute | Definition (source) | 3-0-0 lecture course | Implied total weekly hours |
|---|---|---|---|
| IIT Delhi | 1 lecture or tutorial hour/week over a 14-week semester = 1 credit; 1 practical hour = 0.5 credit. Self-study 1-2 h/week per L/T credit (1000-6000 level), 3 h for 7000-8000 level; practicals 1 h per 2 h. (General Rules 2.3) | 3 credits | 3 contact + 3 to 6 self-study |
| IIT Bombay | "C = 2xL + 2xT + P" (Rule Book glossary); example 2-1-0 = 6 credits | 6 credits | about 6 |
| IIT Kanpur | "C=3L+2T+P+A" where A = additional hours for assignments/projects; credits indicate contact plus self-study hours per week (UG Manual 4.3.6) | 9 credits | 9 |
| IIT Madras | 1 credit = 50 minutes of effort per working week; 1 lecture credit-hour assumed to need 2 credit-hours outside class, so 3 lectures/week = 9 credits; 60 credits/semester = "about 50 clock hours every week" (R.2.9) | 9 credits | 7.5 clock hours |
| IIT Guwahati | 2 credits per lecture / tutorial / studio period, 1 credit per lab hour (cl. 7.1); L-T-P loading must not exceed 32 contact hours/week (cl. 9.3) | 6 credits | not stated |
| IIT Kharagpur | L-T-P gives contact hours per week (cl. 15) | - | - |

Workload model to implement (credit-scale independent; store L, T, P and never infer hours from C alone):

    contact_hours  = L + T + P
    self_study     = a*L + b*T + c*P          # defaults a=2.0, b=1.0, c=0.5 ; all three live in rule_params
    weekly_hours   = contact_hours + self_study  (+ A if the institute publishes it)
    semester_load  = sum(weekly_hours over registered courses)
    feasible       = semester_load + sum(plan_extra_hours) <= student.available_weekly_hours

With a=2, b=1, c=0 this reproduces IIT Kanpur's C exactly and IIT Madras's 3 -> 9 mapping; IIT Delhi states a range (a in 1..2).
Sanity anchor: IIT Madras equates the semester maximum with about 50 clock hours/week; IIT Kanpur's normal load is 50 credits
(= about 50 h/week under its formula). So a full-load student has roughly 0-10 spare hours/week for off-curriculum goals (SWE prep).
This is the number the planner should surface when a ChemE student asks for 15 h/week of DSA practice on top of a full load.

### 2.2 Per-semester credit limits and overload

| Institute | Min | Normal / max | Overload rule | Source |
|---|---|---|---|---|
| IIT Delhi | 12 | 24 (first 5 semesters) | up to 26 for at most 2 semesters; up to 28 by Dean for capability-linked options; probation max 18; slow-paced max 18 (min earn 9) | General Rules 3.12; UG Rules 1.5, 1.7 |
| IIT Bombay | 18 | by academic standing: Cat I (CPI >= 8, no outstanding FR/DX/DR in core) 54; Cat II-IV 48; Cat V 36; Cat VI (ASP: FR/DX worth 36 core credits) 24 | "cannot be exceeded under any circumstances"; 8th-semester students up to 54 on advisor recommendation | Rule Book 5.1, 5.2 |
| IIT Kanpur | 35 (27 if academically deficient) | 50 normal, 65 max | CPI >= 8.5 may request up to 70; overload grades shown on transcript but not in SPI/CPI; summer max 27 | UG Manual 4.3.6 |
| IIT Madras | earn >= 30 in sem 1, then average 36/semester | 60 | Honours students may exceed 60 | R.2.9, R.7.1, R.10.1 |
| IIT Guwahati | 30 | 48 excluding minor | <= 32 contact hours/week | cl. 9.3 |

Design consequence: "max credits" is NOT a scalar. It is a decision table keyed on academic standing (CPI band, backlog status,
probation flag, semester number). Model it as a first-hit decision table.

### 2.3 Degree totals (fingerprint the credit scale)

IIT Delhi 142-155 credits + 8 non-graded units (dual degree 178-200); IIT Bombay 266-282 (B.Tech, till 2021 batch) + 24 honours;
IIT Guwahati 290-310; IIT Madras 432 +/- 2 (Honours 459 +/- 2). IIT Delhi also defines exit awards: Certificate at 34 credits,
Associate at 72, Intermediate B.Tech at 108 (UG Rules 1.1).

### 2.4 Minor / honours / specialisation

| Institute | Requirement | Eligibility and timing | Source |
|---|---|---|---|
| IIT Delhi | Minor or departmental specialisation = 20 credits in a predefined set; 9 open-category credits may double count, so 11 additional; a minor course that overlaps the student's own core/elective does not count toward the 20 | no CGPA cut-off stated; honours = +18 dept credits, "no minimum CGPA criteria" | UG Rules 1.7 |
| IIT Bombay | Minor = 30 additional credits outside major; Honours = +24 credits | minor courses pre-registered and "allotted on the basis of highest CPI"; must finish within programme duration; more than one minor allowed if timetable permits | Rule Book 2.5.1-2.5.3, 4.8 |
| IIT Kanpur | Minor = 27-44 credits of specified courses; may sit in OE/DE/ESO slots | "There is no CPI criterion to apply for Minors"; seat-limited; retrospective claim in final semester allowed; multiple minors allowed | UG Manual 7.4 |
| IIT Guwahati | 5 courses, each >= 6 credits; total 30-36 | all first-two-semester credits cleared and CPI >= 6.5; selection by CPI merit; effective from 3rd semester; opt-out is irreversible | cl. 8.2-8.11 |
| IIT Kharagpur | six or more subjects; at least three as additional credits; minor GPA >= 6.00 | register at start of 5th semester; CGPA >= 7.5 and no backlog; registration lapses if both SGPA and CGPA fall below 8.0; finish by 8th semester (B.Tech) | cl. "Minor in a Discipline" 21.1-21.6 |
| IIT Kharagpur | Micro-specialisation = 3-4 subjects (10-14 credits): foundation + 1-2 electives + project | - | cl. 22.x |
| IIT Madras | Honours: +27 P-category credits, no U or W grade | opt during 4th semester with CGPA >= 8.5 at end of 3rd | R.1.12, R.2.6 |

Edge-case personas this gives for free: student at CPI 6.4 vs 6.5 (minor cut-off), student whose CGPA drops below the
maintenance threshold after joining a minor, student whose minor course overlaps a core course, student trying a second minor
under a credit cap.

### 2.5 Grading scale and GPA formula (a real pitfall)

- IIT Delhi: A 10, A(-) 9, B 8, B(-) 7, C 6, C(-) 5, D 4, F 0; E/I temporary; NP/NF audit. SGPA = points secured in passed
  courses / credits REGISTERED that semester (excluding audit); CGPA = cumulative points / cumulative EARNED credits. Worked
  example in the document: 17 registered, 15 earned -> CGPA 7.333. A separate DGPA uses best valid credits per category.
- IIT Bombay: AP 10 (capped at 2 percent of class, classes > 50), AA 10, AB 9, BB 8, BC 7, CC 6, CD 5, DD 4, FR 0, DX (attendance
  below 80 percent, not in CPI). "The CPI will reflect the failed status in case of FR grade(s), till the course(s) is/are cleared."
- IIT Kanpur: A* 10, A 10, B+ 9, B 8, C+ 7, C 6, D+ 5, D 4, E 0, F 0; S/X not in CPI.
- So the "CGPA formula" differs in whether failed credits sit in the denominator. Implement GPA as a configurable function:
  `denominator in {registered, earned}`, `failed_counts_until_cleared: bool`, `replace_on_repeat: bool`.

### 2.6 Attendance

IIT Bombay 80 percent (else DX grade, no medical concession); IIT Madras 85 percent (else W = registration cancelled, core must be
repeated; codes VG >= 95, G 85-94, P < 85); IIT Guwahati 75 percent (else debarred from end-sem and F); IIT Delhi: policy set per
course by coordinator, 75 percent needed for I-grade or audit-pass.

### 2.7 Failed courses and backlogs

- IIT Bombay: institute core courses expected in both semesters; priority to core courses that are prerequisites; ASP when FR/DX
  reach 36 core credits; category V if < 18 credits earned in either of last two semesters.
- IIT Guwahati: F in compulsory -> summer-term exam or repeat when next offered; F in elective -> may substitute another elective of
  the same group; must pass all first-year courses before registering for third-year courses.
- IIT Madras: backlog courses registered first, oldest first; load restricted to average credit-clearance of last two semesters.
- IIT Delhi: failed core may be done once in self-study mode (<= 5 credits) or, for failed students, up to two courses via NPTEL.

### 2.8 Prerequisites and waivers

- IIT Delhi: prerequisite may be course(s), a minimum number of EARNED CREDITS, or both (e.g. 7000-level needs 75 earned credits;
  B.Tech Project Part-I needs 100). Relaxation needs Departmental Faculty Advisor + Chairperson approval. Precluded / equivalent
  course sets: no credit for two overlapping courses.
- IIT Kanpur: an E grade is a fail, but with instructor + DUGC approval the student may register for courses that list it as prerequisite.
- IIT Kharagpur: teacher may waive a prerequisite "if he/she is satisfied through a test".
- IIT Bombay: instructor approval when prerequisite not completed (summer courses clause).
- So prerequisite = boolean tree over {course passed, min grade, min earned credits, co-requisite} + `waivable_by` metadata. The
  buddy must never auto-waive; it reports "blocked, waiver possible via <authority>".

### 2.9 Branch change

IIT Delhi: end of first year only; CGPA > 8.00 (GE/OBC/EWS) or > 7.00 (SC/ST/PwD); all first-year credits; target branch <= 115
percent and source >= 85 percent of sanctioned strength; branch-specific course with >= B (e.g. Chemical Engg needs Mathematics II).
IIT Kanpur: after 2nd semester, no failed first-year course ever. IIT Kharagpur: target branch <= 110 percent of sanctioned intake.
IIT Hyderabad: news item says branch change is discontinued (title only seen).

### 2.10 MOOC / NPTEL / SWAYAM credit

- National: UGC (Credit Framework for Online Learning Courses through SWAYAM) Regulations 2021, notified 25 March 2021,
  superseding the 2016 regulations. Reg. 4(7): an institution "may allow only up to forty per cent. of the total courses, being
  offered in a particular programme in a semester" through SWAYAM. Reg. 3(f): one credit = study effort "equivalent to fifteen
  hours classroom teaching". Reg. 5(2): internal assessment max 30 percent. Reg. 6(2): "No university shall refuse any student for
  credit mobility". Applies to universities under the UGC Act; IITs set their own (tighter) caps - see next lines.
- IIT Bombay: max 12 credits of NPTEL/SWAYAM in lieu of department/institute electives (24 for ASP or extension-year students);
  12-week course = 6 credits (8 in special cases), 8-week = 3 or 4 (Rule Book 7, 7.1).
- IIT Kanpur: at most one pre-approved 9-credit (12-week) MOOC/NPTEL as open elective, S/X grade, proctored exam.
- IIT Delhi: "The Swayam (NPTEL) courses can be considered for credit waiver. There will be no credit transfer."; pre-2025 entry
  waiver of 8 credits; failed students up to two courses via NPTEL.
- Model: `mooc_policy {max_credits_total, max_courses_total, allowed_categories[], grade_mode (letter|S/X|waiver),
  equivalence[{weeks, credits}], requires_approval_by, requires_proctored_exam}`.

### 2.11 Drop / withdrawal deadlines

IIT Bombay: course adjustment about one week after semester start; later drops until 20-30 days after mid-sem provided >= 18
credits remain; the W grade was discontinued (269th Senate, 10 April 2026) - an example of a rule changing this year. IIT Kanpur:
add-drop window; late drop until about four weeks before last class; total late-dropped credits <= 44 over the programme; load must
stay >= bracket minimum. IIT Delhi: cannot withdraw below 12 credits; semester withdrawal after > 20 working days of medical absence,
never after major tests start.

### 2.12 Probation / warning / termination

IIT Delhi: >= 12 earned credits each semester else probation; second consecutive miss -> termination proceedings; end of year 1
>= 23 credits (>= 19 SC/ST/PwD) else optional one-time restart; < 28 credits -> eligible for slow-paced programme. IIT Kanpur:
Warning / Academic Probation defined by semester credits SC, total credits TC and semester count N (e.g. AP if SC >= 30 and
TC < (24+N)N); registration limits 35-49 (WR) and 27-38 (AP). IIT Madras: CGPA >= 5.0 and credit-earning floor else warning.

### 2.13 Slot clash

IIT Kanpur: "Courses with a timetable clash will be dropped automatically from students' online registration form."
IIT Bombay: audit allowed only if "there is no slot clash".

### 2.14 Dual-degree conversion and other

IIT Delhi: apply at end of 3rd year; credit relaxations (same-dept M.Tech: 6 OE/OC + 6 DE reduced, 6 PC waived);
assistantship needs 135 earned credits and GATE or CGPA > 8.0. IIT Kanpur: double major, dual degree categories A/B/C.
IIT Bombay: IDDDP guidelines PDF.

## 3. Slot-based timetables and "offered in odd/even"

How it works (two real designs):
- IIT Madras: letter slots A-H, J (4 h/week), K-M (3 h/week), P-T (3-hour lab afternoons); a slot is a fixed set of
  (day, period) cells; a course occupies one slot; first-year has its own grid.
- IIT Kanpur: 76 named slot patterns for the odd semester (e.g. "CORE 8: Lec M,W,Th,F 08:00-08:50", "DE-1: Lec M,Th 09:00-10:15",
  "OE-3: Lec W,F 10:35-11:50"); slot families are tied to course category (core / DE / OE / PG), which is how the institute
  guarantees that a core course never clashes with the open-elective band.

Data model:

    slot(slot_id, term_parity)                       # e.g. "DE-1", odd
    slot_meeting(slot_id, day, start, end, kind)     # kind in lecture|tutorial|lab
    offering(course_code, acad_year, term, slot_id, lab_slot_id?, capacity?, instructor?, source_id)
    course.offered_terms = ["odd"] | ["even"] | ["odd","even"] | ["summer", ...]   # derived, with evidence count

    def clash(o1, o2):
        if o1.slot_id == o2.slot_id: return True
        return any(m1.day == m2.day and m1.start < m2.end and m2.start < m1.end
                   for m1 in meetings(o1) for m2 in meetings(o2))

Rules of use:
1. `offered_terms` is a HARD constraint for multi-semester planning (a course offered only in odd semesters cannot be placed in an
   even one). Derive it from the curriculum template semester number plus the last 2-3 years of course schedules; store
   `offered_terms_evidence` (years seen) so the explainer can say "offered in odd semester in 3 of last 3 years".
2. Slot clash is a HARD constraint only for the semester whose timetable is published (current / next). For later semesters the slot
   is unknown: treat as a soft warning using last year's slot, never as a blocker.
3. Student preference "courses not to be taken together" is the same predicate with a user-supplied pair list.
4. Judges will inject a new course through the admin page: the admin form must require offered_terms and (optionally) slot so the
   new course is plannable immediately.

## 4. Rules as data - recommended representation

### 4.1 Decision

One `rules.json` (plus `rule_params.csv`) of typed rule records, three body kinds, evaluated by a small in-house deterministic
evaluator (about 200 lines of Python). No rule threshold appears in code or in a prompt.

    {
      "rule_id": "LOAD_MAX_BY_STANDING",
      "kind": "decision_table",            // decision_table | predicate | requirement_tree
      "category": "credit_load",           // taxonomy from section 2
      "scope": {"programmes": ["*"], "batches": ["2023+"], "phase": "registration"},
      "severity": "hard",                  // hard | soft | advisory
      "waivable_by": null,                 // e.g. "faculty_advisor+dean"
      "inputs": ["cpi", "has_core_backlog", "on_probation"],
      "table": {"hit_policy": "first", "rows": [
          {"when": {"on_probation": true},                      "then": {"max_credits": 24}},
          {"when": {"cpi": {">=": 8.0}, "has_core_backlog": false}, "then": {"max_credits": 54}},
          {"when": {},                                           "then": {"max_credits": 48}}]},
      "message": "Max {max_credits} credits this semester because {matched_row_reason}.",
      "source": {"source_id": "SRC-RULEBOOK-2026", "locator": "sec 5.2", "quote_sha256": "..."},
      "effective_from": "2026-07", "verified_by": ["p1","p2"],
      "tests": [{"given": {"cpi": 8.0, "has_core_backlog": false, "on_probation": false}, "expect": {"max_credits": 54}},
                {"given": {"cpi": 7.99, "has_core_backlog": false, "on_probation": false}, "expect": {"max_credits": 48}}]
    }

Predicate body (JSON-logic style: `{"operator": [args]}`, read-only `var` access, no side effects):

    {"rule_id": "MINOR_ELIGIBILITY", "kind": "predicate",
     "expr": {"and": [{">=": [{"var": "cpi"}, {"param": "minor_min_cpi"}]},
                      {"==": [{"var": "backlog_count"}, 0]},
                      {">=": [{"var": "semester"}, {"param": "minor_apply_semester"}]}]}}

Requirement tree body (degree audit, minor, honours, prerequisite expressions):

    {"type": "ALL_OF", "children": [
       {"type": "COURSE", "code": "CS201", "min_grade": "D"},
       {"type": "N_OF", "n": 2, "children": [{"type":"COURSE","code":"CS301"}, {"type":"COURSE","code":"CS302"}, {"type":"COURSE","code":"CS305"}]},
       {"type": "MIN_CREDITS", "credits": 20, "from": {"tag": "minor:cse"}, "max_double_count": 9,
        "exclude": {"tag": "student_core"}},
       {"type": "MIN_EARNED_CREDITS", "credits": 75}]}

Node vocabulary (closed set of 7): COURSE, ALL_OF, ANY_OF, N_OF, MIN_CREDITS(from set/tag, with max_double_count and exclude),
MIN_EARNED_CREDITS, NOT_WITH (antirequisite / precluded set). The audit returns, for every node, satisfied / partially / unsatisfied
plus the courses that were applied - which is exactly what the "explain" feature and the admin page need.

Why this shape:
- The verified rule types fall into exactly three structures: table lookups keyed on standing (2.2), boolean eligibility checks
  (2.4, 2.9), and "choose/accumulate from a set" requirements (2.3, 2.4, 2.8).
- Each record carries its own source locator and test cases, which is what the Data/KB and Engineering criteria ask for.
- Admin edits are plain row edits; re-validation = re-run evaluator; no redeploy.
- Explanations are generated from the matched row / failing node, not from an LLM.

Runner-up 1: DMN decision tables + FEEL (OMG standard; current formal version 1.6, 1.7 beta listed September 2026). Lost because it
needs a rules engine (typically JVM), covers only the table-shaped third of the rules, and is harder to edit from a simple admin page.
We keep its two best ideas: decision tables and an explicit hit policy.
Runner-up 2: plain JsonLogic everywhere (jsonlogic.com: "Terse", "Consistent", "Secure", "Flexible"; never uses eval; json-logic-js is
MIT). Lost only as the SOLE representation: "any 2 of these 5" and "20 credits from this set, at most 9 double-counted" become
unreadable in pure JsonLogic. We keep its expression syntax for predicates.
Runner-up 3: rules in Python code. Lost: not traceable, not editable from admin, and the judges explicitly inject data through the admin panel.

### 4.2 How degree-audit products do it (prior knowledge, NOT opened in this session - low confidence)

Ellucian Degree Works encodes requirements in a block language ("Scribe") with blocks, rules, qualifiers such as MinGPA / MaxCredits /
ShareWith / exceptions; CollegeSource uAchieve uses requirement -> sub-requirement -> course-list encodings; Stellic exposes a
requirement-tree builder. All three converge on the same idea as 4.1: a tree of requirement nodes with counting/credit qualifiers and
explicit double-counting ("share") rules, plus per-student exceptions. The one feature worth copying that is easy to forget is the
EXCEPTION record: `exception(student_id, rule_id, type: waive|substitute, detail, approved_by, source)` so an admin-injected
prerequisite waiver or course substitution changes the audit without editing the rule. An open example of a text requirement format
is MIT FireRoad's requirements lists (repo https://github.com/venkatesh-sivaraman/fireroad-server, MIT licence shown on the repo
page; the format documentation itself was not found on the pages opened).

### 4.3 Literature anchors that were verified

- Parameswaran, Venetis, Garcia-Molina, "Recommendation systems with complex constraints: A course recommendation perspective",
  ACM TOIS 29, 20:1-20:33, 2011 (metadata verified via Semantic Scholar DOI lookup; abstract not available there).
- Xu, Xing, van der Schaar, "Personalized Course Sequence Recommendations", arXiv:1512.09176 (DOI 10.1109/TSP.2016.2595495):
  forward-search backward-induction to shorten time to graduation under prerequisites and course availability, plus a contextual
  bandit; evaluated on UCLA MAE student data; abstract gives no numbers.
- Heileman, Abdallah, Slim, Hickman, "Curricular Analytics", arXiv:1811.09676 (2018): curriculum as prerequisite graph with
  structural complexity measures related to student success.
- Jiang, Pardos, Wei, "Goal-based Course Recommendation", arXiv:1812.10078 (2018): RNN recommender for preparing for a target
  course; authors note results do not establish causal effectiveness.

## 5. Data-quality protocol

### 5.1 Frameworks

- ISO/IEC 25012 data quality model. Verified on iso25000.com: accuracy = "The degree to which data has attributes that correctly
  represent the true value" (syntactic and semantic); completeness = "The degree to which subject data associated with an entity
  has values for all expected attributes"; consistency = "free from contradiction and are coherent with other data". Credibility,
  currentness, accessibility are named there; the full 15-characteristic list (including traceability) sits in an image I could not
  read, and iso.org returned 403 - cite the standard number but check the wording before quoting traceability/currentness definitions.
- Datasheets for Datasets (Gebru et al., CACM Dec 2021, arXiv:1803.09010): document motivation, composition, collection process,
  recommended uses.
- Data Cards (Pushkarna, Zaldivar, Kjartansson, FAccT 2022, arXiv:2204.01075): structured summaries across the dataset lifecycle;
  lessons from deploying more than 20 Data Cards.
- W3C PROV-DM (W3C Recommendation, 30 April 2013): Entity, Activity, Agent; wasGeneratedBy, used, wasDerivedFrom, wasAttributedTo,
  wasAssociatedWith. Use the vocabulary, not the RDF stack.
- Batini, Cappiello, Francalanci, Maurino, "Methodologies for data quality assessment and improvement", ACM Computing Surveys 41,
  16:1-16:52, 2009 (metadata verified).
- Tools: JSON Schema for nested JSON (rules, requirement trees); Frictionless Table Schema for CSV (required, unique, enum, pattern,
  minimum/maximum, primaryKey, foreignKeys); pandera (MIT; pandas/polars backends) for cross-column checks.

### 5.2 Provenance model (PROV-lite, 3 tables)

    source(source_id, doc_type, title_public, version_date, retrieved_at, sha256, licence_note, url_sealed)   # prov:Entity
    extraction(extraction_id, source_id, method: manual|script|llm_assisted, agent, performed_at)             # prov:Activity + Agent
    field_provenance(entity_type, entity_id, field, source_id, locator, extraction_id,
                     reliability: official|derived|inferred, verified_by, verified_at)

Every KB row gets a row-level `source_id` + `locator` (page/section); field-level provenance is mandatory only for rule thresholds,
credits, prerequisites and offered_terms (the fields a plan's validity depends on). `reliability=inferred` marks anything a human or
LLM derived (e.g. skill tags) so the admin page can show it differently. This mirrors the brief's requirement to weigh student
profile evidence by source reliability, applied to the KB itself.

### 5.3 Checks and metrics to report (the QA report page)

| Dimension | Check | Metric | Target |
|---|---|---|---|
| Accuracy | Independent double-entry verification against source by a second person, stratified random sample: 100 percent of rule records and thresholds; 25 percent of courses (all fields); 10 percent of modules/questions | field error rate with 95 percent upper bound (0 errors in n fields -> upper bound about 3/n) ; inter-annotator agreement on skill tags (Cohen kappa) | <= 1 percent field errors; 0 errors in rules; kappa >= 0.7 |
| Accuracy (syntactic) | JSON Schema / Table Schema / pandera validation in CI and at container start | percent rows valid | 100 |
| Completeness | required-field fill rate per entity; coverage of brief targets (programmes, courses, modules, skills, questions) | percent non-null per field; counts vs target | 100 required; optional reported per field |
| Completeness (structural) | every skill has >= 1 module and >= 3 questions; every module has >= 1 resource; every course has syllabus topics | coverage percent | 100 |
| Consistency | credits == f(L,T,P) under the institute formula; prerequisite graph acyclic; no dangling codes; prerequisite's template semester < dependent's; offered_terms parity matches template semester; category credit sums == programme total; semester template within min/max load; no duplicate codes; minor course lists exist in catalogue | number of violations per check | 0 |
| Currency | source version_date and retrieved_at on every record; staleness flag when source older than current academic year; build-time (offline) link check of external resource URLs with last_checked date | percent records from current-year sources; percent links alive at build | >= 95 ; >= 98 |
| Traceability | source_id + locator present; sha256 of source file stored; locator spot-check (open source at locator, find the value) on 30 random fields | percent fields with source; locator hit rate | 100 for rules/courses; >= 95 overall; 30/30 |
| Rule correctness | every rule has >= 3 tests (pass, fail, boundary); mutation check: perturb each threshold by one step, at least one test must fail; 10 hand-audited golden student records with expected audit output | rules, tests, pass rate, mutation kill rate, golden agreement | 100 ; >= 90 ; 10/10 |
| Determinism | run full plan validation twice on all personas | identical hashes | 100 percent |

Why "rule of three": with n verified fields and zero errors found, the one-sided 95 percent upper bound on the error rate is about 3/n,
so verifying 300 fields with 0 errors supports "<= 1 percent error" - a defensible sentence for the report.

Deliverables: `DATASHEET.md` (Gebru sections), one-page data card, `quality_report.json` generated by `make qa`, shown read-only in the
admin page; `tests/rules/` auto-generated from the `tests` arrays; a CHANGELOG of KB versions.

Admin-edit hook: on any admin write -> re-run schema validation + consistency checks for the touched entity -> if valid, bump
`kb_version`, re-run plan validation for affected students, and store a plan-diff with reasons. Invalid edits are rejected with the
failing check named (this is itself a demo-able feature).

## 6. Anonymising institute identity while keeping real metadata

Approach: deterministic pseudonymisation at build time with a sealed mapping.
1. Course codes: map department prefix to a neutral prefix and keep the level digit and relative ordering (e.g. real "XYZ2xx" ->
   "CHE2xx"). Mapping CSV lives outside the image; the seed loader only sees pseudonymous codes.
2. Keep unchanged: titles (generic ones), L-T-P, credits, prerequisite structure, semester, category, syllabus topics, real thresholds.
3. Replace: institute name, department/centre/school proper names, faculty names (if listed -> "Faculty-017" with real research-area
   tags), committee acronyms, building/hostel names, senate-meeting references, URLs to the institute domain.
4. Sources: public tier shows `doc_type + version_date + section + sha256`; the sealed tier (real URL, file) is kept in a separate
   file handed to organisers on request. Traceability is preserved without printing the institute name.

What else leaks identity (checked against the documents read):
- The credit scale and formula: 142-155 total credits, "C=3L+2T+P+A", 432 credits, "2 credits per lecture" each identify one institute.
- Grade labels: AP/AA/AB/BB (one institute), A*/B+ (another), A(-)/B(-) (another), S grade, EX.
- Slot names ("CORE 8", "DE-1", letter slots A-H/J), period timings (e.g. 14.00-15.15), semester naming (Autumn/Spring vs I/II vs
  Jul-Nov), 14-week semester.
- Rule vocabulary: "Category I-VI", "ASP", "DX", "Bracket-C1", "capability linked", "non-graded units", "micro-specialization",
  "SPI/CPI" vs "SGPA/CGPA".
- Unique programme names and minor names, unusual department mixes, course numbering pattern (4-digit vs 3-digit, letter suffixes).
- Verbatim syllabus sentences (searchable), PDF metadata, file names, screenshots, git history, crawler user-agent strings/URLs in
  raw crawl dumps, academic-calendar dates and local holidays, city/campus names in internship or club seed data.
Decision: do NOT distort real values (the brief says retain real metadata). Neutralise labels (rename grade letters only if the
organisers ask; otherwise keep) and state in the datasheet that structural fingerprints remain and are accepted. Paraphrase syllabus
text into topic lists rather than copying sentences (also the safer copyright position: facts such as codes, credits and
prerequisites are not expressive content, long verbatim syllabus prose is).

## 7. What to collect - effort for 2 people (plus a third as verifier)

| Item | Fields | Source doc type | Effort |
|---|---|---|---|
| 3 programme templates (Chemical Engg; a CS-type programme that supplies SWE courses/minor; one more) | semester-wise course list, category credit table, total credits | curriculum / Courses of Study | 0.5 day each |
| 40 courses | code, title, dept, L-T-P-C, type, template semester, offered_terms, prerequisites (tree), precluded set, objectives, syllabus topics, mode | course descriptions | about 15 min/course = 10 h, + 3 h verification |
| 35-45 rule records with tests | section 2 taxonomy | rule book / ordinances | 2 person-days |
| 2-3 minor / honours definitions as requirement trees | course lists, credits, eligibility | rule book + minor list | 0.5 day |
| Slot grid + one semester's offerings for the 40 courses | slot_meeting, offering | slot PDF + course schedule | 0.5 day |
| Academic calendar key dates | registration, add/drop, drop deadline, mid/end-sem, minor application window | calendar PDF | 2 h |
| NPTEL equivalence map for about 20 courses | nptel course id, weeks, institute credits, approval note | existing crawler output + MOOC policy | 0.5 day |
| Provenance + datasheet + QA report | section 5 | - | 1 day |
| Total | | | about 7-8 person-days, front-loaded in week 1 |

Collect in this order: rules and credit definition first (they define the schema), then the Chemical Engineering template, then
the CS-type courses, then slots/offerings.

## 8. Rule checklist for the KB (35 records to aim for)

credit_formula; workload_coefficients; grade_scale; gpa_formula; load_min; load_max_by_standing; overload_eligibility;
summer_load_max; degree_total_credits; category_credit_requirements (one per programme); open_elective_requirement;
dept_elective_requirement; hss_requirement; prerequisite_semantics (min grade, earned credits); prerequisite_waiver_authority;
precluded_courses; minor_requirement (per minor); minor_eligibility; minor_application_window; minor_maintenance; honours_requirement;
honours_eligibility; double_counting_limit; backlog_repeat_rule; backlog_priority_rule; first_year_clearance_gate;
attendance_minimum; drop_deadline; withdrawal_floor; probation_trigger; probation_load_cap; termination_trigger; branch_change_eligibility;
mooc_credit_cap; mooc_equivalence; slot_clash; max_programme_duration; dual_degree_conversion_eligibility; exit_award_thresholds.
