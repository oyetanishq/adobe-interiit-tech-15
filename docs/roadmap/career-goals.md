# Career goals: pick a goal, add tracks as add-ons

Built on 5 Dec 2026 (see "What was built" at the end). It builds on `docs/roadmap/domain-roadmaps.md` (domains and
tracks) and `docs/roadmap/shared-skills.md` (the shared `core/` folder). The goals and tracks are drafts for review.

## What we want

1. In onboarding the student picks a **goal** such as *Data scientist*, *Backend developer* or *Reaction
   engineer*, not a list of tracks. A goal is what students recognise. They don't need to know that "Data
   scientist" means statistics, classical ML, SQL and experiments.
2. Each goal says **which topics it needs, how much each matters (importance), and how deep to go (level)**.
3. The tracks we have today (Classical ML, Deep learning, NLP, ...) stay. They become **add-ons** on My Journey:
   "I'm on Data scientist, and I also want NLP."
4. When a student adds a track, we ask **how deep**: *Basics*, *Working* or *Full*. Each choice shows its hours.
5. The **seed students** move to goals, so the demo shows the new flow.

## What we have today

**Onboarding** (`apps/web/src/pages/onboarding/direction.tsx`):

| Screen | What it asks |
|---|---|
| `goals` | Pick a domain: SDE, AI-ML, CBF or Chemical (one card per domain, from `goals_catalogue()`) |
| `domain-detail` | Pick tracks. Foundations is always ticked, and the rest are toggles |
| `career-compare` | Compare two domains side by side |

**The goal id is the whole state** (`apps/api/src/api/roadmap/tracks.py`). For example:

```
aiml:foundations+nlp;add=<topic>,<topic>;drop=<topic>
```

It is stored in `learner_settings.goal_variant_id`. `kb.variants[goal_id]` builds a `Variant` from it on first
use (`VariantMap`), so the roadmap, mastery, the diagnostic, replan and verify all read it without knowing about
tracks. Changing tracks makes a new id, and the change goes through the usual preview card
(`domain_goal.edit`, `routes/tracks.py`, and the Buddy tools `add_track`/`remove_track`).

**Importance** works per target: `tracks.json` marks a target SHOULD or COULD, and anything unmarked is MUST.
`NECESSITY` (`MUST 100, SHOULD 64, COULD 36`) turns that into a weight, and the weight decides what compress cuts.

**Level exists but can't be chosen.** `build_variant` sets every topic's required level to the topic's own level,
so picking a track always means every module of every target.

### What "level" really means in the data (this shapes the design)

In all four domains, **every module of a topic has the same level as the topic**:

| Domain | Topics | Topics whose modules have more than one level |
|---|---|---|
| aiml | 82 | 0 |
| sde | 79 | 0 |
| cbf | 79 | 0 |
| chemical | 98 | 0 |

So `level` is a **difficulty tier of the whole topic** (1 = intro, 4 = advanced). It is not a depth inside a
topic. A level can only include or leave out **whole topics**. "NLP up to level 2" means "the NLP topics of tier
1 and 2, and not the tier-3 ones". It does not mean "the first half of each NLP topic". Mastery reads the same
number as the bar a student has to show (`mastery.py`, `required_level`). A required level below a topic's tier
removes the topic, because it has no module at that level (`needed_topics`).

That is enough for this plan, and it needs no data change. Depth inside a topic would mean giving modules their own
levels inside each topic. That is listed under Later.

## The source: `adobe-final-boss/goals-to-modules/output/<domain>/`

The skill-graph project already wrote goals for every domain: **18 goals** with evidence from real job
descriptions and syllabi.

| File | What it is |
|---|---|
| `goals.csv` | `goal_id`, `label`, `objective`: one line per goal |
| `goal_skills.csv` | one line per (goal, skill): `kind`, `priority`, `source`, `evidence` |

The `goal_skills.csv` columns:

| Column | Values | Meaning |
|---|---|---|
| `kind` | `target` | the goal asks for this skill itself |
| | `prerequisite` | the skill is only there because a target needs it first (`source` = `graph (must-precede closure)`) |
| `priority` | `must` / `should` / `nice` | how necessary a target is. `prerequisite` on prerequisite rows |
| `source` | URL | the job posting, syllabus or course page the target comes from |
| `evidence` | sentence | why the goal needs it, in plain words |

**What we checked against our KB** (`data/knowledge_base/domains`, loaded with `load_kb`):

