# Trade-offs and adaptive behaviour (team 0000)

This document describes how the Learning Buddy balances **learning effectiveness**, **time**, **academic load** and **content complexity**, and how its plan changes when the inputs change. It is based on the code at commit `293f8bd` and the seed in `data/seed`.

**How it was produced**
- The adaptation scenarios were **run** against the real roadmap engine on the real seed. The engine is pure: profile + events + date in, roadmap out, no database.
- Everything else was traced in the code.
- The scratch scripts are in `docs/personalisation/tradeoff-scripts/` (see Appendix A). No product code, seed or configuration was changed.

**Status tags**, one per behaviour:

| Tag | Meaning |
|---|---|
| `[VERIFIED]` | We ran it and saw the behaviour |
| `[TRACED]` | We followed the code but did not run it |
| `[CONFIG-ONLY]` | A value exists but nothing, or almost nothing, uses it |
| `[LLM-DEPENDENT]` | It relies on the model following a prompt |
| `[NOT IMPLEMENTED]` | Designed or mentioned, but missing in code |

**Path conventions**
- `api/…` means `apps/api/src/api/…`.
- `web/…` means `apps/web/src/…`.
- `seed/…` means `data/seed/…` and `knowledge_base/…` means `data/knowledge_base/…` (the knowledge base moved there after this was written). Both folders are gitignored; they ship with the submission.

---

## 0. Executive summary

**The four axes**

| Axis | How the system measures it |
|---|---|
| Learning effectiveness | A per-topic mastery estimate (Bayesian knowledge tracing) from counted answers, plus "produce" evidence: a written answer or a hands-on task |
| Time | The student's minutes for each weekday, the institute calendar, their exam pauses and breaks, and a hard target date |
| Academic load | Each term's registered courses and credits, the credit limit, CGPA, backlogs and minor rules |
| Content complexity | The module/topic prerequisite graph, module levels 1–3, and question difficulty bands |

**Core philosophy: the model proposes, deterministic code decides and checks.**
- Every plan is built by a pure function, `build_plan` (`api/roadmap/build.py:777`): no model call, no clock read, no database.
- It is re-checked by an independent verifier (`api/roadmap/verify.py:17`).
- It reaches the student only as a preview they accept or reject (`api/tools.py:1022 store_proposal`, `:1179 decide`).
- The LLM chooses which tool to call and writes the words. It never decides a plan, a grade or a mastery level.

**The five decisions that matter most**

1. **Time beats scope, never quality** `[VERIFIED]`
   - When the goal does not fit before the target date, the engine never silently shrinks the goal.
   - It returns `does_not_fit` with the exact shortfall and two computed ways out: the smallest extra minutes per day (in 15-minute steps up to 360) and the earliest later date (up to +365 days).
   - Example: S1003 with a 6-week target is short by 143.3 h, and the earliest date that fits is 2027-01-09.
2. **Evidence removes work, a grade or a claim never does on its own** `[VERIFIED]`
   - 3/3 on the skill check skips only a topic's *first* module.
   - Mastery needs an estimate of 0.95 (0.98 for gateway topics), the last three answers right, *and* a written answer at ≥50% or a hands-on task at ≥70%.
   - Example: S1003, 3/3 on 8 topics removes 14 modules (12.0 h) and brings the finish date in by 6 days.
3. **A weak result adds prerequisite work instead of pushing harder content** `[VERIFIED]`
   - An estimate under 0.40 after 3 answers puts a review of the prerequisite in front of the topic.
   - 10 answers without mastery marks the topic "stuck" until the student tries another method.
4. **Exams beat goal work** `[VERIFIED]`
   - Course study gets the whole day for the 5 days before an exam block and during it.
   - With exam pause on (the database default), roadmap tasks stop 7 days before, there are 2 rest days after, and the student ramps from 1/3 back to full time over 5 days.
   - Example: S1003's finish date moves from 2027-01-01 to 2027-01-10.
5. **Nothing is applied without consent; rejections of electives are remembered as hard locks** `[TRACED]`
   - A plan change is a preview card. On accept, it is re-verified against the version and hash it was built on.
   - A ruled-out elective becomes a `plan_locks` row. The verifier and `choose_elective` refuse it from then on.

**The most important honest finding (now fixed: B1).** When this was written, the cutting machinery (CP-SAT "compress" and "lighter day") never removed anything for the goals we ship. It worked, but only on the test catalogue. The fix is described under B1 in section 10.
- **Why:**
  - The shipped seed has only domain goals, and `build_variant` gives every skill necessity 100 (`api/roadmap/tracks.py:126`).
  - So all 1,570 modules across the 11 personas' roadmaps are MUST `[VERIFIED]`, and MUST modules are never cut (`api/roadmap/compress.py:15`).
- **What happens instead:** "keep the date, trim optional work" ends with `"MUST modules alone do not fit before the hard date"` and zero cuts.
- **The lever that works:** narrowing the goal, i.e. dropping a track or a topic.
- **Second finding (now fixed: B2):** the seed had no course→topic links (`course_topics.csv` was absent).
  - Course grades therefore did not affect the roadmap, and this term's courses did not "cover" goal topics.
  - Both mechanisms were built and tested, but only on the test catalogue. The seed now maps 44 courses to 95 topics (B2 in section 10).

See Section 10 for the fixes.

---

## 1. Trade-off map

A 4×4 matrix of the axes. Each cell names the mechanism that handles that pair.

|  | **Effectiveness** | **Time** | **Academic load** | **Complexity** |
|---|---|---|---|---|
| **Effectiveness** | Evidence model (counted answers only, per-item guess/slip, produce rule) | — | — | — |
| **Time** | Evidence skips modules; `pace` rescales module minutes; compress drops the least-weighted work (test catalogue only); buffer protects the date | Day minutes, calendar day kinds, breaks, exam pause, fit check plus `fit_options` | — | — |
| **Academic load** | Grade → starting estimate or "weak pass" flag *(inactive in shipped seed)*; elective fit score `A` | 50% semester share on teaching days; 100% in the 5 exam-prep days; exam pause; semester work placed first; workload ρ | Credit check, overload precheck, minors, CGPA what-if | — |
| **Complexity** | Weak estimate → prerequisite review; stuck → change method; question band capped by module position; target P(right) = 0.70 | Prerequisite closure pulls in work (adds hours); modules split into ≥30-minute parts; one-shot length = minutes × weight (test catalogue only) | **Not handled.** The planner never weighs a hard elective against a heavy semester. `fit.py` reports workload and goal fit for an elective, but not difficulty | Prerequisite DAG, topic levels, "level shown" 2/3 |

---

## 2. Master table

