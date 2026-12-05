# Guidance-only goals: UPSC, startup, MS abroad / PhD, MBA / CAT

Plan, written 5 Dec 2026. **Built** 6 Dec 2026: see [What was built](#what-was-built-6-dec) at the end for where it
differs from the plan and what is left.

## Why

The end-term guidelines (§1.2, student profiles) ask us to "cover a wider range of goals than the ones you
demonstrate in depth", and say a student we cannot serve fully "may be given goal guidance only, with a clear
statement of what the buddy cannot verify". The Adaptation rubric asks the buddy to "say clearly when a request is
not possible and offer the best valid option". Appendix A of the problem statement names four personas. We serve the
software persona fully and the research one in part (GATE CH, `aiml:@research_ms`). UPSC and startup are not modelled.

Today a student who wants UPSC cannot say so:

- Onboarding rejects any goal outside `kb().variants` with "Unknown goal" (`apps/api/src/api/routes/onboarding.py:201`).
- The chat prompt lists only the four domains (`apps/api/src/api/chat.py:83`) and has no rule for any other goal,
  so the model improvises. It may invent a plan with courses that are not in the knowledge base, or it may stall.
- `docs/personalisation/README.md:170` and `:288` already admit the gap.

## Decisions taken

| Question | Decision |
| --- | --- |
| Which goals | **UPSC CSE**, **Startup**, **MS abroad / PhD**, **MBA / CAT** |
| Can a guidance goal stand alone? | **Yes.** A student with only UPSC gets no goal roadmap but keeps the semester plan, related electives, exam pauses and a goal page. The buddy offers a tracked side goal and never forces one |
| Full domains (skills, modules, questions)? | No. That is level 3, and the brief does not ask for it |
| Content | Links only, never copied. Every link has a row in `data/sources.csv` with an as-of date |

## What a guidance goal is

| | Tracked goal (sde, aiml, cbf, chemical) | Guidance goal |
| --- | --- | --- |
| Skills | Topics, modules and levels | A **checklist of skill areas** (from the crawler taxonomy) with no levels |
| Roadmap | Day by day, verified | **None.** A suggested weekly-hours band only |
| Mastery | From counted answers | **None.** Shown as "not measured here" |
| Courses | Fit worked out from topics | A **hand list** of catalogue courses, each with a one-line reason, marked `assumed` |
| Resources | Per module | 2 or 3 per skill area, picked from the crawl |
| Dates | Institute calendar | Outside milestones (prelims, CAT, application windows), each with source, as-of and `official_status` |
| What we can verify | Everything in the plan | CGPA, credits, graduation rules, electives on offer, the student's own hours |
| What we cannot | n/a | Readiness for the exam or venture, exam dates beyond the cited notice, optional-subject choice, admissions odds |

**Partial verification.** Some skill areas of a guidance goal are tracked topics in our knowledge base, for example a
startup's accounting, marketing, strategy and programming, or CAT's quantitative methods. For those areas the goal page
shows real mastery and offers the matching track as a side goal (`set_goals`). Everything else is labelled
"not measured here". This turns "we can't help" into "we can measure 5 of your 16 areas".

## Data

### Files

```text
data/knowledge_base/guidance/
├── goals.json        the four goals: skill areas, courses, milestones, hours band, can / cannot verify
├── resources.csv     2-3 curated links per skill area
└── README.md         where each part came from, and how to re-crawl
```

`goals.json`, one entry per goal (UPSC shown; trimmed):

```json
{
  "status": "CURATED",
  "checked": "2026-12-0X",
  "goals": [
    {
      "id": "guide:upsc_cse",
      "name": "UPSC Civil Services (IAS, IPS, IFS)",
      "family": "competitive_exam",
      "description": "Prelims, Mains and interview, prepared alongside the degree.",
      "hours_per_week": {"low": 8, "high": 15, "basis": "heuristic", "note": "not from an official source"},
      "skills": [
        {"id": "indian_polity_constitution", "name": "Indian polity and constitution", "area": "GS2",
         "tracked_topics": []},
        {"id": "indian_economy", "name": "Indian economy", "area": "GS3",
         "tracked_topics": ["cbf_..."]}
      ],
      "courses": [
        {"course_id": "CH2-HU-B", "why": "History is a GS1 paper and a common optional", "status": "assumed"},
        {"course_id": "OE-HS-201", "why": "Covers the economy part of GS3", "status": "assumed"}
      ],
      "milestones": [
        {"name": "CSE Preliminary exam", "kind": "exam", "start": "2027-05-..", "end": "2027-05-..",
         "source_id": "GUIDE-UPSC-CAL-2027", "official_status": "VERIFIED", "as_of": "2026-12-0X"}
      ],
      "can_verify": ["Your CGPA and graduation requirements", "Which related electives you can still take", "Your weekly hours"],
      "cannot_verify": [
        "Your readiness for the exam: there are no UPSC questions or mastery tracking here",
        "Exam dates after the cited notice: check upsc.gov.in",
        "Which optional subject suits you: we only show which of your electives overlap"
      ],
      "outside_help": ["Your institute's career / civil-services cell"],
      "tracked_companions": []
    }
  ]
}
```

Rules for the file:
- Ids start with `guide:`, so they can never collide with a variant id (`aiml:@...`). `kb.variants` never holds them.
- `courses[].course_id` must exist in `courses.csv` or `open_electives.json`. The loader fails otherwise.
- `tracked_topics` must exist in `kb().topics`. The loader fails otherwise.
- Never name our institute or its cells. Write "your institute's incubation cell" (the critical rule in §3 of the
  guidelines).
- The file's `status` / `checked` block follows the same provenance format as the other seed files (`api/official.py`),
  so a milestone can return `official_status` and `can_assert` the same way the academic tools do.

### Content per goal

| Goal | Skill areas (from the crawler taxonomy) | Catalogue courses (to check) | Milestones and their source | Tracked overlap |
| --- | --- | --- | --- | --- |
| **UPSC CSE** | 20 in `upsc_cse`: history, polity, geography, economy, environment, S&T, ethics, essay, answer writing, CSAT aptitude, current affairs, interview. `optional_subject` and `qualifying_language_papers` depend on the student's own choice, so they get a note and no links | `CH2-HU-A` Development of Societies, `CH2-HU-B` History and Civilization, `CH3-HU-A` Philosophy (GS4 ethics), `CH3-HU-B`, `OE-HS-201` Economics for Engineers, `CH7-LM`/`CH8-LM` | Notification, Prelims, Mains: the UPSC annual calendar PDF linked from `upsc.gov.in/examination-calendar/` (the page loads it with JavaScript, so download it by hand) | Small: economics topics, if any |
| **Startup** | 16 in `entrepreneurship_tech_startup`, plus `entrepreneurship_business` and `_deep_tech` merged (about 25 unique): customer discovery, business model, MVP, GTM, unit economics, fundraising, pitching, legal (India), IP | `OE-HS-201`, `CH7-LM`/`CH8-LM`, `CH5..8-OE*` slots, the chemical plant-economics course | No exam. Milestones are the student's own: 20 customer interviews, an MVP, a pitch. Startup India (`startupindia.gov.in`) for recognition and schemes | **Large:** cbf accounting, managerial accounting, marketing, strategy; core programming |
| **MS abroad / PhD** | Non-chemical skills of `chemical_core_ms_abroad` and `chemical_core_phd`: research methodology, literature review, scientific writing, SOP, proposal writing, English proficiency, analytical writing, GRE aptitude, interview | Research project / thesis courses in the catalogue, PG-level electives | GRE and TOEFL info (`ets.org/gre`, `ets.org/toefl`; tests run all year). An application-season window (Sep–Dec), marked `heuristic` | **Large:** the chemical core topics (`chemical:@chemical_engineering_core`), maths and statistics, programming. `tracked_companions` suggests the GATE CH goal |
| **MBA / CAT** | **New in the crawler taxonomy** (see below): quantitative aptitude, data interpretation and logical reasoning, verbal ability and reading comprehension, business awareness, group discussion and interview, written ability | `OE-HS-201`, `CH7-LM`/`CH8-LM`, plant economics | CAT registration (Aug–Sep) and exam (late Nov): `iimcat.ac.in` | cbf quantitative methods, accounting, strategy, marketing |

### Collecting it with the crawler (`../adobe-final-boss/data-crawl`)

The link crawler already has the skill lists for UPSC (`upsc_cse`, `upsc_ese`, `upsc_ifos`), startup
(`entrepreneurship_*`) and higher studies (`chemical_core_ms_abroad`, `chemical_core_phd`) in
`taxonomy/new-goals.json`. None of those skills had been crawled before (`out/links/skills.csv` holds 33 software
skills).

Steps:

1. **Add MBA / CAT to the crawler taxonomy.** Add a `mba` goal with a `mba_cat` variant to `taxonomy/new-goals.json`,
   and its new skills to `taxonomy/new-skills.csv` with searchable names, for example `cat_dilr`
   "CAT data interpretation and logical reasoning", `cat_varc` "CAT verbal ability and reading comprehension",
   `gd_pi` "MBA group discussion and personal interview", `business_awareness` "Business awareness for MBA entrance".
   Reuse `aptitude`, `current_affairs` and `interview_communication`.
2. **Crawl.** No model calls and no `.env` are needed. Everything is cached under `.cache/`, so a stopped run resumes:
   ```bash
   cd ../adobe-final-boss/data-crawl
   uv run datacrawl --variant upsc_cse,entrepreneurship_tech_startup,entrepreneurship_business,entrepreneurship_deep_tech,chemical_core_ms_abroad,chemical_core_phd,mba_cat \
     --per-skill 15 --sources nptel,mit,wikipedia,books,youtube --out out/guidance
   # then the web source alone, slowly (free search starts refusing after ~40 searches):
   uv run datacrawl --variant <same> --per-skill 15 --sources web --delay 5 --out out/guidance-web
   ```
3. **Curate by hand** to 2 or 3 links per skill area in `resources.csv`. The crawler keeps whatever a search returns
   and has no relevance check. Preference order: NPTEL / MIT OCW / an official body (UPSC syllabus, ETS, NCERT) >
   Wikipedia for orientation > a well-known YouTube channel or playlist > a book record. Drop coaching-institute ads,
   paid courses and listicles.
4. **Add by hand** what the crawler has no source for: NCERT textbooks (`ncert.nic.in/textbook.php`, the standard UPSC
   base), the UPSC syllabus and calendar PDFs, the ETS GRE/TOEFL pages, the CAT site, Startup India. That is about 10 rows.
5. **Sources.** One `data/sources.csv` row per link, using the existing columns. Use `data_type` "Guidance resource"
   or "Exam milestone", `reuse_status` "Link only", and a licence where one is stated (MIT OCW CC BY-NC-SA, NPTEL
   CC BY-SA, NCERT and government pages: "No applicable licence documented, link only").
6. **Quality.** Add a short section to `data/data_quality_report.md`: links checked by hand on date X, dead-link check
   by a script (HEAD on every URL), milestone dates copied from the cited PDF, and the open caveats.

**Trial crawl (5 Dec)**, `upsc_cse` + `entrepreneurship_tech_startup`, 8 links per skill, no web source: see
[Trial crawl](#trial-crawl-5-dec) at the end. The headline: 272 links, every crawlable skill filled, but mostly from YouTube.
NPTEL and MIT match only a few of these skills by name, so curation and the hand-added official sources matter more
here than for the software goals.

Size estimate: 4 goals × ~20 skill areas × 2.5 links ≈ **200 curated links**, plus ~15 milestone and official rows.

## Backend

| # | Change | Where |
| --- | --- | --- |
| B1 | Load `guidance/goals.json` and `resources.csv` into `kb().guidance` (a dict of `GuidanceGoal`). Validate course ids, topic ids, source ids and dates. Do not put them in `kb().variants`: `compare_goals`, mastery, the roadmap and verify all iterate variants and expect topics | `api/roadmap/kb.py` |
| B2 | A `learner_settings.guidance_goal text NULL` column, checked against `kb().guidance`. One guidance goal at a time. The tracked main goal and its side goals stay as they are | migration `00xx_guidance_goal.py`, `engine.update_settings` |
| B3 | Onboarding: `goals_catalogue()` returns the guidance goals as cards marked "Guidance only", each with its `cannot_verify` lines. `save_settings` accepts `guidance_goal`. `finish` accepts a student with a guidance goal and no `goal_variant_id`: it builds no goal roadmap and marks onboarding done | `routes/onboarding.py` |
| B4 | **No-roadmap mode.** `engine.build` raises "no goal yet" today, and Home, Journey, Mastery, the proactive loop and notifications assume a plan. Every caller has to treat "guidance only, no plan" as a normal state, not an error. This is the largest piece; see [Risks](#risks) | `engine.py`, `routes/dashboard.py`, `proactive.py`, `next_action.py`, `routes/mastery.py` |
| B5 | `GET /guidance` returns the student's goal: skill areas with tracked mastery where `tracked_topics` exist (from `mastery.student_state`) and "not measured" otherwise; the related courses filtered to those the student can still take (slot open, offered, prerequisites met, using the existing eligibility checks); upcoming milestones with `official_status`; the can / cannot-verify lines | new `routes/guidance.py`, `api/guidance.py` |
| B6 | Electives: a "Related to your UPSC goal" badge on a course in Semester / Acads, with its `why` and "assumed". This is a label, not part of the fit score, so ranking by tracked goals does not change | `routes/acads.py` `_view` |
| B7 | Milestones become exam pauses. When the goal is chosen, and when a milestone becomes known, propose an `add_break` card (kind `exam`) for each exam milestone with dates. The student accepts it, as with any card | `tools.py` (reuse `add_break`) |
| B8 | Buddy: `learner_state.guidance_goal` = {name, cannot_verify, next milestone}; a read tool `get_guidance` (the B5 view); `list_goals` and `compare_goals` add guidance goals as rows with `kind: "guidance"` and no gap. A switch to or from a guidance goal is a `change_goal` card like any other | `chat.py`, `tools.py` |
| B9 | Prompt rule in `chat.py`: when a student names a goal that is not in `list_goals` (or is a guidance goal), say plainly that it is not tracked; quote `cannot_verify` as given; give only what `get_guidance` returns; offer the `tracked_companions` or matching tracks as a side goal; never write a study plan for the exam itself. When a goal is not even a guidance goal (law, design, medicine...), say so and ask one clarifying question. Do not refuse it as off-topic | `chat.py` SYSTEM |
| B10 | Hours. Guidance prep time comes out of the same week. On choosing a guidance goal beside a tracked one, the buddy proposes a `set_hours` card that lowers roadmap minutes by the student's chosen prep hours. It is proposed, never done automatically | `tools.py` |
| B11 | Admin: guidance goals are seed files, reloaded at startup and by reset. Read-only in the admin page (a list with sources), enough for "data control"; editing goes through the file | `routes/admin.py` |

Nothing here is decided by the LLM. Courses, milestones, the can / cannot lists and tracked mastery are all read
from files or computed. The LLM only explains them and asks the clarifying question.

## Frontend

| # | Change | Where |
| --- | --- | --- |
| F1 | Onboarding direction: a "Not tracked here" group of four cards below the domains. Picking one shows the can / cannot lists before confirming, and an optional "also track" picker (a tracked side goal) | `pages/onboarding/direction.tsx` |
| F2 | A Goal page for a guidance goal: skill areas (tracked bar or "not measured here"), related courses, the milestone timeline with source and "as of", resources per area, can / cannot | new `pages/guidance/` |
| F3 | Home and Journey without a roadmap: one card that links to the goal page, the semester plan and the next milestone, instead of an empty or broken page | `pages/home`, `pages/journey` |
| F4 | Profile: the guidance goal next to the tracked goals, with change and remove | `pages/profile` |

## Student profiles

Add about 15 rows with guidance goals to `data/student_profiles.csv` (the separate profiles task), covering each goal
at least three times with the edge cases:
- **Alone.** A sem-5 UPSC student with CGPA 6.4 and one backlog: protect CGPA and graduation first.
- **Beside a tracked goal.** MS abroad + GATE CH (CGPA 8.9); startup + cbf consulting.
- **Changing.** A student who moves from sde to MBA in sem 7.
- **Conflicting evidence.** A startup student with a weak accounting score: the tracked overlap shows the gap.
- **Outside the programme.** A mechanical student who wants UPSC: guidance only, and the course list cannot be
  verified for that branch. This is exactly the guidelines' case.

## Tests and acceptance criteria

| # | Acceptance criterion | Test |
| --- | --- | --- |
| A1 | Every guidance course id, topic id and source id exists, and every resource URL answers 200 at check time | loader unit test, plus `scripts/check_guidance_links.py` (run by hand, not at startup: no outbound calls in evaluation) |
| A2 | A student can finish onboarding with only UPSC; Home, Journey, Mastery and chat load without errors | API tests and a Playwright pass on the test DB (`browser-check-test-db` memory) |
| A3 | Asked "I want to prepare for UPSC", the buddy says it is not tracked, quotes the cannot-verify lines, names only courses from `get_guidance`, and offers a side goal | chat test with a recorded LLM reply, plus a prompt regression case |
| A4 | Asked "make me a UPSC study plan", the buddy declines to invent one and points to the goal page and resources | same |
| A5 | Asked about a goal we have nothing for ("I want to be a lawyer"), the buddy says so and asks one clarifying question | same |
| A6 | Choosing a guidance goal with an exam milestone produces an `add_break` card with the cited dates | API test |
| A7 | Tracked overlap shows real mastery for a startup student with cbf evidence, and "not measured" for the rest | `api/guidance.py` unit test |
| A8 | Reset restores the guidance files' state; no network call happens at startup | existing reset test, extended |

## Order and effort

| Phase | Work | Effort |
| --- | --- | --- |
| 1. Data | MBA skills in the crawler, the crawl, curation to ~200 links, ~15 official rows, `sources.csv`, quality note | 1–1.5 days (curation is most of it) |
| 2. Backend core | B1, B2, B3, B5, B8, B9 | 1 day |
| 3. No-roadmap mode | B4 and F3: every caller of the plan, and Playwright on each page | 1 day, the riskiest phase |
| 4. Extras | B6, B7, B10, B11, F2, F4 | 1 day |
| 5. Profiles and tests | ~15 profile rows, A1–A8 | 0.5 day |

**If time runs short, cut in this order:** B10 (hours card), B11 (admin view), then B6 (elective badge). Keep B9 (the
chat rule) and A3–A5 whatever happens: they carry most of the rubric's value (Adaptation: "say clearly when a
request is not possible"; UX: "ask clarifying questions when a goal is vague").

## Risks

- **No-roadmap mode touches many screens.** If phase 3 slips, fall back to "a guidance goal must sit beside a tracked
  goal, defaulting to the student's branch basics". That still meets the guidelines, but it is weaker for the pure
  UPSC persona.
- **Stale dates.** UPSC and CAT dates change every year. Store the year's notice with `valid_to`, so
  `api/freshness.py` marks it out of date afterwards and the buddy says "check the site" instead of stating it.
- **Crawl quality.** There is no relevance check, and for UPSC the results are mostly YouTube. Budget the curation
  time, and prefer NCERT and official pages, which are added by hand.
- **Placeholder open electives.** `open_electives.json` is marked PLACEHOLDER. Related-course lists that use
  `OE-HS-201` inherit that, so show its `official_status`.
- **No IIT name** anywhere in resources or `outside_help`.

## Trial crawl (5 Dec)

Run: `uv run datacrawl --variant upsc_cse,entrepreneurship_tech_startup --per-skill 8 --sources nptel,mit,wikipedia,books,youtube`
(34 unique skills, about 20 minutes, no web source, no model calls). The output was kept outside both repos.

| Variant | Skills | With links | Links | YouTube | Wikipedia | Books | NPTEL | MIT |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `upsc_cse` | 20 | 18 | 144 | 82 | 27 | 29 | 6 | 0 |
| `entrepreneurship_tech_startup` | 16 | 16 | 128 | 61 | 27 | 23 | 4 | 13 |

What it shows:
- **UPSC is mostly YouTube, and mostly coaching channels** ("Complete Indian Polity for UPSC Prelims 2026", free
  playlists by coaching institutes). NPTEL matched only 4 of 20 areas (environment, economy, society, international
  relations) and MIT none. NCERT and the official syllabus have to be added by hand, as planned.
- **Wikipedia is often off-target.** Ethics returned an article about one civil servant; polity returned the
  "Civil Services Examination" article. Keep a Wikipedia link only when it names the area itself.
- **Book rows are Open Library records,** some of them for guide books ("One liner Compendium"). Keep standard texts only.
- **Startup is better served:** MIT and NPTEL cover 9 of 16 areas (product strategy, GTM, MVP, pitching, legal...),
  so its curation is quicker.
- `optional_subject` and `qualifying_language_papers` have no links, by design (`crawl=no`): they depend on the student's choice.

For the full run, raise `--per-skill` to 15 so curation has more to choose from, and add the web source in its own slow
run for course pages and notes.

## What was built (6 Dec)

### Data

- `data/knowledge_base/guidance/goals.json`: the four goals, 67 skill areas in all, related courses, milestones and
  the can / cannot lists. Only UPSC has official dates (the 2027 programme of 20 May 2026): notification, last date to
  apply, Prelims, Mains. CAT 2027 isn't announced, so its windows are ASSUMED. GRE, TOEFL, applications and every
  interview window are HEURISTIC.
- `data/knowledge_base/guidance/resources.csv`: 145 links, 135 for skill areas and 10 official pages, built by
  `apps/api/scripts/guidance/build_resources.py` from the crawl (`--per-skill 15`: 73 skills, 1065 links, about half of
  them YouTube). The script holds the hand curation (2–3 links per area: NPTEL and MIT first, then a well-known
  channel, a standard book, a Wikipedia article on the area itself). It also rewrites the `Guidance resource` and
  `Exam milestone` rows of `data/sources.csv` (146 rows, every link "link only").
- **Quality note.** No relevance check runs on the crawl, so every link was read by title and channel before it was
  kept. UPSC links are mostly coaching channels' long videos, a few in Hindi (marked). Off-target Wikipedia pages
  (people, unrelated exams) and off-topic books were dropped. CSAT practice points at UPSC's own past papers, and
  current affairs at PIB and PRS, not at daily-news videos. *Optional subject* and *Qualifying language papers* have
  no links (they depend on the subject chosen); their notes say so. The official URLs answered 200 on 6 Dec; there
  is no script that re-checks links yet (A1's link half).
- Seed: `learner_settings.guidance_goal` for four students beside their tracked goal: 4 startup, 9 MS / PhD, 14 MBA,
  18 UPSC. The ~15 `student_profiles.csv` rows are not written.

### Backend

| # | State | Where it differs |
| --- | --- | --- |
| B1 | Built: `api/roadmap/guidance.py`, loaded at the end of `load_kb` | No `guidance/` folder means no guided goals (the test catalogue has a copy) |
| B2 | Built: migration `0047_guidance_goal`, a CHECK on the `guide:` prefix | |
| B3 | Built | The goal step lists the four goals; a new screen `guidance-detail` shows the can / cannot lists and "Just guide me"; a tracked goal is added later with "Add a tracked goal" |
| B4 | Partly | Fixed: calendar, acads, `semester.courses_in` (all through `engine.term_profile`), chat tools (`LookupError` is a tool error), Home, Journey. Not done: Mastery's page, `proactive.run_for`'s calendar reminders |
| B5 | Built: `api/guidance.py`, `routes/guidance.py` (`/api/me/guidance`, `/catalogue`, `/goals/{id}`, `PUT`) | Course status comes from the record and the slots (open, closed, done, planned, backlog, other programme), without the full eligibility check |
| B6 | Built: a `guidance` label on acads course rows and elective options | Shown on the term's course cards, in the ranking dialog and in course details |
| B7 | Built differently | Not proposed on choosing. The Goal page and `get_guidance` offer the exam pauses; the student asks for a card. Only VERIFIED dates, and only when there is a roadmap to pause |
| B8 | Built | Setting the guided goal is direct (`PUT /api/me/guidance`), not a `change_goal` card: it changes no roadmap. Removing the only goal is refused (409) |
| B9 | Built: the SYSTEM prompt rules, plus `get_guidance`'s instruction text | |
| B10, B11 | Not built | |

### Frontend

F1 (onboarding), F2 (`pages/goal`, at `/goal` and `/goal?preview=<id>`), F3 (Home's `GuidedHome`, Journey's link) and
F4 (Profile's "Guided goal" row, linking to the Goal page for change and remove) are built. "Add a tracked goal"
opens `/onboarding?screen=goals`, whose finish builds the first roadmap.

### Tests

- `apps/api/tests/test_guidance.py`: the files load, every link and date has a `sources.csv` row, only VERIFIED
  dates become pauses, and the loader refuses seven kinds of broken file (A1 without the link check).
- `apps/api/tests/test_guidance_api.py` on the test DB: onboarding with UPSC alone builds no roadmap; the Goal page's
  data; calendar and acads without a roadmap goal; the only goal can be swapped but not removed; the buddy's tools;
  pauses beside a roadmap (A2, A6 as built).
- A Playwright pass on the test DB went through the goal step, "Just guide me", the Goal page, Home, Semester,
  Profile and Journey with no page errors.
- Not done: A3–A5 (chat with a recorded reply), A7 (tracked overlap with real evidence) and A8 (reset).

### Known gaps

- Profile's learning preferences show raw ids for a student with no domain (they are named per domain).
- Mastery and the proactive calendar reminders still assume a roadmap goal.