- **Every skill id maps to a topic.** It is `<domain>_<area>.<skill>` in our ids, or a `core/` topic through
  `core/aliases.csv` (1 in AI-ML and 6 in SDE: the Python basics). No skill is left unmapped.
- **Our prerequisite links already produce every `prerequisite` row.** For all 18 goals, following our hard links
  back from the targets gives every skill the source lists as a prerequisite. At most one topic per goal is extra.
  So we **import only the targets** and let the engine pull prerequisites in, as it does for tracks today.
- **Level is not in the source.** Imported goals take each topic at its own tier (decision 3 below).

## The idea in one picture

```
goals.json (per domain)                 student's goal id                     roadmap
-----------------------                 -----------------                     -------
data_scientist:                         aiml:@data_scientist                  goal topics first (stage 0),
  topics + importance + why      ──►      + nlp@1  (add-on, Basics)    ──►    then NLP basics (stage 1),
  suggested add-on tracks                 ;add=… ;drop=…                      everything they need first
                                                                              pulled in, as today
```

A goal is compiled into the same `Variant` a track id becomes today. Everything downstream stays as it is.

## Decisions (recommended)

### 1. `data/knowledge_base/domains/<domain>/goals.json`: one file per domain, next to `tracks.json`

It is **generated** from the source by a script (phase 1), then edited by hand where needed, as `tracks.json` was.

```json
{
  "domain": "aiml",
  "status": "draft, 2026-12-04: from goals-to-modules, for review",
  "goals": [
    {
      "goal_id": "data_scientist",
      "name": "Data scientist",
      "description": "Prepare data, analyze experiments, build predictive models and communicate the results.",
      "tracks": ["foundations"],
      "skills": [
        { "skill_id": "aiml_classical_ml", "importance": "SHOULD", "level": 2 }
      ],
      "topics": {
        "aiml_math_statistics.statistics_inference": {
          "importance": "MUST",
          "why": "SSC/N8103 PC10 and PC11 assess drawing inferences and forming hypotheses. This skill teaches the estimation and testing used in that work.",
          "source": "https://www.nqr.gov.in/qualification/file/SSC%20Q8104_Data%20Scientist_V4%20Final.pdf#page=19"
        },
        "core_data.sql_querying": {
          "importance": "MUST",
          "why": "O*NET 15-2051.00 employer-based technology data lists SQL in 51% of unique U.S. postings linked to the occupation during 2025.",
          "source": "https://www.onetonline.org/link/hot_tech/15-2051.00"
        },
        "aiml_classical_ml.ab_testing": {
          "importance": "MUST",
          "why": "Course 3, The Power of Statistics, lists A/B testing and teaches drawing conclusions from hypothesis tests.",
          "source": "https://www.coursera.org/professional-certificates/google-advanced-data-analytics"
        },
        "aiml_classical_ml.time_series_forecasting": {
          "importance": "COULD",
          "why": "The practitioner-level applied maths and statistics competency includes time-series analysis for prediction. It supports a forecasting specialization.",
          "source": "https://understand-digital-data-roles-skills.service.gov.uk/skills/#applied-maths-statistics-and-scientific-practices"
        }
      },
      "exclude": ["aiml_classical_ml.glm_generative_classifiers"],
      "suggested_tracks": ["career", "probabilistic", "deep_learning"]
    }
  ]
}
```

This example uses every field, so it is a hand-edited goal rather than a plain import. The import alone writes
only `topics` and `suggested_tracks`. The goal gets its topics from four places:

| Field | What it brings in, with this example |
|---|---|
| `tracks: ["foundations"]` | The 12 Foundations targets (linear algebra, calculus, probability, statistics, Python, NumPy, pandas, data visualisation, ML fundamentals, linear and logistic regression, model evaluation). Each keeps its importance from `tracks.json`: MUST, except data visualisation at SHOULD |
| `skills: aiml_classical_ml, SHOULD, level 2` | Every Classical ML topic of tier 1 or 2: gradient descent, regularisation, GLMs and generative classifiers, decision trees and ensembles, clustering, PCA and A/B testing, all at SHOULD. Tier-3 topics (SVMs, time series) stay out |
| `topics` | Single topics, each with the evidence for it. `statistics_inference` is already MUST through Foundations, so the entry only adds its `why`. `sql_querying` is a `core/` topic no other field brings in. `ab_testing` **overrides** the SHOULD from `skills` to MUST. `time_series_forecasting` (tier 3, so not in `skills`) comes in at COULD |
| `exclude` | Takes GLMs and generative classifiers out again. `skills` brought it in, and no other topic in the goal needs it first. Excluding a topic that another goal topic needs is refused at load time, in the same way `drop=` is refused today |