| Trade-off | Lever | Signals | Default policy | Hard/soft | Student override | Explanation shown | Code ref | Status |
|---|---|---|---|---|---|---|---|---|
| Effectiveness ↔ Time | Mastery skip | Counted answers, written/practical, skill check | Skip only what is shown; a pass skips the first module only | Hard (planner) | Claim → 3-question verification quiz | `state.why()` e.g. "Passed the skill check (3 of 3). The next module's check confirms it" | `roadmap/build.py:76-210`, `roadmap/evidence.py:246-277` | [VERIFIED] |
| Effectiveness ↔ Time | Compress (CP-SAT) | Module weight, class, minutes | Drop the least SHOULD, then COULD; shorten before dropping; MUST never cut | MUST hard, SHOULD/COULD soft | Pick shift or compress on the card | "SHOULD at weight 0.64: 240 to 155 min" | `roadmap/compress.py`, `roadmap/replan.py:32-81` | [VERIFIED] on test catalogue; no-op on shipped goals |
| Effectiveness ↔ Complexity | Weak → prerequisite review | Estimate < 0.40 after ≥3 answers | Review the last module of each prerequisite topic before continuing | Hard order | None | "…: its prerequisite is reviewed first"; change reason "weak estimate on X: review its prerequisite" | `roadmap/build.py:110-142` | [VERIFIED] |
| Effectiveness ↔ Complexity | Stuck → method change | 10 counted answers without mastery | Stop drilling; offer a worked example, then circle, then mentor | Soft | Opening a worked example resets it | "10 answers without reaching mastery … Time to try another way in" | `roadmap/evidence.py:27,225-230`, `api/stuck.py` | [VERIFIED] engine / [TRACED] escalation |
| Time ↔ Academic load | Semester share | Day kind from the calendar | 50% of a teaching or weekend day to courses; 100% in the 5 prep days and on exam days; 0% in recess and between terms | Hard placement | `include_semester:false` gives all time to the goal | Day header "semester 1h30, goal 1h30" | `roadmap/daycap.py:97-141` | [VERIFIED] |
| Time ↔ Academic load | Exam pause | Institute exams plus student exam breaks | On by default: 7 days before, 2 rest, 5-day ramp | Hard placement | Toggle and edit in Profile (preview + undo) | Home: "Exam time. Roadmap tasks are paused…" | `roadmap/daycap.py:48-94`, migration 0033 | [VERIFIED] |
| Time (fit) | Fit check + `fit_options` | Capacity, buffer, shortfall | Never place past the hard date; say what would fit | Hard | Accept +min/day, a later date, or narrow the goal | "With this change the goal no longer fits before {date}: short by {h} h." | `roadmap/build.py:564-640`, `roadmap/replan.py:113-139`, `api/tools.py:1044-1053` | [VERIFIED] |
| Academic load (rules) | Credit check | Enrolled credits per term | ≤ 75 credits a semester | Hard (verifier rejects) | — | "{term}: {n} credits registered, over the limit of {max}" | `roadmap/enrol.py:79-104`, `roadmap/verify.py:228-233` | [VERIFIED] (can't trigger on seed data) |
| Academic load ↔ Effectiveness | Elective fit | Goal skill gaps vs course skills; L-T-P hours | Rank electives by the share of the remaining goal they cover; flag workload | Soft (display) | Rule out → hard lock | "Covers {p}% of what's left for your goal, mostly through {a and b}." | `api/fit.py:80-168` | [TRACED] |
| Multi-goal time split | Shares + `allot` | Shares, hard dates, ranks | Primary keeps ≥ 20%; 60-minute blocks to the goal furthest behind its share | Hard limits | `set_goals` preview | "the other goals' shares add up to 0.9; at most 0.8, so the primary goal keeps 20%" | `roadmap/goals.py` | [VERIFIED] |
| Time ↔ Effectiveness (recovery) | Replan shift vs compress | Missed work | Offer both, each with a full change list and a disruption score | Student picks | Accept either | "Missed work: moved everything later" / "…kept the finish date, trimmed optional work" | `roadmap/replan.py:142-188`, `routes/plan.py:188` | [VERIFIED] |
| Time ↔ Effectiveness (mood) | Lighter day | Mood ≤ 1; feelings classifier | Move today's non-MUST work later, drop nothing | Soft | Accept the card | "A lighter day: "{title}" and N more move to {date} or later, {freed} min freed today" | `api/lighter.py` | [TRACED]; was a no-op on shipped goals until B1 was fixed |

---

## 3. Lever inventory

**Who can change it:** S = system, St = student, A = admin.
- "Admin" means editing seed files. The admin panel edits catalogue data and courses; the policy numbers are seed files.

### 3.1 Roadmap engine (`knowledge_base/policy.json`, defaults in `api/roadmap/policy.py:8-37`)

| Lever | Axes | Value | Defined | Used | Who | Status |
|---|---|---|---|---|---|---|
| `semester_share_teaching` | Time ↔ Load | 0.5 | policy.json, policy.py:10 | `daycap.py:132,134` | A | [VERIFIED] |
| `exam_prep_days` | Time ↔ Load | 5 | policy.json | `daycap.py:114-126` | A | [VERIFIED] |
| `semester_block_minutes` | Load | 60 | policy.json | `build.py _semester` (no-syllabus case: blocks shared by credits) | A | [TRACED] |
| `pace_min_modules` / `pace_window` / `pace_min` / `pace_max` | Time ↔ Effectiveness | 5 / 10 / 0.7 / 1.5 | policy.json | `state.py:250-254`; `build.py:206` | S (learned) | [TRACED]; tests `test_observed_time.py:98` |
| `idle_ratio` | Time | 3.0 | policy.json | `state.py:171` (ratios outside 1/3–3 are ignored) | A | [TRACED] |
| `buffer_z`, `buffer_min_share` | Time | 1.28, 0.10 | policy.json | `build.py:608,716` | A | [VERIFIED] |
| `default_spread`, `min_spread` | Time | 0.30, 0.05 | policy.json | `state.py` (spread) | S | [TRACED] |
| `one_shot_floor` | Time ↔ Effectiveness | 0.40 | policy.json | `build.py:39-46` | A | [VERIFIED] on test catalogue |
| `must_cut`, `should_cut` | Effectiveness ↔ Time | 75, 50 | policy.json, `policy.py:51-56` | class of a module | A | [VERIFIED]; every domain-goal module is ≥75 |
| `grade_levels` | Load ↔ Effectiveness | A*–B = 2; B-–D = 1; F = 0 | policy.json | `state.py` (`apply_grade`, `grade_level`) | A | The level a passed course vouches for, capped by the course's own level: tested out where the bank can check the topic, trusted where it can't (docs/roadmap/semester-and-roadmap.md 7) |
| `strong_score`, `weak_score` | — | 0.8, 0.5 | policy.json only | nowhere | — | [CONFIG-ONLY], dead |
| `min_part_minutes` | Time ↔ Complexity | 30 | policy.json | `build.py:455 _take`; `goals.py:111` | A | [VERIFIED] |
| `max_extra_minutes_per_day`, `max_extra_days` | Time | 360, 365 | policy.json | `replan.py:113-139` | A | [VERIFIED] |
| Target importance (domain goals) | Effectiveness ↔ Time | MUST 100 / SHOULD 64 / COULD 36 per track target; prerequisites take the highest of what needs them | `tracks.json` `importance`; `tracks.NECESSITY` | class/weight | — | [VERIFIED] |
| Exam pause `before/rest/ramp` | Time ↔ Load | on, 7 / 2 / 5 | migration `0033_exam_pause.py` | `daycap.py:48-94` | St | [VERIFIED] |
| `RAMP_AFTER_BREAK_DAYS` | Time | 3 | `daycap.py:36` | `daycap.py:71` | — | [TRACED] |
| Weekday minutes | Time | DB default 180×5 + 300×2 (25 h/week); onboarding presets 5/7/10 h | migration 0007:32; `web/pages/onboarding/week.tsx:7-8` | `daycap.py:103-108` | St | [VERIFIED] |
| `MAX_OTHER_GOALS`, `MAX_OTHER_SHARE`, `MIN_SHARE`, `DEFAULT_SHARES`, `BLOCK_MINUTES` | Time (multi-goal) | 3, 0.8, 0.05, (0.3, 0.2, 0.1), 60 | `goals.py:20-24` | `goals.py:45-120` | St (shares) | [VERIFIED] |
| Disruption horizon and bands | Time ↔ stability | 14 days; minor ≤ 2, moderate ≤ 5 | `replan.py:84-110` | replan cards | — | [VERIFIED] |
| Credit limit | Load | max 75, no min (`btech_chemical`) | `knowledge_base/rules.json` | `enrol.py:79-104`, `verify.py:228-233` | A | [VERIFIED]; value marked "clause not recorded yet" |

### 3.2 Evidence model (`api/roadmap/evidence.py`)

| Lever | Axes | Value | Line | Status |
|---|---|---|---|---|
| Prior P0 / after a strong grade | Effectiveness | 0.20 / 0.45 | :18 | [VERIFIED]; grade path active since B2 |
| SLIP, LEARN | Effectiveness | 0.10, 0.10 | :19 | [VERIFIED] |
| Guess per item kind | Effectiveness ↔ Complexity | practical 0.03; written 0.05; "why" 0.08; level-3 MCQ 0.20 (slip 0.12); level-1 MCQ 0.30 (slip 0.08); other MCQ 0.25 | `guess_slip` :46-59 | [TRACED]. `GUESS["practical"]` = 0.05 at :21 **disagrees** with 0.03 |
| MASTERY / GATEWAY_MASTERY / gateway dependents | Effectiveness | 0.95 / 0.98 / 3 | :22-24 | [VERIFIED] |
| LOW, MIN_ANSWERS | Effectiveness ↔ Complexity | 0.40, 3 | :25-26 | [VERIFIED] |
| STUCK_AFTER | Effectiveness ↔ Complexity | 10 | :27 | [VERIFIED] |
| RECHECK_DAYS | Effectiveness ↔ Time | 7, 14, 28 (a missed re-check halves the interval, never below 7) | :28, :191 | [TRACED]; `test_evidence.py:125,143` |
| GUESS_UNSURE | Effectiveness | 0.5 | :33 | [TRACED] |
| Produce rule | Effectiveness ↔ Complexity | written ≥ 0.5 or practical ≥ 0.7 | `answers.py:46-47` | [VERIFIED] (4 right MCQs did not master sorting) |

### 3.3 Around the planner

| Lever | Axes | Value | Where | Status |
|---|---|---|---|---|
| Rushed-answer cut-off | Effectiveness | max(2,000 ms, 0.2 × item median) once 30 timings exist | `answers.py:36-40,138-142` | [TRACED] |
| Pasted written answer | Effectiveness | paste share > 0.8 or > 15 chars/s | `answers.py:60-61` | [TRACED] |
| Check target / stop / climb | Effectiveness ↔ Complexity | P(right) 0.70 / p < 0.40 / p ≥ 0.60 after 2 right | `checks.py` | [TRACED] |
| Question band | Complexity | from module position: lo = ⌊3·pos/n⌋+1, hi = ⌈3·(pos+1)/n⌉; never above the band | `question_levels.py:30-110` | [TRACED] |
| Elo item difficulty | Complexity | K 0.10; replaces the starting b after 30 first answers | `difficulty.py:38,95-110` | [TRACED] |
| Diagnostic size | Time ↔ Effectiveness | ≤ 24 questions; 3/2/1 topics per MUST/SHOULD/COULD skill; 3 per topic | `diagnostic.py:33` | [TRACED] |
| Next-action utility | Time ↔ Effectiveness | U = 0.475m + 0.275g + 0.25d − 0.125c; exam window 14 days | `next_action.py:26-46` | [TRACED] |
| Stuck escalation | Effectiveness ↔ Complexity | Δ ≥ 0.15 improved, \|Δ\| < 0.10 no gain; 2 failed → escalate | `stuck.py:29-35` | [TRACED] |
| Elective fit / workload | Load ↔ Effectiveness | HIGH ≥ 0.75, MEDIUM ≥ 0.45; ρ = 1.2·Σ(2L+T)/C; LOW LOAD ≤ 0.8, WATCH ≤ 1 | `fit.py:39-42,110` | [TRACED] |
| Opportunity readiness | Effectiveness ↔ Time | act at 0.70, window 56 days, no active backlog | `opportunity_fit.py:32-33` | [TRACED] |
| Acceptance band | Override memory | μ = (1+Σwa)/(2+Σw), w = exp(−age/30); PREFERRED ≥ 0.70, AVOID < 0.40, n_eff ≥ 5 | `tools.py:1142-1166` | [TRACED] |
| Comeback | Time | absence ≥ 4 days; first task 3/5/10/20 min | `comeback.py:41-55` | [TRACED] |
| Proactive limits | Time | daily cap 1/3/5; ≥ 2 h apart; sleep 23:00–07:00; dismissed family rests 3 days | `proactive.py:35-46` | [TRACED] |
| Observed capacity | Time | EWMA α 0.5; R < 0.60 under capacity, < 0.85 at risk | `capacity.py` | [TRACED]; **no UI uses it** |
| Minors | Load | CGPA 8.0 or higher, the only rule, for every programme (5 Dec 2026; the file's own floors, backlog limits and prerequisites are no longer read). The tab shows only between semester 4 and 5. Goal fit as a percentage, F-041 over the programme's courses (listed per programme in minors.json, 40 or 80 credits; courses taught only for minors are defined there and kept out of the catalogue) | `pathways.py`; programmes from `knowledge_base/minors.json` (PLACEHOLDER) | [TRACED] |

---

## 4. Trade-off sections

### 4.1 Effectiveness ↔ Time

1. **Tension.** The student S1003 (`sde:foundations+dsa`, 15 h a week) wants depth in DSA but has 274 goal hours before 3 April 2027. Every module they re-study is time they could spend on new material.
2. **Signals.** Ranked by reliability:
   - counted answers, with per-item guess/slip (`evidence.py:46-59`);
   - a written answer (guess 0.05) or a hands-on task (guess 0.03): the strongest evidence;
   - the skill check (counted like any answer; 3/3 gives *provisional*);
   - course grades (prior 0.45 or a flag; active since B2).

   A claim is never evidence on its own. `claim_known` books a 3-question verification quiz (`tools.py:897-926`). Time spent feeds `pace` once 5 modules are timed (`state.py:250-254`).
3. **Decision logic (deterministic).** A module is *needed* when its topic is in the goal, its level is at or below the goal's level, and it is not satisfied. Satisfied means finished, the topic shown at that level, or this term's courses cover it (`build.py:87-99`). A provisional or mastered topic loses only its first module, and only while a later module stays to confirm it (`build.py:102-110`). Module time is `max(5, r5(minutes × pace_for(level)))` (`build.py:206`). The LLM is not involved.
4. **Default policy.** Effectiveness wins: never skip a whole topic on one pass. Recognition is not mastery: four right MCQs on a topic with written or hands-on items in the bank do not master it (`test_evidence.py:372`). *Survey link:* 36.7% find it hard to judge their own level, so the system measures it rather than trusting self-rating. Self-rating only sets where the skill check starts (`diagnostic.py:53-61`).
5. **Hard vs soft.** Hard: prerequisites before dependents, no work past the hard date, MUST never cut. Soft: how many modules a pass removes (always one per topic).
6. **Before → after** `[VERIFIED]`:

   | Input | Goal hours | Modules | Finish |
   |---|---|---|---|
   | No evidence | 155.5 | 130 | 2027-01-01 |
   | Skill check 3/3 on 8 topics | 143.5 | 116 | 2026-12-26 |
   | Sorting mastered (4 MCQs + written) | 153.2 | 124 | 2026-12-31 |
7. **Student control.** Claim a topic, which books a check; retake checks; change hours. Nothing is skipped on the student's word alone.
8. **Explanation.** Each skipped module carries `state.why()`, e.g. *"Passed the skill check (3 of 3). The next module's check confirms it"* and *"Mastered on 4 Aug: the last three answers were correct, estimate 0.99"* (`evidence.py:246-277`). Shown in the change list on preview cards and on Mastery.
9. **Edge cases.**
   - Three correct answers from the 0.20 prior reach only ≈ 0.948, so a skill check alone never masters a topic.
   - One wrong answer ends a provisional state.
   - With the LLM off, written answers cannot be marked (`checks.py SKIP_WHY`: "the proof has to come from a hands-on task").
10. **Refs.** `build.py:76-210`, `state.py`, `evidence.py`, `answers.py`. Tests: `test_evidence.py:60-212`. **[VERIFIED]**

**The compress half of this trade-off.**
- When time runs out, `build_plan(mode="compress")` uses CP-SAT and solves lexicographically (`compress.py:78-97`):
  1. drop as little SHOULD as possible;
  2. keep the most weighted SHOULD minutes;
  3. the same two steps for COULD;
  4. keep the forms from the previous plan;
  5. cut the latest modules.
- One-shot length = max(minutes × weight, 40% of the minutes), rounded to 5.
- Test catalogue, `sde_entry_level`, target moved to 1 Nov 2025 `[VERIFIED]`: full is short by 83.7 h. Compress fits with 127.8 h: 54 MUST kept, 24 dropped, 7 shortened, verifier clean.
- **On shipped domain goals, before the B1 fix:** every module was MUST, so compress returned the same plan with `note: "MUST modules alone do not fit before the hard date"` `[VERIFIED]`.
- **After the B1 fix:** `sde:foundations+dsa` (156 h, of which competitive programming is 75.6 h and COULD) with the target 45 days before its full finish: full does not fit; compress fits with 87 modules in full and 32 one-shots, MUST untouched, verifier clean `[VERIFIED]` (`test_compress_fits_a_domain_goal_by_trimming_optional_work_only`).

### 4.2 Effectiveness ↔ Academic load

1. **Tension.** Taking a skill-building elective helps the goal but may add load. Equally, a strong course grade could save goal time.
2. **Signals.**
   - Grades: `grade_levels`. A*–B vouch for level 2, B-–D for level 1, capped by the course's level; F for nothing. A topic the bank can check is tested out at that level, any other is trusted at it. A*–B also make the topic provisional (prior 0.45).
   - The elective's mapped skills against the goal's remaining gap.
   - The elective's L-T-P hours against the student's weekly hours.
3. **Decision logic.**
   - `fit.py`: A = Σw·s·g / Σw·g. Workload ρ = 1.2·Σ(2L+T)/C.
   - Bands: HIGH ≥ 0.75, MEDIUM ≥ 0.45. If more than 20% of the weight is unmapped → INSUFFICIENT_DATA.
   - Deterministic; the LLM only relays `why`.
4. **Default policy.** Show both numbers side by side; do not choose for the student. *Survey link:* 40.5% pick electives mainly for CGPA, against 15.7% for career relevance. The fit score puts the career side on the table next to the student's own CGPA reasoning.
5. **Hard vs soft.**
   - Hard: the student's own rule-outs (`plan_locks`).
   - Soft: fit and workload are advisory.
   - CGPA risk is **not** scored for electives.
6. **Before → after.** The grade path is `[VERIFIED]` inactive on the shipped seed: 0 course→topic links, and no grade-driven topic evidence for S1005, whose record has 13 grades of D/C-/F. On the test catalogue a B in Computer Programming makes four topics provisional and skips their first modules (`roadmap/README.md` step 2; `test_evidence.py:260`).
7. **Student control.** Choose an elective (`choose_elective`, preview card); rule it out ("Don't suggest this course again"), which is a hard lock (`tools.py:1112-1125`, `:946-949`).
8. **Explanation.**
   - *"Covers {p}% of what's left for your goal, mostly through {a and b}."*
   - *"It doesn't teach the skills your goal still needs."*
   - *"No syllabus is on file for this course yet…"* (`fit.py:110` and around)
   - Workload band: LOW LOAD / WATCH / OVER CAPACITY.
9. **Edge cases.** With no syllabus on file, the fit is not scored. Semester Planning lists ruled-out courses without marking them (`routes/acads.py` never reads locks), although `choose_elective` refuses them.
10. **Status.** Elective fit [TRACED]; grade link [CONFIG-ONLY] in the shipped seed.

### 4.3 Effectiveness ↔ Complexity

1. **Tension.** A student who keeps failing graphs could be pushed through more graph questions (harder, more time) or sent back to the prerequisite (slower, more effective).
2. **Signals.** Counted answers on the topic; the estimate; the run length without mastery; a "certain" wrong answer (misconception); method events (worked examples opened).
3. **Decision logic (deterministic).**
   - Estimate < 0.40 after ≥ 3 answers → weak. For each prerequisite edge into the topic, the last module of the prerequisite up to the edge's level is placed in front of the weak topic, with weight raised to the topic's necessity (`build.py:110-142`).
   - With no prerequisite, the topic's own finished module is repeated.
   - A missed re-check adds one review of the topic's last finished module.
   - 10 counted answers without mastery → stuck (`evidence.py:27`), until a `method` event.
   - Within a check: pick the in-band MCQ whose P(right) is closest to 0.70; stop at p < 0.40 after 2; climb to written after 2 right and p ≥ 0.60 (`checks.py`).
   - Questions are never asked above the module's band (`question_levels.py:65-110`).
4. **Default policy.** Back-fill before stretch. *Survey link:* 80.2% don't fully resolve a difficulty when they hit one, so the system makes the unresolved difficulty visible and schedules the fix.
5. **Hard vs soft.** Hard: prerequisite order and band cap. Soft: escalation steps (resource → circle → mentor).
6. **Before → after** `[VERIFIED]`, S1003:
   - After finishing `stacks_queues_lists` (2 modules), three wrong answers on `graph_traversal` give status learning, estimate 0.12.
   - The plan gains one entry: `added stacks_queues_lists.queues_and_linked_lists | weak estimate on …graph_traversal: review its prerequisite`.
   - 10 alternating answers → `stuck`, *"10 answers without reaching mastery (5 of 10 counted answers correct). Time to try another way in"*.
   - Adding a worked-example `method` event returns it to learning (estimate 0.24, prerequisite review first).
7. **Student control.** Open a worked example (resets stuck); ask for a practice set; the bell offers a 3-question warm-up (`proactive.py:205-220`).
8. **Explanation.**
   - *"0 of 3 counted answers correct, estimate 0.12: its prerequisite is reviewed first"*.
   - Escalation text from `stuck.py:125-144`, e.g. *"Two approaches on {name} haven't moved your answers yet, so {where} instead of another worked example."*
9. **Edge cases.**
   - If the prerequisite is still unfinished and already ahead in the plan, a weak result changes **nothing** and says nothing on the plan; the topic's reason still says it. Seen for weak answers on sorting.
   - `stuck._resource` returns the next module, not a different resource (bug).
   - "rethink" needs ≥ 2 methods, so in practice ≥ 20 answers.
10. **Status.** Engine [VERIFIED]; escalation [TRACED]; `test_evidence.py:293,311`, `test_stuck.py`.

### 4.4 Time ↔ Academic load

1. **Tension.** Career-prep hours against coursework, especially around exams. *Survey link:* 42.5% name insufficient time alongside academics as a roadblock.
2. **Signals.** The institute calendar (`knowledge_base/calendar.json`: teaching, mid-sem, end-sem, recess, holidays); the student's own exam breaks; enrolled courses (derived from programme, semester and electives).
3. **Decision logic (deterministic, `daycap.py:97-141`).**

   | Day kind | Semester share |
   |---|---|
   | teaching, weekend or holiday in term | 0.5 |
   | 5 days before an exam block, and exam days | 1.0 |
   | recess, between terms | 0 |

   - Semester work is placed first. Units that cannot fit spill into goal minutes. A term with no courses takes no share.
   - The exam pause (`daycap.py:48-94`): no roadmap tasks for 7 days before an exam span and during it, 0 minutes for 2 rest days, then a ramp of 1/3 + (2/3)(k−1)/5 of the day. The strongest rule wins when spans overlap.
4. **Default policy.** Exams win completely. The pause is on by default in the database (`0033_exam_pause.py`). *Survey link:* 41.7% struggle to follow schedules, so a plan that pretends you study for your goal in exam week is a plan you break.
5. **Hard vs soft.** Hard placement. The cost is a later finish date, which the fit check then judges.
6. **Before → after** `[VERIFIED]`, S1003 around mid-sem 2026-09-02..08 (minutes semester/goal):

   | Date | Pause off | Pause on |
   |---|---|---|
   | 25 Aug (teaching) | 60/60 | 60/60 |
   | 26–27 Aug | 60/60 | exam_prep 60/0 |
   | 28 Aug–1 Sep | exam_prep 120–180/0 | same |
   | 2–8 Sep | exam 120–180/0 | same |
   | 9–10 Sep | teaching 60/60 | exam_rest 0/0 |
   | 11–15 Sep | teaching/weekend | ramp 20/20 → 50/55 |

   Whole plan: capacity 274.0 h → 250.8 h; finish 2027-01-01 → 2027-01-10; still fits.
7. **Student control.** Profile: pause on or off and the three numbers (preview + undo, `routes/profile.py:107-137`); `add_break` with `kind: exam`; `include_semester: false`.
8. **Explanation.** Home: *"Exam time. Roadmap tasks are paused so you can focus on your exams, until {until}. Good luck!"*, *"Rest after your exams. No study today…"*, *"Easing back after exams: a lighter day, about {n}% of your usual time…"* (`web/pages/home/index.tsx:517-519`). Next action: *"Timing: your exams start in N days"*.
9. **Edge cases.**
   - Three different exam lead windows coexist: 5 (course prep), 7 (pause) and 14 (next-action urgency).
   - The 50% share is flat, whatever the credits: a 67-credit and a 47-credit semester get the same split.
   - Calendar items and classes do not reduce capacity (`routes/calendar.py:9`).
10. **Refs.** `daycap.py`, `test_exam_pause.py` (6 tests). **[VERIFIED]**

### 4.5 Time ↔ Complexity

1. **Tension.** Harder content costs more hours and comes with prerequisite chains; a short week can't hold long modules.
2. **Signals.** Module minutes and levels; the prerequisite closure; observed pace per level; the day's free minutes.
3. **Decision logic.**
   - Prerequisites not yet satisfied are pulled in, even from outside the goal (`build.py:144-156`). That adds hours.
   - A module that doesn't fit the rest of a day is split into parts of at least 30 minutes (`_take`, `build.py:455-464`).
   - Pace per level, shrunk toward the prior (κ 4, half-life 30 days, n_eff ≥ 3; `state.py:84-104`), rescales module time.
   - Buffer = max(1.28·√Σ(0.3·m)², 0.10·needed) (`build.py:608`).
4. **Default policy.** Keep the full module and split it across days rather than simplify it. Simplification ("one-shot") exists only through compress, which needs non-MUST modules.
5. **Hard vs soft.** The minimum part of 30 minutes is hard.
6. **Before → after** `[VERIFIED]`, S1003 cut to 3 h a week:
   - A teaching day has 20 minutes, split 10 semester / 10 goal (`day_info`).
   - Goal capacity drops to 54.5 h for 155.5 h of work: short by 151.8 h.
   - `fit_options`: +90 min a day; no later date within 365 days fits.
7. **Student control.** More hours, a later date, fewer tracks or topics.
8. **Explanation.** Shortfall note, the fit-option choices (Section 4.7), "pace is now {p}" on retimed modules.
9. **Edge cases.** Below about 30 free goal minutes a day, modules longer than the free time never get placed. Low-hour students (survey: 11.8% have under 2 h a week) mostly see "does not fit".
10. **Status.** [VERIFIED]

### 4.6 Academic load ↔ Complexity

**Not handled by the planner.**
- Nothing weighs a hard elective against a heavy semester.
- What exists:
  - the credit check (hard);
  - the overload precheck for backlog retakes (`eligibility.py:146-224`), never PASS because `rules.json` has no overload rule;
  - the workload ratio ρ for a draft term (`fit.py`). It is computed by `/planning/check` but the semester page never renders it.
- Course difficulty is not modelled at all. **[NOT IMPLEMENTED]**

### 4.7 Multi-way: the fit decision (all four axes)

When a request touches time, scope and load at once (new hours, a new date, a new track, an elective), one deterministic pipeline decides:

```
overrides → build_plan(full) → verify + student locks → status
  fits                 → preview card, "pending"
  does_not_fit         → "impossible" + fit_options (minutes/day, later date) + compress summary
  verifier problems    → "impossible", "The engine's checker rejected the result: …"
```

(`tools.py:1022-1108`, `engine.py:216-233`)

The model receives `instruction`:
- **Pending:** *"Tell them briefly what would change and ask them to accept or reject it on the card. Do not say it is done."*
- **Impossible:** *"Not possible as asked. Explain why in one or two sentences and offer the alternatives. No card can be accepted."*

The system prompt adds: *"If a tool says a change is impossible, say so plainly, give the reason, and offer the alternatives it returns… call change_several with BOTH the original change and the alternative"* (`chat.py:92-94`).

**Who decides what**
- **Deterministic:** feasibility, alternatives, the change list.
- **LLM:** the wording only. `[LLM-DEPENDENT]` for whether the alternatives are actually voiced in chat, because the chat card renders only `note`, not `alternatives` (`web/components/buddy/chat.tsx:94-170`).
- The track page and onboarding render the alternatives as buttons (`web/pages/journey/tracks.tsx:145-165`, `onboarding/week.tsx:223-232`).

---

## 5. Adaptation scenarios

**Setup**
- **Run:** pure engine on the real seed, today = **2026-08-03** (week 3 of the 2026-odd term; mid-sem 2–8 Sep 2026). Persona hours, goals and horizons come from `apps/api/scripts/seed_journeys.py`.
- **Not run:** the chat and API layers, which need Postgres, an LLM and a session. Those are traced.

**Baseline with no evidence** (`docs/personalisation/tradeoff-scripts/output.txt`)
- Only 2 of 11 personas fit (S1001, S1003). The app's real personas start with skill-check evidence that removes work.

### S1: strong vs weak mid-semester quiz (S1003, topic `sorting_and_searching`): [VERIFIED]

| Item | Before | After (strong: 4 MCQs right + written ≥ 50%) | After (weak: 3 MCQs wrong) | Rule fired |
|---|---|---|---|---|
| Topic status | no evidence | **mastered**, estimate 0.99 | learning, estimate 0.12, weak | `evidence.add_answer` |
| Sorting modules | 6 (selection, insertion, merge…) | **0**, all 6 "skipped" | 6 (unchanged) | `goal_items.satisfied` |
| Goal hours | 155.5 | 153.2 | 155.5 | — |
| Finish | 2027-01-01 | 2026-12-31 | 2027-01-01 | — |

**What the weak case shows.** The prerequisite `algorithm_efficiency` is still unfinished and already ahead in the plan, so nothing is added, and no plan change is shown. Only the topic reason changes.

**Four right MCQs alone** leave the topic at *learning*: *"Mastery needs a written answer at half its marks or a hands-on task at 70%: recognising it is not yet explaining it"*. This is complexity guarding effectiveness.

### S2: hours cut 10 h → 3 h a week (S1003): [VERIFIED] engine, [TRACED] app paths

| Item | 10 h/week | 3 h/week | Reason |
|---|---|---|---|
| Teaching day | 80 min: 40 semester / 40 goal | 20 min: 10 / 10 | `daycap` 50% share |
| Goal capacity to 3 Apr 2027 | 182.5 h | 54.5 h | — |
| Status | does_not_fit, short 47.2 h | does_not_fit, short 151.8 h | fit check |
| Compress | — | no cuts, "MUST modules alone do not fit before the hard date" | all MUST (measured before the B1 fix) |
| Fit options | — | +90 min a day; no date within 365 days | `fit_options` |
| Narrow to `sde:foundations` | — | 47.8 h of work, still short 44.2 h | goal scope |
| Replan two weeks later | — | 12 items missed; shift and compress **not offered**: "it would need 9110 more minutes before 2027-04-03" | `replan.py:142-188` |

**What gets dropped first:** nothing, on a domain goal. The engine refuses to pretend and asks for time or scope. On the test catalogue, compress drops COULD before SHOULD and shortens before dropping (Section 4.1).

**App paths**
- Chat `set_hours` stores an `impossible` proposal with alternatives (`tools.py:866-878`, `1044-1053`).
- The Profile week editor uses replan *shift* from tomorrow and says *"…your goal no longer fits before {date}: it needs {h} more hours. Add some time, or ask My Buddy about moving the target date."* (`routes/profile.py:95`).

### S3: exam weeks (S1003): [VERIFIED]

See the table in Section 4.4. With pause off, goal minutes go to zero on 28 Aug (5 prep days) through 8 Sep. With pause on: from 26 Aug, then 2 rest days, then the ramp.

| Item | Pause off | Pause on |
|---|---|---|
| Goal capacity | 274.0 h | 250.8 h |
| Finish | 2027-01-01 | 2027-01-10 |
| Status | fits | fits |

### S4: extra elective near the credit cap or with CGPA risk (S1002, honours): [VERIFIED] check, [TRACED] the rest

| Item | Before | After (limit lowered to 60 *in memory*) | Rule |
|---|---|---|---|
| 2026-odd credits | 67 / 75, ok | 67 / 60, **over** | `enrol.credit_checks` |
| Verifier | [] | "2026-odd: 67 credits registered, over the limit of 60" | `verify.py:231` |
| A proposal with this plan | pending | **impossible**: "The engine's checker rejected the result: …" | `tools.py:1051-1053` |

- **"An extra elective" cannot be expressed.** Electives are one per catalogue slot and count the slot's credits. A second pick for the same slot silently replaces the first (`tools.py:950`).
- **No seed student can exceed 75.** The highest term is 57 + 10 honours = 67.
- **CGPA risk is not modelled** for electives. `cgpa_what_if` exists separately (`tools.py:724-756`).
- **Closest behaviour:** the fit score plus workload band on Semester Planning, and the overload precheck. *"Would take you to {after} credits, over the {max}-credit limit"* disables the button (`web/pages/semester/tabs.tsx:226-233`).

### S5: interest–evidence mismatch (AI-ML goal with a weak maths grade): partly [NOT IMPLEMENTED]

- **The specific case can't happen in the shipped seed.** There are no course→topic links, so a weak linear-algebra grade has no effect on an AI-ML roadmap `[VERIFIED]`.
- **Closest behaviours** `[TRACED]`:
  - `learner_model._conflict` compares self-rating with evidence: *"You rated yourself "…", but your answers so far say you are still learning parts of it."*
  - Weak answers on a maths topic trigger the prerequisite review (S7).
  - `mastery.goals_view` shows the goal gap next to the interest band.
  - Bell "reassess", 21 days after a weak MUST topic: *"It's been three weeks since {t} got extra support. A short check shows how far it has come."*
  - "rethink", when the gap is LARGE and a topic needed ≥ 2 methods: *"…Want to look at your options together? Your goal stays yours."* (`proactive.py:259-323`).
  - `compare_goals` (deterministic) shows the gaps side by side. The prompt forbids switching for the student (`chat.py:105-108`).
- **Who decides what:** the gap and trigger are deterministic; the bell text is written by the LLM with a fixed fallback.

### S6: fast learner (S1003): [VERIFIED]

| Item | Before | After 3/3 skill check on 8 topics | After 4/4 MCQs per topic | Rule |
|---|---|---|---|---|
| Modules | 130 | 116 (14 skipped, one per topic and inferred prerequisite) | 122 | `skip_first`, mastery |
| Goal hours | 155.5 | 143.5 (−12.0) | 152.6 | — |
| Finish | 2027-01-01 | 2026-12-26 | — | — |
| Statuses | — | provisional | 2 mastered, 6 learning (need a written or hands-on answer) | produce rule |

Each skip says: *"Passed the skill check (3 of 3). The next module's check confirms it."* No redundant content: the first module is not re-taught, but the rest stay as the confirming check.

### S7: struggling learner (S1003, `graph_traversal`): [VERIFIED]

| Item | Before | After | Rule |
|---|---|---|---|
| 3 wrong after the prerequisite was finished | — | +1 module: `queues_and_linked_lists` "weak estimate on graph_traversal: review its prerequisite" | `build.py:110-142` |
| 10 alternating answers | learning | **stuck**: "Time to try another way in" | `evidence.py:27` |
| + worked example (`method`) | stuck | learning, estimate 0.24 | `evidence.new_method` |

**After that** `[TRACED]`:
- The bell offers a 3-question warm-up.
- After 2 failed approaches, `stuck.py` escalates: resource → study circle → mentor (*"Ask a mentor or your course instructor about {name}, and take this evidence with you: {evidence}."*).
- Resources come only from the catalogue (`resources.py`).

### S8: student rejects a recommendation (S1003): [VERIFIED] engine, [TRACED] locks

| Item | Before | After | Reason shown |
|---|---|---|---|
| Drop topic `competitive_programming_practice` | 155.5 h | **62.6 h**, 44 modules gone | "No evidence yet" (**misleading**, bug B4, now fixed: "the student took this topic out of the goal") |
| Drop `algorithm_efficiency` | — | refused | "{name} can't be taken out: {names} needs it first. Remove that too, or keep it." (`domain_goal.py:111`; needed by `competitive_programming_practice`, `sorting_and_searching`) |
| Claim `hashing_dictionaries.dictionaries` (engine event) | in plan | skipped | "the student says they already know it" (no API writes this event; the live path books a verification quiz) |
| Reject an elective + "Don't suggest this course again" | suggested | `plan_locks(elective_out)`; `choose_elective` refuses | "the student ruled out {name} on {date} ({reason}). Don't suggest it…" (`tools.py:946-949`) |
| Reject any other card | — | `proposals.status = rejected`, `reject_reason` stored | Only the acceptance band uses it; the reason is never read |

### S9: goal change mid-way, `sde:foundations+dsa` → `aiml:foundations+data_science` (S1003): [VERIFIED]

| Item | New goal, no evidence | New goal, evidence carried | Rule |
|---|---|---|---|
| Goal hours | 134.0 | **125.1** | evidence is per topic |
| Modules | 109 | **89** | — |
| `core_programming.python_basics` (shared) | 20 modules | 0, mastered | `satisfied` |
| Related topic `chemical_computing.python_programming` | — | provisional ("A closely related topic is mastered…") | `state.py:212` |
| Finish | 2026-12-21 | 2026-12-16 | — |

- **Change list old → new:** 89 added ("now needed for the goal"), 102 skipped. The skipped reasons were misleading (`state.why`), bug B4, now fixed: they say "not part of the new goal".
- `change_goal` keeps the hard date, hours and mode (`tools.py:836-849`).
- Switching back to a domain's bare goal restores the tracks last used there (`tools.py:792-814`).
- **Multi-semester:** one build covers today → target, across term boundaries (Section 7).

### S10: impossible requests: [VERIFIED]

| Request | Result | Best valid option offered |
|---|---|---|
| Finish `sde:foundations+dsa` in 6 weeks (S1003) | does_not_fit, short 143.3 h (capacity 33.0 h) | later date **2027-01-09**; no extra minutes within +360/day fits; compress: "MUST modules alone do not fit" |
| Second goal at share 0.9 | `BAD_SHARE`: "the other goals' shares add up to 0.9; at most 0.8, so the primary goal keeps 20%" | shares ≤ 0.8 |
| Four other goals | `BAD_GOALS`: "at most 3 other goals besides the primary one" | — |
| Credits over the limit (S4) | verifier rejects → impossible card | none academic (only time options) |
| Minor without eligibility | Minors tab (between semester 4 and 5 only): "Not eligible yet", "CGPA 8.0 or higher — yours is 7.81". The programmes are ordered by goal fit, so the next best is beside it | the buddy can't see minors `[TRACED]` |
| Hours 0 / date in the past via chat | `ToolError`: "hours must be between 0 and 16", "the date must be after today" | — |

**Multi-goal that is valid** (S1005, SDE primary at 0.7 + AI-ML at 0.3):
- Each goal gets ≈ 140.5 / 140.8 h and is judged on its own date. Both are short.
- 24 modules (15.9 h) are needed by both goals and planned once (`build.py:213-252`).

### S11: backlog student, or just below a cut-off: [TRACED]; planner part [VERIFIED]

| Persona | Case | What the system does |
|---|---|---|
| S1005: CGPA 5.15, CH4-05 failed twice (11 cr) | backlog | Record shows active and cleared backlogs. Overload precheck sem 6: 61 + 11 = 72/75 → "Precheck: unknown" (no overload rule). Opportunity fit: *"You have an active backlog. Clear it before taking on extra work."* **Roadmap ignores it:** the retake is never enrolled, gets no study time and does not count in credits; F gives no evidence `[VERIFIED]` |
| S1008: CGPA 6.81 | 0.19 below minor-cse (7.0) | Strict `cgpa >= floor`: "Not eligible yet". No "near" band, no link to `cgpa_what_if`. Passes minor-data (6.5) |
| S1003: CGPA 6.22, 1 active backlog | minor-env passes (≥ 6.0, ≤ 1 backlog); minor-data fails | as above |

### S12: NPTEL/SWAYAM to ease load: [NOT IMPLEMENTED]

NPTEL appears only as a resource format ("Structured courses such as NPTEL", `web/lib/calm-catalog.ts:9`) and as a resource source. No credit-transfer rule, no online course in enrolment, and no rule in `rules.json`. The closest behaviour is recommending an NPTEL-sourced *resource* for a module (`resources.py`), which carries no credit.

---

## 6. Decision hierarchy (as it exists in code)

Precedence when everything conflicts, from `build_plan` (`build.py:777-941`), `schedule` (`:564-640`) and `tools.propose/decide`:

1. **Input validity.** `check_profile` / `check_goals`: named errors (`BAD_HOURS`, `BAD_SHARE`, `BAD_GOALS`…). Nothing is built from a bad request.
2. **Calendar and personal hard limits.**
   - Breaks have 0 minutes.
   - Exam pause.
   - Each day's minutes split semester/goal by day kind.
   - **Semester work is placed before goal work.**
3. **Goal scope.** Tracks, plus added topics, minus dropped topics, plus the prerequisite closure (`tracks.py`).
4. **Evidence.** Remove what is finished, mastered to the module's level or covered by this term's courses; skip the first module of provisional topics; add reviews for weak topics and missed re-checks; pull in unmet prerequisites.
5. **Order.** In progress → stage (domain track order) → weight (−) → skill necessity rank → topic order → level → module order, always topologically valid (`build.py:188-210`). Multi-goal: lanes by hard date, then rank.
6. **Fit.** All placed by the hard date **and** slack ≥ buffer.
7. **If it doesn't fit.**
   - `full`: report the shortfall and never place past the date.
   - `compress`: CP-SAT lexicographic, MUST never cut, prerequisites of kept modules never dropped.
   - Then `fit_options`.
8. **Independent check.** `verify` plus the student's locks. Any problem means impossible.
9. **Consent.** Preview → accept/reject. Accept re-checks version, hash and verifier (`tools.py:1179-1236`).

**Weights**
- **Fixed policy numbers** (Section 3).
- **Per goal:** skill necessity, which is 100 for all domain goals.
- **Learned from the student:**
  - pace, 0.7–1.5 overall and per level;
  - spread (buffer);
  - suggestion acceptance band (decay 30 days);
  - interest strength (decay 60 days), a hint only.
- Nothing is learned across students.

**Tie-breaks**
- Module id order inside equal keys.
- In CP-SAT, cut the latest modules.
- In `allot`, the better rank.
- CP-SAT runs with one worker, so it is deterministic.

```mermaid
flowchart TD
    REQ["student request or signal<br/>(chat tool, card, check, calendar)"] --> VAL{"valid input?<br/>check_profile / check_goals"}
    VAL -- no --> ERR["named error → model explains<br/>(e.g. BAD_SHARE)"]
    VAL -- yes --> STATE["state from events<br/>BKT per topic, pace, weak, stuck<br/><b>Effectiveness</b>"]
    STATE --> NEED["needed modules = scope − evidence + reviews + prerequisites<br/><b>Effectiveness ↔ Complexity</b>"]
    NEED --> ORDER["order: started, stage, weight, prerequisites first<br/><b>Complexity</b>"]
    CAL["calendar + hours + exam pause + breaks"] --> DAYS["day minutes, semester share 0.5 / 1.0 / 0<br/><b>Time ↔ Academic load</b>"]
    ORDER --> PLACE["place semester work, then goal work<br/>parts ≥ 30 min, nothing past the date"]
    DAYS --> PLACE
    PLACE --> FIT{"fits with buffer?<br/><b>Time</b>"}
    FIT -- yes --> VER
    FIT -- "no (full)" --> OPT["does_not_fit + shortfall<br/>fit_options: +min/day, later date"]
    FIT -- "no (compress)" --> CUT["CP-SAT: drop SHOULD/COULD, MUST never<br/><b>Effectiveness ↔ Time</b><br/>(no-op on domain goals)"]
    CUT --> PLACE
    OPT --> VER
    VER{"verify + locks<br/>credits ≤ limit<br/><b>Academic load</b>"}
    VER -- problems --> IMP["impossible card + alternatives"]
    VER -- clean --> CARD["preview card: changes + reasons + disruption"]
    CARD --> DEC{"student accepts?"}
    DEC -- yes --> SAVE["save plan version; stale other previews"]
    DEC -- no --> REJ["proposal rejected (+lock for electives)<br/>acceptance band updates"]
    SAVE --> EV["new answers, finished modules, time spent"]
    EV --> STATE
```

---

## 7. Multi-semester behaviour

- **One horizon, many terms** `[VERIFIED]`.
  - Every build runs from today to the target date across term boundaries.
  - Each term's semester number is anchored by season (`enrol.semester_by_term`, `enrol.py:18-40`).
  - Each term's courses come from the catalogue (`enrol.courses_in`).
  - Example: S1003's horizon (Aug 2026 – Apr 2027) covers the 2026-odd term, the break between terms (all minutes to the goal, day kind `break`) and the 2026-even term (61 credits).
- **Load spreading.**
  - No front- or back-loading policy. Goal work fills the earliest free minutes in study order.
  - The semester share is fixed per day kind, so goal work naturally concentrates in recess and between terms (0% semester share there).
  - Multi-goal: each goal's share is applied over the week until its own date; after that its share goes to the best-ranked goal still running (`goals.py:92-120`).
- **Deferred work** is never stored as "deferred". Every replan rebuilds from today with all unfinished work.
  - Missed items are listed (`replan.missed`) and moved.
  - Compress keeps the forms the student accepted (`previous_forms`, minimal repair; `test_replan_stability.py:26`).
  - `disruption` scores the cost over the next 14 days.
- **History.**
  - `plans`: every accepted version with `changes`, `cuts`, `summary`, `reason`.
  - `proposals`: accepted, rejected, stale or impossible, with `reject_reason`.
  - `plan_locks`: hard rule-outs.
  - `learner_events(type='interest')`: goal rankings.
- **What later decisions read.**
  - The latest plan (diff and minimal repair).
  - All plans (to restore a domain's last tracks).
  - Locks (hard).
  - Acceptance (soft).
  - A rejected elective is never pushed again. A rejected time or track change is no longer offered by the bell for 14 days, and the chat is told about it (bug B13, fixed); the student can still ask for it.
- **Elective choice across semesters** is per slot, one term at a time. There is no multi-semester elective optimiser. **[NOT IMPLEMENTED]**

---

## 8. Explainability

| Surface | Template / source | Example (our runs where we have one; otherwise the template) |
|---|---|---|
| Plan change list (cards, history) | `replan.diff` (`replan.py:32-81`): skipped / added / dropped / shortened / restored / retimed / moved | "added queues_and_linked_lists \| weak estimate on …graph_traversal: review its prerequisite" |
| Topic state | `evidence.reason` (`evidence.py:246-277`) | "0 of 3 counted answers correct, estimate 0.12: its prerequisite is reviewed first" |
| Impossible change | `tools.py:1046` + alternatives | "With this change the goal no longer fits before 2027-04-03: short by 151.8 h." |
| Replan options | `replan.py:172` | "it would need 9110 more minutes before 2027-04-03" |
| Fit choices (track page, onboarding) | `web/pages/journey/tracks.tsx:145-165` | "Add {m} a day / Keeps your date and all the work." · "Move your date to 9 Jan 2027" |
| Compress cuts | `replan.py:49,62` | "SHOULD at weight 0.64: 240 to 155 min" (test catalogue) |
| Disruption | `replan.py:87-110` | band minor / moderate / major (on the card) |
| Multi-goal | `goals.py:80`, `web/pages/mastery/goals.tsx:81` | "…at most 0.8, so the primary goal keeps 20%"; "Short by …" |
| Exam pause | `web/pages/home/index.tsx:517-519` | "Exam time. Roadmap tasks are paused…" |
| Elective fit | `fit.py:110` | "Covers {p}% of what's left for your goal, mostly through …" |
| Credits | `verify.py:231`, `mastery.py:315-319` | "2026-odd: 67 credits registered, over the limit of 60" |
| Overload precheck / minors | `eligibility.py:213-223`, `tabs.tsx` | "Precheck passed. This is not an approval…"; "CGPA 8.0 or higher — yours is 7.81" |
| Opportunity fit | `opportunity_fit.py` | "Your readiness is 58%. Act now needs 70%. DSA is at 17% of level 2." |
| Lighter day | `lighter.py:159` | "A lighter day: "…" and N more move to {date} or later, {freed} min freed today" |
| Bell messages | `proactive.py` (code picks the trigger; LLM writes ≤ 200 chars; fixed fallback) | "You're {h} h behind and your goal date is at risk. Want me to rework the plan?" |
| Chat | `chat.py` system prompt, tool `instruction` | `[LLM-DEPENDENT]` wording |

### Trade-offs resolved silently (gaps)

1. A weak result whose prerequisite is already ahead in the plan changes nothing and shows no plan note (S1).
2. `semester_shortfall` (syllabus units that won't fit before their exam) is computed but never rendered.
3. The `workload` of a draft term is computed by `/planning/check` but not rendered on the semester page.
4. The flat 50% semester share is never explained to the student.
5. ~~Modules removed by a goal or track change show "No evidence yet" instead of "not in the new goal"~~ (B4, fixed).
6. "Moved" changes are only a count on the card; at most 25 changes are shown.
7. Shared modules in multi-goal plans go to the earliest-due goal without telling the student.
8. `change_goal` keeps the old date, hours and mode.
9. `make_id` silently drops a redundant added or dropped topic.
10. Accepting one card marks other pending cards stale.
11. The chat card does not show `alternatives`. Voicing them is up to the LLM.
12. Observed capacity (declared vs real hours) is computed but shown nowhere.

---

## 9. Evaluation and metrics

**Tests**
- `cd apps/api && uv run pytest -q` → **394 passed, 102 skipped** `[VERIFIED]`. The skipped ones need Postgres; see `tests/conftest.py`.
- Run with `data/` linked into the worktree. The test catalogue's `domains` link points at the gitignored seed.

**Tests that cover the trade-offs**

| Area | Tests |
|---|---|
| Effectiveness ↔ Time / Complexity | `test_evidence.py` (32 tests, e.g. `test_skill_check_pass_is_provisional_and_skips_one_module_not_the_topic`, `test_a_low_estimate_puts_a_review_of_the_prerequisite_in_front`, `test_four_easy_mcqs_no_longer_master_a_topic_with_written_items`, `test_ten_answers_without_mastery_is_stuck_and_a_new_method_resets_it`) |
| Time ↔ Load | `test_exam_pause.py` (6) |
| Replan stability | `test_replan_stability.py` (`test_compress_keeps_the_forms_the_student_accepted`, `test_same_day_rebuild_with_previous_changes_nothing`, `test_disruption_counts_weighted_days_and_drops_in_the_next_two_weeks`) |
| Multi-goal | `test_several_goals.py` (14) |
| Consent and impossibility | `test_plan_consent.py` (`test_week_that_does_not_fit_is_impossible`, `test_preview_rejected_by_verifier_is_impossible`, `test_stale_preview_is_refused`), `test_locks.py` (needs a DB) |
| Pace and capacity | `test_observed_time.py` |
| Load rules | `test_eligibility.py`, `test_record.py`, `test_fit.py` |
| Struggle and nudges | `test_stuck.py`, `test_nudges.py`, `test_goal_reassess.py`, `test_comeback.py` |
| Selection | `test_question_levels.py`, `test_checks.py`, `test_next_action.py` |

**Metrics over the 11 seed personas** (`run_scenarios.py`, `run_metrics.py`) `[VERIFIED]`

| Metric | Value |
|---|---|
| Plans with no day over its minutes (verifier) | **11 / 11** |
| Plans within the credit limit | **11 / 11** (highest term 67 / 75) |
| Same inputs → same fingerprint on rebuild | **11 / 11**; same-day rebuild with `previous` keeps the fingerprint: **yes** |
| Verifier problems in total | **0** |
| Full plans that fit with no evidence entered | 2 / 11 (S1001, S1003) |
| Modules by class | MUST 1,570 / SHOULD 0 / COULD 0 |
| Redundant modules removed after a 3/3 check on 8 topics (S1003) | 14 modules, 12.0 h; finish 6 days earlier |
| … after mastering one topic (sorting) | 6 modules, 2.3 h; finish 1 day earlier |
| Work reused across a goal change (S1003 → AI-ML) | 20 modules, 8.9 h; finish 5 days earlier |
| Cost of exam pause (S1003) | −23.2 h capacity; finish +9 days; still fits |

---

## 10. Limitations, gaps and bugs

### 10.1 Trade-offs we do not handle, or handle crudely

- **Academic load ↔ Complexity:** nothing weighs a hard elective against a heavy semester; course difficulty is not modelled.
- **Backlogs and CGPA don't lighten the goal plan.** The 50% semester share ignores credits, CGPA and backlogs. A backlog taken again this semester is now enrolled and gets study time (B12, fixed), but it doesn't change the share.
- **NPTEL/SWAYAM credit** is not modelled.
- **On shipped goals, the only time levers are more minutes, a later date or a narrower goal.** Optional-work trimming is promised in the UI and tools but cannot act, because everything is MUST.
- **Very low hours** fail the 30-minute minimum part on teaching days. At 3 h a week, a teaching day leaves 10 goal minutes. The survey's under-5-hour groups are 36.2% of respondents (11.8% under 2 h + 24.4% at 2–5 h). Most such plans "don't fit", with no in-engine way to simplify.
- **Interest–evidence mismatch** is surfaced (conflict line, reassess and rethink nudges) but never used to re-weight the plan. That is by design ("Your goal stays yours").

### 10.2 Where the LLM decides something that should be deterministic, or the reverse

- **Written answers without a marking guide:** `llm._grade_once` lets the model return the score directly (`llm.py:77-93`). Every bank item has a guide, so this is a fallback, but it breaks the rule.
- **Feelings** are LLM-classified (temperature 0) after a word list. They only shape wording and offer a lighter day.
- **Voicing alternatives for impossible chat changes** is LLM-dependent, because the chat card renders only `note`.
- **Reverse case:** nothing found where deterministic code makes a judgement that needs language understanding.

### 10.3 Hard-coded values that should be configurable

| Value | Where |
|---|---|
| ~~Skill necessity 100 for every domain goal~~ (fixed: B1; now per target in `tracks.json`) | `tracks.py` `NECESSITY` |
| Multi-goal limits | `goals.py:20-24` |
| Evidence constants | `evidence.py:18-33` |
| Disruption horizon and bands | `replan.py:84-110` |
| `RAMP_AFTER_BREAK_DAYS` | `daycap.py:36` |
| Next-action weights | `next_action.py` |

None of these are in `policy.json`.

### 10.4 Bugs and inconsistencies (fix before submission)

**Found by running the engine**

| # | Bug |
|---|---|
| B1 | **Fixed.** ~~All domain-goal modules are MUST (`tracks.py:126`)~~. Compress, the lighter day, "Keep the date, trim optional work", `REPLAN_LABEL["compress"]` and the MUST filter in `proactive.goal_triggers` were no-ops on shipped goals. Now each track in `tracks.json` can mark targets SHOULD or COULD (`importance`); unmarked targets and topics added by hand stay MUST, and a prerequisite is as necessary as the most necessary target that needs it, so must-haves keep their prerequisites. `Variant.necessity(topic)` feeds `build.goal_items` and the verifier's MUST check. 14 targets across the four domains are tagged. Tests: four in `test_domain_tracks.py`; the compress case of `test_domain_tracks_api.py` no longer skips (it adds DSA). |
| B2 | **Fixed.** ~~No `course_topics.csv` in the shipped seed~~: grades never seeded estimates or flagged weak passes, `covered_now` was empty and the strong-grade prior (0.45) was unused. `data/knowledge_base/course_topics.csv` now maps 44 courses to 95 topics, each at the topic's own level, every row `assumed` from the course name (no syllabus collected yet). Labs, projects, humanities, activities, physics and drawing map to nothing. The maths and programming courses also map to the AI-ML and shared Python topics. Across the 11 personas: 0–5 goal topics get a grade start each, S1005 and S1011 get weak-pass flags, S1006 leaves 5 topics to this term's courses (goal 252 → 213 h), S1010 1 (134 → 122 h); every plan still verifies. Tests: `test_course_topics_seed.py`. Replace a row's `assumed` once its syllabus is checked. |
| B3 | **Fixed.** ~~`api/roadmap/README.md` is stale~~. One claim made here was wrong: the 20 October example still reproduces (short by 90 h; compress fits at 114.5 h in 51 modules), since the README's `S001` has 3 h on a teaching day and 5 on a free day, not per-weekday minutes. What was stale: the pace line (the app does send `spent_minutes`), the 1 November merge (now 29 November), the JSON sample's numbers and `rule_checks` (limit 75), the step 1 counts, "four correct in a row" on graphs (multiple choice alone no longer masters a topic with hands-on items), and the draft-data and not-built sections, which described the old SDE catalogue as the shipped seed. The README now says its numbers come from the test catalogue, and `tests/test_roadmap_readme.py` checks every worked example, so the next change that moves one fails a test. |
| B4 | **Fixed.** ~~Misleading change reason~~: modules a goal, track or topic change took out were listed as "skipped: No evidence yet" (`state.why`). `replan.diff` now checks whether the new roadmap's goals still need the module; if not, the change is `removed` with why: the student took the topic out, only a topic they took out needed it, a track was taken out, or it is not part of the new goal. `skipped` keeps the evidence reason for its real case. The UI labels `removed` (home panel, buddy chat card). Test: `test_a_goal_change_says_the_goal_changed_not_what_the_evidence_shows`. |
| B5 | **Fixed.** ~~Low-hour weeks~~, and worse than first written: parts had to be at least 30 minutes with no exception, so at 25 minutes a day no goal work was ever placed, and at 40 a day `_take` deadlocked (a 90-minute module took 40, then no 40-minute day could hold the other 50), leaving every module unplaced with capacity to spare. Now (`build._place`): the floor is 30 minutes or the student's longest goal day if shorter; when the rest can't be split and no later day takes it whole, the last part is short; capacity and slack count only days a part fits in; the verifier uses the same floor. The week editors say which days are too short. Normal plans are unchanged (the README test). Tests: `test_short_days.py`. |

**Found by reading the code (not re-run)**

| # | Bug |
|---|---|
| B6 | Practical guess rate `GUESS["practical"]` = 0.05 vs `guess_slip` 0.03 (`evidence.py:21` vs `:50`); the two docs disagree too. |
| B7 | Dead config: `strong_score` and `weak_score` in `policy.json`. |
| B8 | Three exam lead windows: `exam_prep_days` 5, exam pause 7, `next_action.EXAM_DAYS` 14. The last ignores the student's own exam breaks. |
| B9 | **Fixed.** ~~Exam-pause limits disagree~~: one set, `daycap.PAUSE_MAX` (before 30, rest 14, ramp 21), used by the Profile API and the engine's profile check (the web form's are the same). A missing setting now means the database's default (`PAUSE_DEFAULT`: on, 7/2/5), not "off". Test: `test_exam_pause.py`. |
| B10 | **Fixed.** ~~Hours limits disagree~~ (16 h a day in the API, 8 in the day editor, 80 a week in onboarding's custom box; an all-zero week through onboarding and the chat; onboarding `finish` saved a plan that didn't fit). Now one rule, `api/hours.week_problem`: each day 0 to 8 hours and at least one day with time, used by onboarding, Profile and the chat's `set_hours` (its schema says 8). The custom weekly box stops where a day would pass 8 hours, "Add N a day" is offered only within it, a new student starts on the 7-hour preset instead of the column's 25-hour default, and `finish` refuses a roadmap that doesn't fit (409, with the shortfall). Tests: `test_hours_rule.py`. |
| B11 | The credit check can't fire on seed data (max 67 < 75). `rules.json` has no overload rule, so the precheck is never PASS. The credit-row lookup is copied three times (`enrol.credit_checks`, `official.credit_row`, `acads._credit_limit`). |
| B12 | **Fixed.** ~~Retakes and overloads are not enrolled~~: a backlog registered this semester with no grade (`engine.academic_profile` → `retakes`) is now enrolled in the current term (`enrol.courses_in`), so it gets study time and its credits count. S1011 retook all five backlogs in the next semester, of the other parity, which the assumed parity rule called "not possible": an assumption now passes or stays unknown, never fails. `choose_elective` refuses a course already chosen for another slot. Device-local overload drafts in Semester Planning are still not sent to the roadmap. Tests: `test_retakes.py`, `test_eligibility.py`. |
| B13 | **Fixed.** ~~`reject_reason` is stored but never read; rejected changes can come back; Semester Planning ignores `plan_locks`~~. `tools.recent_rejections` (14 days): the chat's context lists them with the reason; proposing the same change again still works (the student may ask) but the buddy is told it was a no; the bell drops a chip for a turned-down change, and a message left with no offer (a lighter day rests 3 days). Semester Planning leaves a ruled-out elective out of the slot, the ranking and the save rule, and marks it `ruled_out`. Tests: `test_locks.py`. |
| B14 | **Fixed, by removing the claim path.** No code wrote a `claim` event, by design: nothing is skipped on the student's word. The engine's `claim` event, `state.claimed` and the diff reason "the student says they already know it" are gone (a `claim` event is now an unknown type). Instead, a change about one topic turned down as "I already know it" offers the short check (`claim_known`) on its card (`tools.check_offer`), and the chat is told to do the same. The `learner_events` CHECK still lists `claim`; no row has it. Tests: `test_chat_and_checks.py`, `test_chat_cards_db.py`. |
| B15 | **Fixed.** The chat card shows a "not possible" change's alternatives (more time a day, a later date, trim optional work); each makes one new card with the change and the fix (`POST /api/me/proposals/{id}/fit`, built like the Journey's). Tool output is shrunk to fit and stays whole JSON (`chat.fit_json`: the longest list is halved, with `<key>_left_out`). A checker refusal comes with what to do (`tools.checker_fixes`: a ruled-out course, the credit limit, too little spare time; a planner fault is logged and said as ours). Tests: `test_chat_and_checks.py`, `test_chat_cards_db.py`. |
| B16 | **Fixed.** The prompt's write-tool list is built from the code (`tools.WRITE_NAMES` + `lighter_day`), so it has `set_goals`, `change_several` and `lighter_day` and can't drift. `learner_state` now carries `goal_interest` (`interest.for_user`) when the student has several goals or another one leads. An impossible change "stays in the history as not possible". Test: `test_chat_and_checks.py`. |
| B17 | `compare_goals` compares only each domain's base goal. `shares_skills_with_current` uses the other goal's skill count as the denominator. |
| B18 | Observed capacity has no UI. Its weekly estimate includes exam-pause and break weeks and drops weeks with no tracked time, which biases it upward. |
| B19 | `docs/roadmap/restart-and-postponed.md` is not implemented; `comeback.py` is what runs. `docs/community/proactive-buddy.md` priority order, cap behaviour and "goal at risk" definition disagree with `proactive.py`. |
| B20 | **Fixed, and wider than written.** The server runs in UTC, so not only the daily cap but the whole app's "today" (`date.today()`) turned over at 5:30 in India. `api/clock.py`: every today and now on the student's timezone when known, else `APP_TZ` (Asia/Kolkata); the cap counts the student's day (`AT TIME ZONE`); timestamps compared with `engine_now` use the same zone; a reminder for the student's own calendar item comes even in sleep hours. Tests: `test_clock.py`, `test_nudges.py`, `test_nudges_api.py`. |
| B21 | `lighter.defer` gives the same error ("no optional work that can move") when the real cause is no room before the goal date. Home's ramp copy always says "after exams", even after a vacation. |
| B22 | **Fixed.** The skill check's in-check estimate uses each item's own guess and slip (`guess_slip`), as mastery does. A module check counts a right answer marked "Guessing" weakly (guess at least 0.5), as mastery does. Item difficulty (Elo) learns only from first answers that count: no rapid guesses, nothing answered after its worked example. Tests: `test_chat_and_checks.py`, `test_chat_cards_db.py`. |
| B23 | `stuck.load` counts `claim_known` verification quizzes as practice sets. `stuck._resource` returns the next module, not a different resource. "rethink" needs ≥ 20 answers in practice. The "re-check" means one written item in checks, one level-3 MCQ in the weekly check, and "one explain question" in `mastery.py:187`. |
| B24 | **Fixed.** CGPA and SGPA are cut to two places, not rounded (`record.two_places`): 6.995 no longer shows as 7.00 or passes a 7.0 floor (S1001's SGPAs read 7.63 and 7.11, not 7.64 and 7.12). "credits, above the limit"; the `tools.py` comment fixed (open electives do have options); the opportunity drawer shows its reasons at fit 0 ("Not eligible yet: ..."); `semester_shortfall` reaches Home (`summary.semester_behind`); a draft's `workload` shows on Semester Planning; the stale lines in `docs/personalisation/README.md` updated. |

---

## 11. Report-ready condensed version

> **Key trade-offs**

Every plan a student sees balances four forces:
- **learning effectiveness:** does the student actually acquire the skill;
- **time:** the hours they have before their target date;
- **academic load:** the courses, credits and exams of their semester;
- **content complexity:** how deep the prerequisite chain behind a topic runs.

Our survey of over 600 students shows why these collide. 56.7% can give at most 8 hours a week to independent learning, 42.5% say academics leave too little time, and 41.7% struggle to follow a schedule. A buddy that ignores any one of the four forces produces a plan the student abandons.

**One rule decides all four: the model proposes, deterministic code decides and checks.** The language model understands the request and explains the outcome. The plan itself is computed by a pure planning engine. The same inputs always give the same plan, with the same fingerprint, which we confirmed on all eleven seed personas. An independent checker re-derives every rule before the student sees anything. No change is applied until the student accepts a preview.

**Time against scope: say what fits, never shrink silently.** When the goal does not fit before the target date, the buddy says by how much and computes the smallest fix: extra minutes a day, or the earliest date that works.
- Demo: a student who wants a DSA-ready profile in six weeks is told the work is 143 hours more than the weeks allow. The earliest date that fits is 9 January.
- The student can also narrow the goal. Dropping a single advanced topic took one plan from 156 to 63 hours.
- Impossible combinations are refused with the reason and the valid limit. Example: a second goal cannot take more than 80% of goal time, so the main goal keeps a fifth.

**Effectiveness against time: evidence, not claims, removes work.** 36.7% of students find it hard to judge their own level, so the buddy measures it. Each topic carries a probability that the student knows it, updated by every counted answer. Rushed answers and answers after seeing a worked example don't count.
- A 3/3 skill check skips only the first module of a topic; the next module's check must confirm it.
- Mastery needs an estimate of 0.95, the last three answers right, and a written answer or a hands-on task. Recognising an answer is not the same as explaining it.
- Demo: a skill check on eight topics removed 14 modules (12 hours) and brought the finish forward by six days. Changing goal from software to data science reused a mastered Python topic and saved 20 modules.

**Effectiveness against complexity: back-fill before stretch.** 80.2% of students say they leave difficulties unresolved. When a topic's estimate falls below 0.40, the buddy places a review of its prerequisite in front of it. After ten answers without progress it stops drilling and asks the student to try another way in: a worked example, then a study circle, then a mentor. Quiz questions aim at a 70% chance of a correct answer and are never harder than the module the student is on.

**Time against academic load: exams win.** The institute calendar sets each day's split.

| Day | Course study | Goal study |
|---|---|---|
| Teaching or weekend day | half | half |
| 5 days before exams, and exam days | all | none |
| Recess and between terms | none | all |

With exam pause on (the default), roadmap tasks stop a week before exams. Two rest days follow, then five days easing back from a third of the usual time. Demo: the pause cost one student nine days on their finish date, and the plan still fit. The credit limit is a hard rule checked on every plan.

**Overrides are remembered.** A student who rules out an elective never sees it suggested again; the checker treats it as a broken rule. Every accepted version is kept with its list of changes and reasons, so a replan changes as little as possible of what the student already accepted.

**Known gaps** we are closing before submission:
- Every module of our shipped goals is currently a must-have, so "keep the date, trim optional work" cannot act.
- Course grades are not yet linked to goal topics.
- The planner does not lighten goal work for a heavy or backlogged semester.
- Online credit routes (NPTEL/SWAYAM) are not modelled.

```mermaid
flowchart LR
    S["Student request<br/>or new evidence"] --> E["Engine: scope − evidence<br/>+ prerequisite reviews"]
    E --> D["Days: calendar split<br/>exams first"]
    D --> F{"Fits before<br/>the target?"}
    F -- yes --> C["Checker: rules,<br/>credits, locks"]
    F -- no --> O["Shortfall + smallest fix:<br/>minutes/day or later date"]
    O --> C
    C --> P["Preview card<br/>with reasons"]
    P --> A{"Student<br/>accepts?"}
    A -- yes --> V["New plan version"]
    A -- no --> R["Remembered<br/>(locks, acceptance)"]
```

---

## Appendix A: simulation commands and outputs

All read-only. Run from the repo root of this worktree. `data/` must point at the seed: `ln -s <main checkout>/data data`.

```bash
cd docs/personalisation/tradeoff-scripts
SEED=<repo>/data/seed <repo>/apps/api/.venv/bin/python run_scenarios.py > output.txt     # S1–S11, baseline, metrics
SEED=<repo>/data/seed <repo>/apps/api/.venv/bin/python run_metrics.py > output_metrics.txt
cd ../../apps/api
APP_TODAY=2025-08-04 <repo>/apps/api/.venv/bin/python ../../docs/personalisation/tradeoff-scripts/run_compress_fixture.py   # compress on the test catalogue
<repo>/apps/api/.venv/bin/python -m pytest -q        # 394 passed, 102 skipped
```

| File | What |
|---|---|
| `harness.py` | builds profiles like `api/engine.py engine_profile` from `seed/students.csv` + `student_courses.csv` and the persona hours in `scripts/seed_journeys.py` |
| `run_scenarios.py` → `output.txt` | baseline, metrics, S1–S11, multi-goal |
| `run_metrics.py` → `output_metrics.txt` | time-to-goal before/after evidence; same-day stability |
| `run_compress_fixture.py` → `output_compress_fixture.txt` | the MUST/SHOULD/COULD compress path and replan on the test catalogue |

Key excerpts (full text in the output files):

```
METRICS over the 11 personas
plans with no day over its minutes (verify): 11/11
plans whose credits are within the limit (rule_checks all ok): 11/11
same inputs -> same fingerprint on a rebuild: 11/11
total verifier problems: 0
full plans that fit before the target date with no evidence entered: 2/11
module classes across all 11 domain-goal roadmaps: {'MUST': 1570}

S2  3 h/week full: does_not_fit goal 155.5 h capacity 54.5 h short 151.8 h
    3 h/week compress: ... note 'MUST modules alone do not fit before the hard date'
    3 h/week fit options: {'more_minutes_per_day': 90, 'later_date': None}
    replan on 2026-08-17: missed 12 items; shift offered=False (it would need 9110 more minutes before 2027-04-03)

S10 target in 6 weeks: does_not_fit short 143.3 h; fit options {'more_minutes_per_day': None, 'later_date': '2027-01-09'}
    BAD_SHARE: the other goals' shares add up to 0.9; at most 0.8, so the primary goal keeps 20%
    BAD_GOALS: at most 3 other goals besides the primary one

test catalogue, hard date 2025-11-01: full does_not_fit short 83.7 h; fit options {'more_minutes_per_day': 120, 'later_date': '2025-12-18'}
  compress: fits, goal h 127.8, cuts {('dropped','SHOULD'): 18, ('shortened','SHOULD'): 7, ('dropped','COULD'): 6}, MUST kept 54, verify: []
missed work after 10 days followed + 3 idle: shift offered True finish 2025-12-13; compress offered True keeps finish True shortened 1
    shortened Layered model and encapsulation | COULD at weight 0.36: 240 to 100 min
```

## Appendix B: files referenced

**Engine** (`apps/api/src/api/roadmap/`)
- `build.py`, `daycap.py`, `compress.py`, `replan.py`, `verify.py`, `state.py`, `evidence.py`, `enrol.py`, `goals.py`, `tracks.py`, `kb.py`, `policy.py`, `README.md`

**API** (`apps/api/src/api/`)
- `engine.py`, `tools.py`, `chat.py`, `intent.py`, `llm.py`, `answers.py`, `checks.py`, `difficulty.py`, `question_levels.py`, `diagnostic.py`, `mastery.py`, `stuck.py`, `sets.py`, `next_action.py`, `lighter.py`, `capacity.py`, `comeback.py`, `proactive.py`, `feelings.py`, `fit.py`, `opportunity_fit.py`, `eligibility.py`, `record.py`, `official.py`, `interest.py`, `domain_goal.py`, `resources.py`, `consent.py`
- `routes/plan.py`, `routes/profile.py`, `routes/onboarding.py`, `routes/acads.py`, `routes/dashboard.py`, `routes/checks.py`, `routes/practice.py`, `routes/calendar.py`
- `migrations/versions/0007_create_learning.py`, `0027`, `0029`, `0033_exam_pause.py`

**Web** (`apps/web/src/`)
- `components/buddy/chat.tsx`
- `pages/journey/tracks.tsx`, `pages/onboarding/week.tsx`, `pages/home/index.tsx`, `pages/semester/tabs.tsx`, `pages/mastery/goals.tsx`, `pages/opportunities/shared.tsx`
- `lib/calm-catalog.ts`

**Seed** (`data/seed/`)
- `roadmap/policy.json`, `rules.json`, `calendar.json`, `minors.json`, `open_electives.json`, `domains/*`, `students.csv`, `student_courses.csv`

**Tests** (`apps/api/tests/`)
- `test_evidence.py`, `test_exam_pause.py`, `test_replan_stability.py`, `test_several_goals.py`, `test_plan_consent.py`, `test_observed_time.py`, `test_eligibility.py`, `test_record.py`, `test_fit.py`, `test_stuck.py`, `test_goal_reassess.py`, `test_comeback.py`, `test_question_levels.py`, `test_checks.py`, `test_next_action.py`, `test_domain_tracks_api.py`, `fixtures/old-catalogue/`

**Scripts and docs**
- `apps/api/scripts/seed_journeys.py`
- `docs/roadmap/exam-pause.md`, `docs/roadmap/restart-and-postponed.md`, `docs/community/proactive-buddy.md`, `docs/personalisation/README.md`