When a topic comes in through more than one field, `topics` wins. Otherwise it takes the highest importance. Then
the engine adds every topic these need first, through the hard prerequisite links (here: multivariable calculus
for gradient descent, and probability distributions). Those take the necessity of the topics that need them.

| Field | Meaning | Default |
|---|---|---|
| `goal_id`, `name`, `description` | from `goals.csv` (`goal_id`, `label`, `objective`). The id is unique in the domain and never a track id | required |
| `topics` | **the main field.** One entry per `target` row: `importance` (`must` → MUST, `should` → SHOULD, `nice` → COULD), plus `why` (evidence) and `source` (URL), shown in "Why is this in my plan?" | `{}` |
| `topics.<id>.level` | optional required level, 1 to the topic's tier. Until modules have levels inside a topic, the loader accepts only the topic's own tier, so in practice it is left out | topic's tier |
| `tracks` | tracks the goal builds on, taken in full with their own importance. For hand-written goals | `[]` |
| `skills[]` | `{skill_id, importance, level}`: every topic of the skill whose tier is `<= level`. A quick way to hand-write a broad goal ("statistics up to tier 3"). Same idea as the old fixed goals' `GoalSkill` | `[]` |
| `exclude` | topics a `skills` or `tracks` entry brings in that this goal doesn't want | `[]` |
| `suggested_tracks` | add-ons shown first on My Journey. Generated (decision 7), then edited | generated |

`prerequisite` rows are **not** copied. Our closure recomputes them, and the import report (phase 1) lists any
difference.

**Is the always-on Foundations track still always on?** Not when a goal is set. The imported goals are complete
on their own: their targets plus the closure. Foundations becomes an add-on like any other, labelled with how much
of it the goal already covers (see the table below, column *Foundations*). "Just the basics" (decision 6) is still
Foundations alone.

### 2. The goal id gains a goal part and a depth per track

```
aiml:@data_scientist+nlp@1+vision;add=<topic>;drop=<topic>
     └─ goal ───────┘ └ add-on, Basics ┘ └ add-on, Full (no @) ┘
```

- `@<goal_id>` comes first and is optional. **Old ids without it keep working** and mean what they mean today
  (always-on track + tracks). So no saved goal breaks, and there is **no database migration**.
- `<track>@<depth>` gives an add-on's depth. No `@` means Full, which is what every track means today. When two
  depths give the same topics, the id uses the shallower one, and a depth that gives the same topics as Full is
  written without `@`. For AI-ML NLP (tiers 2, 2, 3, 3), `nlp@2` is written `nlp`.
- `make_id` keeps one canonical form: goal first, then add-ons in the order they were added, then `add`/`drop`
  sorted. An add-on the goal already covers in full is left out of the id.
- `@` appears in no skill, topic, track or goal id today. The loader checks that this stays true.

### 3. Depth for an add-on: *Basics*, *Working*, *Full*, relative to the track

Topic tiers differ a lot between tracks. Security in SDE is all tier 3, and Foundations is mostly tier 1. So
depth is counted **from the track's own lowest tier**, which means it is never empty:

| Depth | Targets kept | Example: AI-ML NLP (tiers 2, 2, 3, 3) | Example: AI-ML RL (tiers 3, 3, 4) |
|---|---|---|---|
| 1 · Basics | lowest tier of the track | the two tier-2 topics | the two tier-3 topics |
| 2 · Working | lowest tier + 1 | all four | all three |
| 3 · Full | every target | all four | all three |

When two depths give the same topics, the UI shows one option ("Basics covers the whole track"). Each option
shows the **hours it adds on top of the goal**, using the same "own topics" sum `domain_goal.summary` computes
today. Prerequisites are still pulled in through the hard links.

A goal itself has no depth. Its topics, with their importance, already say how far it goes. The
importance-weighted cut in compress shortens SHOULD and COULD topics when time is short.

### 4. Importance when a goal and add-ons are combined

| Topic is in the plan because ... | Necessity |
|---|---|
| the goal names it | the importance the goal gives it |
| an add-on names it | the track's importance for it, **capped at SHOULD** |
| the student added it by hand (`add=`) | MUST, as today |
| something else needs it first | the highest necessity among the topics that need it, as today |
| several of the above | the highest |

Capping add-ons at SHOULD is the one real change in behaviour. When time runs short, the goal the student
signed up for is protected, and the add-on is shortened first. The preview card says so ("If time gets short,
NLP is trimmed before your Data scientist topics").

### 5. Order: the goal first, then add-ons in the order they were added

`stages` works as it does today: the goal's topics are stage 0, each add-on is stage 1, 2, ... and single added
topics come last. A topic keeps the earliest stage that needs it.

### 6. Onboarding asks for the goal and leaves the tracks for My Journey

| Screen | Today | After |
|---|---|---|
| `goals` | pick a domain | pick a domain (4 cards, unchanged) |
| `domain-detail` | pick tracks | **pick a goal**: the domain's goals as cards (name, objective, hours), plus **"Just the basics"** (`<domain>:foundations`, today's base goal) for students who don't know yet |
| `career-compare` | two domains | **two goals of the same domain**: shared topics, what only one of them has, and the hours of each |

Tracks are **not** shown in onboarding any more. One sentence on the goal screen says: "You can add areas like NLP
or Vision later, from My Journey." The screen keeps its id, `domain-detail` (changed while building: a new id would
have needed a fallback for students part-way through onboarding, and the route name is never shown).

### 7. My Journey: the Tracks panel becomes "Your goal + add-ons"

`TracksPanel` (`apps/web/src/pages/journey/tracks.tsx`) keeps its shape:

- **Header**: the goal's name and hours ("Data scientist · about 160 h"), with a "Change goal" link that opens
  the goal picker as a preview card.
- **Suggested add-ons** first, then the other tracks. The import script generates `suggested_tracks` as **the
  three tracks the goal covers most without covering them fully**, and leaves out tracks it covers fully. We then
  edit them where the result is wrong for the goal (the table below marks those).
- Each track shows one of: **Covered by your goal**, **Partly covered (+12 h)**, or **+40 h**.
- **Add** opens a small depth choice (Basics / Working / Full, each with its hours). Picking one opens the usual
  preview card, and nothing changes until "Apply change".
- An add-on that is already on shows its depth, with "Go deeper" and "Remove".
- Each goal topic's detail shows its `why` and a link to its `source`.

Buddy: `add_track` gets an optional `depth` (`basics` | `working` | `full`, default `full`). A new
`list_goals` tool lists the domain's goals, and the existing goal-change proposal switches to a goal.
`list_tracks` also returns the goal and which tracks it covers.

### 8. Switching goal keeps the add-ons

Moving from Data scientist to ML engineer in the same domain keeps the add-ons and the `add`/`drop` topics, as
switching keeps tracks today (commit 48762db). Add-ons the new goal already covers in full drop out of the id.
Switching domain starts clean.

## Goal variants

These are the 18 goals from `goals-to-modules`, measured against our KB on 4 Dec 2026, plus "Just the basics" in
every domain. **Hours** is every module of the targets and of what they need first. **MUST floor** is the same for
the MUST targets only: compress can't go below it. **Foundations** is how many of the Foundations track's topics
(with what they need) the goal already includes.

### AI-ML (Foundations alone: 14 topics, 112 h)

| Goal | Targets (M/S/C) | Hours | MUST floor | Foundations | Covers in full | Suggested add-ons |
|---|---|---|---|---|---|---|
| `data_scientist` · Data scientist | 17 (8/8/1) | 160 | 110 | 13/14 | Data science | Classical ML (78%), Career (78%), Probabilistic (67%) |
| `ml_engineer` · Applied ML engineer | 11 (6/5/0) | 166 | 88 | 9/14 | MLOps | Deep learning (78%), Career (78%), Classical ML (67%) |
| `llm_engineer` · GenAI and LLM application engineer | 10 (4/5/1) | 144 | 46 | 6/14 | LLM apps | NLP (93%), Deep learning (78%), MLOps (71%) |
| `computer_vision_engineer` · Computer vision engineer | 9 (5/4/0) | 171 | 157 | 8/14 | Vision | Deep learning (94%), NLP (80%), Classical ML (56%) |
| `research_ms` · AI/ML research preparation | 9 (3/4/2) | 165 | 78 | 7/14 | RL | NLP (80%), Deep learning (67%), Probabilistic (67%) |

### SDE (Foundations alone: 14 topics, 48 h)

| Goal | Targets (M/S/C) | Hours | MUST floor | Foundations | Covers in full | Suggested add-ons |
|---|---|---|---|---|---|---|
| `backend_developer` · Backend developer | 20 (5/14/1) | 164 | 109 | 7/14 | Backend, System design | Full stack (57%), Systems (50%), Security (44%) |
| `full_stack_web_developer` · Full-stack web developer | 18 (7/9/2) | 208 | 164 | 6/14 | Frontend, Full stack | Backend (88%), System design (75%), Security (44%) |
| `dsa_interview_prep` · DSA and coding interview prep | 17 (10/7/0) | 147 | 39 | 8/14 | DSA | **edit**: every other track is 0% covered, so the rule gives nothing. Suggest System design, C++, Backend |
| `systems_os_engineer` · Systems and OS engineer | 20 (8/12/0) | 151 | 27 | 5/14 | Systems | C++ (50%), Backend (38%), Parallel (29%) |
| `defensive_security_foundations` · Defensive security foundations | 19 (4/14/1) | 192 | 72 | 6/14 | none | **edit**: Security first (56%: the goal names only `cryptography` of its four targets), then Systems (62%), Backend (75%) |

### CBF (Foundations alone: 9 topics, 31 h)

| Goal | Targets (M/S/C) | Hours | MUST floor | Foundations | Covers in full | Suggested add-ons |
|---|---|---|---|---|---|---|
| `management_consulting` · Management consulting | 20 (4/15/1) | 43 | 9 | 4/9 | Strategy | People (50%), Corporate finance (44%), Ethics (33%) |
| `corporate_finance_analyst` · Corporate finance analyst | 20 (8/10/2) | 109 | 79 | 6/9 | Corporate finance | Accounting (67%), Investments (44%), Managerial accounting (29%) |
| `investment_markets_analyst` · Investment and markets analyst | 20 (8/12/0) | 128 | 32 | 6/9 | Investments | Corporate finance (56%), Accounting (44%), Ethics (33%) |
| `fpa_management_accounting` · FP&A and management accounting | 21 (7/13/1) | 41 | 14 | 5/9 | Managerial accounting | Corporate finance (78%), Accounting (67%), Investments (22%) |
| `marketing_growth` · Marketing and growth | 20 (8/11/1) | 79 | 58 | 3/9 | Marketing | Ethics (67%), Strategy (33%), Managerial accounting (29%) |

### Chemical (Foundations alone: 17 topics, 213 h)

| Goal | Targets (M/S/C) | Hours | MUST floor | Foundations | Covers in full | Suggested add-ons |
|---|---|---|---|---|---|---|
| `chemical_engineering_core` · Chemical engineering core / GATE CH | 25 (13/12/0) | 278 | 215 | 14/17 | Control | Transfer (88%), Separations (60%), Design (50%) |
| `process_design_engineer` · Process design engineer | 15 (6/9/0) | 331 | 123 | 12/17 | none | Transfer (88%), Design (83%), Separations (70%) |
| `reaction_engineer` · Reaction engineer | 17 (7/9/1) | 125 | 48 | 7/17 | Reactions | Transfer (62%), Control (50%), Simulation (50%) |

**What to look at in review (phase 0):**

- **Small CBF goals.** Management consulting is 43 h, with a MUST floor of 9 h. FP&A is 41 h. CBF modules are
  short (49 of 79 topics have one module), so these goals finish in a few weeks. That may be right. If not, add
  Foundations or a track to the goal's `tracks`.
- **Low MUST floors** (Systems and OS 27 h, consulting 9 h, FP&A 14 h): most of these goals is SHOULD, so a tight
  date cuts most of it. Check whether some SHOULD targets are really MUST.
- **Big Chemical goals.** Process design is 331 h, more than the 278 h GATE goal. Its closure pulls in a lot of
  transfer and separations.
- **Chemical has 3 goals**, and the others have 5. Candidates from the tracks: process control, CFD and
  simulation, environmental.
- **Security goal vs Security track**: see the SDE row above.

## Seed students

The 20 seed students (`data/seed/public/learner_settings.csv`) all have track ids today. Goal ids appear in only
two seed files: `learner_settings.csv` (`goal_variant_id`) and `plans.csv` (`variant_id` inside each saved plan).
No event, chat, note or circle row names one.

Each student moves to the goal closest to what they picked, with their extra tracks as add-ons. Four keep their
old id: three on purpose, so the demo and the tests keep a student on each old path, and one because no goal fits.
**Adds** is what the add-on brings on top of the goal (measured 4 Dec 2026).

| # | Student | Today | After | Goal h | Add-on adds | Why |
|---|---|---|---|---|---|---|
| 1 | Nikhil Kulkarni | `aiml:foundations+classical_ml` | `aiml:@data_scientist` | 160 | | covers Classical ML at 78%, and Data science in full |
| 2 | Tanvi Deshpande | `sde:foundations+dsa` | `sde:@dsa_interview_prep` | 147 | | the same intent |
| 3 | Arnav Chopra | `sde:foundations+dsa` | `sde:@dsa_interview_prep+system_design@1` | 147 | 2 h (Full: 15 h) | a goal with a **Basics** add-on |
| 4 | Riya Malhotra | `sde:foundations+full_stack` | `sde:@full_stack_web_developer` | 208 | | the same intent |
| 5 | Kunal Bhatt | `sde:foundations+dsa+backend` | `sde:@backend_developer+dsa` | 164 | 117 h | a goal with a **Full** add-on |
| 6 | Ayesha Siddiqui | `chemical:foundations+transfer` | `chemical:@chemical_engineering_core` | 278 | | GATE CH covers Transfer at 88% |
| 7 | Lavanya Subramanian | `aiml:foundations+llm_apps+nlp` | `aiml:@llm_engineer` | 144 | | covers LLM apps in full and NLP at 93%. NLP as an add-on would add 3 h |
| 8 | Harsh Agarwal | `cbf:foundations+corporate_finance+investments` | `cbf:@corporate_finance_analyst+investments` | 109 | 10 h | the same two areas |
| 9 | Meghna Chatterjee | `aiml:foundations+deep_learning` | `aiml:@research_ms+deep_learning` | 165 | 88 h | research, with all of deep learning |
| 10 | Dev Menon | `aiml:foundations+data_science` | `aiml:@data_scientist+nlp@1` | 160 | 7 h (Full: 76 h) | same goal as #1, with a different add-on |
| 11 | Fatima Sheikh | `aiml:foundations+nlp` | **unchanged** | | | keeps an old track id (backward compatibility) |
| 12 | Kavya Reddy | `chemical:foundations+design+simulation` | `chemical:@process_design_engineer+simulation` | 331 | 8 h | Process design, plus Simulation |
| 13 | Siddharth Joshi | `sde:foundations+backend` | `sde:@backend_developer` | 164 | | the same intent |
| 14 | Nandini Ghosh | `cbf:foundations+strategy` | `cbf:@management_consulting` | 43 | | covers Strategy in full |
| 15 | Sneha Pillai | `aiml:foundations+vision` | `aiml:@computer_vision_engineer` | 171 | | the same intent |
| 16 | Pranav Shetty | `chemical:foundations+reactions+computing` | `chemical:@reaction_engineer+computing@2` | 125 | 19 h (Full: 25 h) | Reactions in full, plus Computing at **Working** |
| 17 | Aditya Verma | `sde:foundations+frontend` | **unchanged** | | | keeps an old track id. No goal is frontend-only |
| 18 | Pooja Nambiar | `chemical:foundations+environment` | **unchanged** | | | no environmental goal yet. Process design + Environment would be about 427 h (open question 5) |
| 19 | Yash Tiwari | `aiml:foundations+classical_ml` | `aiml:@ml_engineer` | 166 | | an AI-ML goal no one else has |
| 20 | Rahul Mishra | `cbf:foundations+personal_finance` | **unchanged** | | | "Just the basics" plus one track: the student who doesn't know their goal yet |

That puts 13 of the 18 goals on at least one student. Five have none: Investment and markets, FP&A, Marketing and
growth, Systems and OS, and Defensive security.

**How the seed changes** (phase 7). The checks matter because the seed's history has to stay consistent:

1. A script `apps/api/scripts/seed_goals.py` holds the table above. It writes `goal_variant_id` in
   `learner_settings.csv` through `make_id`, so every id is canonical, and fails if any id is not in
   `kb.variants`. It also fails when an add-on drops out of the id because the goal already covers it.
2. A saved plan names its goal, and nothing rebuilds a plan whose goal changed. So for each changed student the
   script loads the seed into a scratch database (`uv run python -m api.seed --reset`), calls
   `engine.rebuild_and_save(db, uid, "Goal set to <name>")`, and writes the new rows back to `plans.csv` in the
   seed's COPY format. Earlier versions stay, so the plan history shows the switch. Build on `SEED_AS_OF`
   (`apps/api/src/api/seed.py`): set `APP_TODAY` to it, or move `SEED_AS_OF` to the day of the change.
3. Check that finished work still counts. Every module a student finished stays finished. A module that is no
   longer in the goal shows under "done" and not on the roadmap; nothing is lost. List any student who would lose
   more than a few planned modules, and pick a closer goal or add-on for them.
4. Check that each new plan still fits before the student's hard date. Process design (331 h, Kavya) is the
   largest. When one doesn't fit, choose a smaller add-on, or leave it showing the fit options if one student in
   that state is useful for the demo.
5. `verify` passes on every seed student's new plan. Home, My Journey and the Tracks panel load for each.

## Build phases

| # | What | Done when |
|---|---|---|
| 0 | **You decide** the open questions, review the goal tables above, and fix the rows marked **edit** | Goal lists agreed per domain |
| 1 | **Import script** `apps/api/scripts/goals_to_seed.py`: reads `goals.csv` + `goal_skills.csv` per domain, maps skill ids to topic ids (domain prefix, else `core/aliases.csv`), and writes `goals.json`: `target` rows to `topics` with importance, `why` and `source`. It generates `suggested_tracks`. It prints a report next to the current `report.md`: hours, MUST floor and Foundations coverage per goal, track coverage, and prerequisite rows that differ from our closure | All 18 goals written. Report matches the tables above. Re-running gives the same files |
| 2 | **Loader** (`roadmap/kb.py`): read `goals.json` into a `Goal` dataclass on `Domain.goals`. Validate: ids unique and not track ids; every topic, skill and track exists in the domain (or `core/`); importance is MUST/SHOULD/COULD; `level` is 1 to the topic's tier; `exclude` only names topics the goal would bring in; no `@` in any id | KB loads. A bad `goals.json` fails with a named error (`BAD_GOALS`), as `BAD_TRACKS` does |
| 3 | **Goal id + variant** (`roadmap/tracks.py`): `parse`/`make_id` learn `@goal` and `track@depth`. `targets()`, `build_variant` and `closure` compile goal + add-ons into one `Variant`, with the necessity rules in decision 4 and the stages in decision 5. `install()` lists one variant per goal, plus Just the basics | Tests: old ids give the same variant as before (same topics, necessity and stages); each goal alone; goal + add-on at each depth; an add-on the goal covers drops out of the id; add-on necessity capped at SHOULD; prerequisites of a MUST goal topic stay MUST; switching goal keeps add-ons; `verify` passes on every goal |
| 4 | **API**: `goals_catalogue()` returns one entry per goal, grouped by domain, with hours and `suggested_tracks`. `domain_goal.summary` returns the goal and, per track, covered / partly / hours per depth. `domain_goal.edit` takes `depth`, and gains `set_goal`. `routes/tracks.py` preview passes `depth` through. Topic detail returns `why` and `source` | API tests for the summary and every edit, including the refusals ("already covered by your goal") |
| 5 | **Onboarding UI**: `domain-detail` becomes the goal picker, and `career-compare` compares two goals. Update `flow.ts` (`SCREENS`, `PERCENT`, `PHASE`, Back) and the API's `SCREENS` | A new student gets a Data scientist roadmap in under 2 min. Clicked through at 1440×900 and on mobile |
| 6 | **My Journey + Buddy**: header with goal and "Change goal", suggested add-ons, coverage labels, the depth choice, "Go deeper", the "why" on topics. `add_track(depth)`, `list_goals`, and `list_tracks` with coverage | Adding NLP at Basics shows the right hours, previews, applies, and new islands appear. Saying "add basic NLP" in chat gives the same card |
| 7 | **Seed students** (section above): `seed_goals.py`, new plan versions, checks | 16 students on goals, 4 on old ids. `uv run python -m api.seed --reset` loads, `verify` passes for all 20, and Home and My Journey load for each |
| 8 | **Docs**: `docs/roadmap/domain-roadmaps.md` (Goal variants section), `apps/api/src/api/roadmap/README.md` (the Goals row of its data table), and the how-it-works pages | Docs describe what is built |

Order: 0 and 1 together (the report feeds the review), then 2 → 3 → 4. Then 5, 6 and 7 can run in parallel,
and 8 comes last.

## What does not change

- `learner_settings.goal_variant_id` stays one string, so there is **no migration**.
- `Variant`, `build_plan`, compress, replan, verify, mastery and the diagnostic read the variant as they do now.
- `tracks.json` keeps its shape. Tracks get no `level` field: depth is chosen by the student, not written in
  the file.
- Old goal ids keep working and mean exactly what they mean today.

## Open questions

1. **Can a student make an add-on a must?** Recommended: not in the first version. The cap at SHOULD protects the
   goal, and "Go deeper" or a goal switch covers most needs.
2. **Should goals include Foundations?** Recommended: no for the imported goals, which are complete through their
   closure. Foundations shows as an add-on with its coverage. Revisit for the small CBF goals.
3. **Should "Just the basics" stay visible** once goals exist? Recommended: yes, as the last card, for students
   who don't know their goal yet. The buddy can suggest a goal after the first weeks.
4. **Goals across domains** (for example an ML placement goal that also needs DSA from SDE)? Recommended: only
   through `core/` shared topics, as today. A goal never names another domain's topics.
5. **More goals**: an SDE placement goal (DSA + core CS + one stack), and two more Chemical goals (environmental,
   process control)? Recommended: write them by hand in `goals.json` with `tracks` and `skills` after the import,
   marked as not from the source. An environmental goal would also give Pooja (#18) one.

## Later

- **Depth inside a topic.** Give modules their own levels inside each topic (core / applied / advanced) so a goal
  can ask for "linear algebra, core only". This is a data job across about 1,450 modules. The engine already
  handles it, because `build.py` includes a module only when `module.level <= required level`.
- **Goals linked to opportunities**: show internships and roles that match the student's goal.
- **Evidence in the UI**: the `source` links come from job postings and syllabi. A "where this comes from" view
  per goal would show students why the plan asks for each topic.

## What was built (5 Dec 2026)

| Part | Where |
|---|---|
| Import from goals-to-modules, with a report per domain | `apps/api/scripts/goals_to_seed.py` → `data/knowledge_base/domains/<d>/goals.json`, `goals_report.md` |
| Hand edits on top of the source (names, two suggestion lists) | `apps/api/scripts/domain_goals/<d>.json` |
| Loading and checking goals.json (`BAD_GOALS`) | `apps/api/src/api/roadmap/kb.py` (`Goal`, `GoalTopic`, `_check_goals`) |
| Goal ids with `@goal` and `track@depth`, depths, the goal compiled into one variant | `apps/api/src/api/roadmap/tracks.py` (`spec`, `make_id`, `goal_targets`, `build_variant`) |
| The goal, coverage and hours per depth; add at a depth, go deeper, switch goal keeping add-ons | `apps/api/src/api/domain_goal.py` (`summary`, `edit`, `switch`) |
| `GET /api/me/tracks`, `POST /api/me/tracks/preview` with `depth` and `set_goal` | `apps/api/src/api/routes/tracks.py` |
| Buddy: `add_track` with `depth`, `list_goals` and `list_tracks` with goals, `change_goal` keeps add-ons | `apps/api/src/api/tools.py` |
| Goal cards for onboarding | `apps/api/src/api/routes/onboarding.py` (`_domain_fields`) |
| Onboarding: one card per domain, then the goal picker; compare two goals | `apps/web/src/pages/onboarding/direction.tsx` |
| My Journey "Goal & tracks": the goal, why its topics are there, change goal, suggested add-ons, coverage, the depth choice | `apps/web/src/pages/journey/tracks.tsx`, `apps/web/src/lib/tracks.ts` |
| Seed students on goals, with a new plan version each | `apps/api/scripts/seed_goals.py` → `data/seed/public/learner_settings.csv`, `plans.csv` |
| Tests | `apps/api/tests/test_career_goals.py` (engine), `test_career_goals_api.py` (through the app) |

**Rerun after editing a goal or the source:** `cd apps/api && uv run python scripts/goals_to_seed.py`, then
`uv run python scripts/seed_goals.py` to see whether a seed student's goal still builds. Commit and push `data/`
before a Cloud Run deploy.

**The seed, checked on 5 Dec 2026** (loaded into a scratch database, every latest plan checked with `verify`): the
16 students who moved all pass. Three of them don't fit before their target date: Kunal (#5, Backend developer +
all of DSA), Ayesha (#6, GATE CH, finishing one day inside the buffer) and Kavya (#12, Process design + Simulation).
Before, three others didn't fit (#12, #16, #19), so the demo still has students who see the fit options. The four
who kept their old ids (#11, #17, #18, #20) keep their old plans; `verify` flags modules in them that were finished
after the plan was saved, as it did before.

