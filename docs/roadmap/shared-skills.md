# Shared skills: one SQL, one Python, one statistics across all domains

Status: **built** (4 Dec 2026): phases 1–5 and the docs. The section **"What was built"** just below says
what exists, where, and where it differs from the plan. Sections 0–7 are the plan as written; read them for the
why.

This document is written for an engineer who is new to the project. It explains what is wrong today, why it
happened, the idea that fixes it, and the exact steps to build it. Read section 1 first. You can skip section 0
and come back to it when a word is unclear.

---

## What was built (4 Dec 2026)

### The two shared topics

| Shared topic | Link | What happened |
|---|---|---|
| `core_programming.python_basics` | merge + split | SDE's two beginner Python topics (`python_core_programming`, `python_builtin_data_types`; 20 modules, 20 h) became the shared chain, **keeping their module ids**. AI-ML's P4E topic was split: its first 15 modules (P4E courses 1–2, the basics, 37 h) became aliases of the SDE module at the same point, and their resources moved with them. AI-ML keeps P4E courses 3–5 (regex, web data, capstones; 12 modules) as `aiml_python_data.python_programming`, renamed "Python for the web and data projects", with Python basics as a hard prerequisite. |
| `core_data.sql_querying` | merge + split | AI-ML's Kaggle SQL topic became the shared one (same module ids). SDE's CS186 topic stays as "Database systems and internals" and now needs SQL querying first. SQLBolt, freeCodeCamp's relational-database course and CS50's SQL lecture moved from SDE to the shared topic. |

**Why the shorter Python chain:** keeping P4E would have grown SDE Foundations from 72 h to 117 h. With SDE's
chain, no roadmap grows except where it should:

| Goal | Topics / hours before | after |
|---|---|---|
| `aiml:foundations` | 13 / 140 h | 14 / 123 h (Python is no longer taught twice) |
| `sde:foundations` | 15 / 72 h | 14 / 72 h |
| `sde:foundations+backend` | 21 / 113 h | 21 / 120 h (SQL querying now comes before CS186 internals) |
| `chemical:foundations`, `cbf:foundations` | unchanged | unchanged |

Statistics, linear algebra, NumPy, plotting and calculus were **not merged**. Reading their modules showed
different courses at different depths (for example CBF's one-lecture "statistics for finance" against AI-ML's
Stat 110). They became **10 related pairs** instead (`core/related.csv`), which give a head start (below).

### Where everything is

| Part | File |
|---|---|
| Finding candidates (TF-IDF on names, descriptions, module titles; shared resource URLs and course names) | `apps/api/scripts/find_shared_topics.py` |
| The approved decisions, with a "why" for each (in git) | `apps/api/scripts/shared_topics/shared_topics.json` |
| Applying them to the seed: core folder, aliases, moved modules and resources, links, tracks, questions. Idempotent; the two converters run it after they rebuild | `apps/api/scripts/apply_shared_topics.py` (hooked into `skill_graph_to_seed.py` and `questions_to_seed.py`) |
| The shared folder (data, in `data/` like the rest of the seed) | `data/knowledge_base/domains/core/`: `domain.json` with `"shared": true`, skills, topics, modules, resources (with `from_domain`), `aliases.csv` (3 topics, 15 modules), `related.csv` |
| Loading: shared folder first, no tracks, not pickable; `kb.aliases`, `kb.resolve()`, `kb.related`, `kb.in_domain()`, `kb.shared_domains` | `apps/api/src/api/roadmap/kb.py` |
| Goal ids may add or drop shared topics; `tracks.upgrade()` rewrites an old goal id to its canonical new one | `roadmap/tracks.py`, `domain_goal.py` |
| Head start on related topics | `roadmap/state.py`, `roadmap/evidence.py` (basis `related`) |
| Stored rows moved to the new ids at startup, once per set of aliases | `apps/api/src/api/shared_topics.py`, migration `0038_shared_topics` (`shared_topic_runs`), called from `main.py` |
| Old ids in chat tool arguments | `chat.py: _current_ids` |
| Mastery lists the other goals' topics (shared ones once); circles use them | `mastery.py` (`other_goal_topics`), `circles.py`, web `pages/mastery/overview.tsx` |
| Circle matching on related topics | `circles.py: near, _close, match, pairs` (`they_know_close`), web `pages/circles/` |
| Pooled resources, the student's own domain first | `resources.py: for_module(..., domain)`, `domain_of` |
| Tests | `tests/test_shared_topics.py` (engine), `tests/test_shared_topics_db.py` (needs the test database) |

### Where it differs from the plan

1. **Ids are `<skill>.<name>`** (`core_data.sql_querying`), like every other topic, not `core.sql_querying`.
2. **Moved modules keep their ids.** Only their topic changes, so finished-module events and plans that name
   them need no rewrite. Only *dropped* modules get aliases.
3. **The head start is the existing "inferred" rule, not a higher starting estimate.** A related topic of a
   mastered one becomes *provisional* with basis `related`: its first module is skipped, and the first wrong answer
   ends it. Changing the prior would have meant knowing, at the first answer, what gets mastered later. The rule
   used is simpler, and it's already how a passed skill check treats earlier topics.
4. **No `concept` column.** Circles match through `related.csv` directly: an exact match scores 3, a related one 1.
5. **Stored rows move at startup, not in a one-off migration.** `api/shared_topics.apply` runs on every start
   and does nothing unless the alias set is new (its hash is in `shared_topic_runs`). So a new merge later needs
   no new migration, and `make reset` plus the demo seed work as before. There is **no `topic_id_before`
   column**: to undo, restore the seed from before `apply_shared_topics.py` and restore the database from a
   backup.
6. **Several goals already worked across domains** (`set_goals` accepts any goal id), so phase 4 was only the
   mastery view and circles. Planning each shared module once was already done by `roadmap/goals.py` (lanes).

### Still to do

- **Upload the new seed and restart the grader.** 84 questions moved to `data/knowledge_base/questions/core.jsonl` with
  new versions: run `make grader` locally and commit `data/` before the next deploy.
- **Question gaps the split showed:** SDE's "Database systems and internals" keeps only 3 items (all level 3);
  AI-ML's "Python for the web and data projects" has none at level 1; Python basics has no level-3 practical.
- **Near-duplicate questions** inside the shared topics (two "purpose of a primary key" MCQs and similar) are
  not removed yet; a person should pick which to keep.
- **More merges** when someone has reviewed them: Git and the command line, data structures, and, if the
  courses converge, statistics. Add them to `shared_topics.json` and run the apply script.
- **The SQL story plan** (`docs/assessment/sql-game/sql-story-questions.md`) now needs one case, for `core_data.sql_querying`.

---

## 0. Words used in this document

| Word | What it means here |
|---|---|
| **Domain** | One of the four big areas a student can pick: SDE, AI-ML, CBF (business & finance), Chemical. Each lives in `data/knowledge_base/domains/<domain>/`. |
| **Skill** | A group of topics inside a domain, such as "Python & data" (`aiml_python_data`). |
| **Topic** | One thing a student learns and is tested on, such as "SQL and databases" (`aiml_python_data.sql_databases`). **Mastery, questions and peer matching are all keyed by topic id.** |
| **Module** | One study step inside a topic, usually a lecture or course section. A roadmap is a list of modules spread over days. |
| **Track** | A named set of target topics in one domain (Foundations, Backend, …). A goal is a domain plus some tracks, stored as one id like `sde:foundations+backend`. |
| **Prerequisite** | "Learn A before B". The roadmap builder follows these links backwards to pull in what a target needs. |
| **Mastery** | Our estimate that the student knows a topic, worked out from their answers (`roadmap/evidence.py`). Mastered topics are skipped when a roadmap is built. |
| **Core topic** | *New.* A topic that belongs to no single domain because several domains need it, such as SQL querying. It lives in a new `core` folder. |
| **Alias** | *New.* An old topic or module id that now points at a new one, so old data still works. |

---

## 1. The problem

### 1.1 What a student sees

Each domain was built on its own, so each one has its own copy of common skills:

| Real-world skill | AI-ML has | SDE has | CBF has | Chemical has |
|---|---|---|---|---|
| SQL | `aiml_python_data.sql_databases` (Kaggle Learn) | `sde_systems_and_databases.databases_and_sql` (Berkeley CS186) | | |
| Python | `aiml_python_data.python_programming` | `sde_programming.python_core_programming`, `…python_builtin_data_types` | | `chemical_computing.python_programming` |
| Scientific Python | `aiml_python_data.numpy_scientific_python` | `sde_programming.scientific_python` | | |
| Probability & statistics | `aiml_math_statistics.probability_basics`, `…statistics_inference` | | `cbf_quantitative_methods.statistics_for_finance` | `chemical_data_science.statistics_regression` |
| Linear algebra | `aiml_math_statistics.linear_algebra_core` | | | `chemical_numerics.linear_algebra_numerical` |

To the code, these are **unrelated topics** with different ids, different modules, different resources and
different questions. That causes three problems.

**Problem 1: the student learns the same thing twice.**
A student on AI-ML masters SQL. They add an SDE goal, or switch to SDE. The SDE roadmap contains SDE's SQL
topic, and their AI-ML SQL mastery doesn't count for it, so they're asked to learn SQL again. The problem
statement asks for personalisation that skips what the student already knows, and this does the opposite.

> **This can happen today, not only in the future.** `set_goals` (strategy B15, `tools.py: _goals_overrides`)
> accepts *any* goal id as an "other goal", and `kb.variants` builds any domain's goal on demand
> (`roadmap/tracks.py: VariantMap`). So a student whose main goal is `aiml:foundations` can add
> `sde:foundations` as a second goal and get both SQL topics in one plan.

**Problem 2: peer matching misses obvious matches.**
Study Circles match people by skill items like `topic:aiml_python_data.sql_databases` (`api/circles.py`). An
AI-ML student strong in SQL and an SDE student stuck on SQL have different keys, so the circle never pairs them.

**Problem 3: double upkeep.**
Two question sets, two resource lists and two sets of practicals for the same skill. The SQL story plan
(`docs/assessment/sql-game/sql-story-questions.md`) already has to write two whole cases, one per copy.

### 1.2 Why it happened

The roadmaps were converted from four separate skill graphs, one per domain, each curated from different
courses (Kaggle for AI-ML SQL, CS186 for SDE SQL). The converter gave every id a domain prefix so two domains
could never clash (`roadmap/kb.py: _load_domains` raises `DUPLICATE_ID` otherwise). That was a sensible safety
rule, but it also means **nothing can be shared**. There is no "these two topics are the same" link anywhere.
The question bank was then generated per topic, so the copies spread into the questions too.

### 1.3 Not every copy is a true duplicate

This matters for the design. Some pairs are the **same** skill. Others **overlap** but each has its own part:

- AI-ML "SQL and databases" is *writing queries for analysis*: joins, grouping, window functions.
- SDE "Databases and SQL" is CS186: *how databases work inside* (indexes, query plans, transactions, storage),
  plus SQL.

Merging them into one topic would throw away CS186's internals. So the fix needs more than one kind of link.

---

## 2. The idea

**A skill that several domains need should exist once, and the domains should point to it.**

We add a fifth folder, `core`, for those shared topics. Domains keep only what is really theirs and link to
core through the prerequisite links we already have.

```mermaid
flowchart LR
  subgraph core["core (shared, nobody picks it)"]
    SQL["core_data.sql_querying"]
    PY["core_programming.python_basics"]
    PROB["core_math.probability"]
    STAT["core_math.statistics"]
    LA["core_math.linear_algebra"]
  end
  subgraph aiml["AI-ML"]
    ML["aiml ... feature engineering"]
    NP["aiml ... numpy"]
  end
  subgraph sde["SDE"]
    DBI["sde ... database internals"]
    OOP["sde ... python OOP"]
  end
  subgraph cbf["CBF"]
    FIN["cbf ... statistics for finance"]
  end
  SQL --> DBI
  SQL --> ML
  PY --> OOP
  PY --> NP
  PROB --> STAT
  STAT --> FIN
  STAT --> ML
```

An arrow means "learn this first", which is the prerequisite link the roadmap builder already follows. Because
`core_data.sql_querying` has **one id**, everything keyed by topic id now agrees across domains:

- **Mastery** is stored once, so it carries over to every domain.
- **Questions** live once.
- **Circles** compare the same key.

### 2.1 Three kinds of link between an old topic and the new layout

Every overlapping pair gets exactly one of these, decided by a person (section 4 explains how candidates are
found):

| Link | Meaning | What we do | Example |
|---|---|---|---|
| **merge** | The two topics teach the same thing. | Both old ids become **aliases** of one new core topic. Their modules, resources and questions move to it. | AI-ML "Python programming" + Chemical "Python programming" → `core_programming.python_basics` |
| **split** | They share a common base, but one domain adds more. | The shared part becomes a core topic. The domain keeps a smaller topic for its extra part, with the core topic as a **hard prerequisite**. | SDE "Databases and SQL" → `core_data.sql_querying` + `sde_…database_internals` |
| **related** | Similar, but neither covers the other. | Both stay. Mastering one gives a **head start** on the other (section 3.3), not a free pass. | SDE "Scientific Python" ↔ AI-ML "NumPy", if their modules turn out to differ a lot |

Anything that isn't one of these stays as it is. **Most topics will not change.** Only the fundamentals are
shared.

---

## 3. The design, part by part

### 3.1 The `core` folder

```
data/knowledge_base/domains/core/
  domain.json          {"domain": "core", "name": "Shared foundations", "shared": true}
  skills.csv           core_programming, core_data, core_math, core_tools
  topics.csv           core_data.sql_querying, core_programming.python_basics, core_math.probability, ...
  modules.csv          the modules moved from the merged topics (re-ordered, duplicates dropped)
  prerequisites.csv    links between core topics (python_basics -> numpy, probability -> statistics)
  resources.csv        resources pooled from every domain, each tagged with where it came from (3.6)
  aliases.csv          old_id, new_id, kind (topic|module), link (merge|split)
  related.csv          topic_a, topic_b   (the "related" pairs, both directions)
```

The source skill graphs live outside this repo (`docs/roadmap/domain-roadmaps.md`). The `core` folder is
**written by hand from the approved merge list**, then kept here. Re-running `skill_graph_to_seed.py` for a
domain must not bring the old copies back, so the script reads `aliases.csv` and leaves out any topic that is
now an alias.

**Code changes in `roadmap/kb.py`:**

1. `_load_domains` loads `core` first. A folder with `"shared": true` needs **no tracks** (today every domain
   must have exactly one always-on track) and is **not listed** as a domain a student can pick.
2. A domain's `prerequisites.csv` and `tracks.json` may name `core.*` topics. Validation already runs after all
   folders are loaded, so this mostly works today. Add a test that proves it.
3. `kb.topic_domain` maps core topics to `"core"`. Grep for every use of `topic_domain` and make sure each one
   accepts `"core"` (for example, anything that filters topics by "the student's domain" must also include
   core).
4. New `kb.resolve(id)` returns the new id for an alias, and the id itself otherwise. It's used wherever an
   id comes from **outside the current catalogue**: the database, an old plan, a proposal, a goal id's
   `add=`/`drop=` list, or a tool argument from the chat model.
5. The `DUPLICATE_ID` rule stays. Aliases are not topics, so they can't clash.

### 3.2 Moving old data to the new ids

Topic ids are stored in several places. A newbie mistake is to update the seed and forget the database. Here is
the full list to migrate (verify it with `grep -rn topic_id apps/api/src/api` before starting):

| Where | Column / field | How it moves |
|---|---|---|
| `attempts` | `topic_id` | SQL migration, using the alias map |
| `weekly_checks` | `topic_id` | SQL migration |
| `circle_skill_overrides` | `item` (`"topic:<id>"`) | SQL migration; if two rows collide after the rewrite, keep the newer one |
| `questions` | `topic_id`, `module_id` | **Not** by SQL: the seed files are re-tagged (3.5) and `api.questions.sync` rewrites the table at startup |
| `learner_settings` goal ids | the `add=` / `drop=` topic lists inside `sde:foundations;add=…` | migration rewrites the string; `tracks.parse` also calls `kb.resolve` for safety |
| `plans`, `proposals` (JSON) | module and topic ids inside the stored plan | **not rewritten**: old versions stay as history; the loader resolves ids through aliases; the current plan is rebuilt once after the migration |
| database seed (`data/seed/<schema>/<table>.csv`) | ids in the sample history (plans, events, answers, circle posts) | rewrite the CSVs with the new ids (the same rules as above), so `make reset` gives a clean demo |

```mermaid
flowchart TD
  A["aliases.csv (approved)"] --> B["migration 00xx_shared_topics"]
  B --> C["attempts / weekly_checks / circle_skill_overrides rewritten"]
  B --> D["learner_settings goal ids rewritten"]
  A --> E["retag_questions.py rewrites data/knowledge_base/questions/*.jsonl"]
  E --> F["api restart: questions.sync updates the questions table"]
  C --> G["replan every student once"]
  D --> G
  F --> G
  G --> H["mastery recomputed from answers (never copied)"]
```

**Mastery is never copied or added up by hand.** It is always worked out again from the student's answers
(`evidence.py`). After the migration, a student's AI-ML SQL answers simply carry the id `core_data.sql_querying`, and
the estimate comes out of the normal maths. If a student answered questions in *both* old copies, all those
answers now count for the one topic, in time order, which is exactly what we want.

The migration also needs a **downgrade**. Keep the old ids in a backup column (`topic_id_before`) for one
release, so the change can be undone.

### 3.3 Carrying mastery over (problem 1)

After the merge, the three cases work like this:

```mermaid
flowchart TD
  S["Student adds an SDE goal<br/>(or switches to SDE)"] --> B["build the roadmap's topic list<br/>(tracks + prerequisites)"]
  B --> T{"for each topic"}
  T -->|"core topic, already mastered"| SKIP["skipped: nothing to relearn"]
  T -->|"has a 'related' topic the student mastered"| HEAD["head start: higher starting estimate,<br/>first module skipped, a short check decides"]
  T -->|"anything else"| LEARN["planned normally"]
```

- **Merged and split topics need no new code.** The roadmap builder already skips mastered topics, and the
  topic now has one id.
- **Related topics get a head start, not a free pass.** We reuse two mechanisms that already exist:
  - the higher starting estimate a strong course grade gives (`P0_STRONG_GRADE = 0.45` instead of `P0 = 0.20`
    in `evidence.py`);
  - skipping the topic's first module (`state.skip_first`).

  The student still has to prove it through the normal check, so the rule stays algorithmic and
  evidence-based, as the doubt-session answers require. The head start only applies when the related topic is
  **mastered**, not merely "learning".

**Several goals across domains.** Today a goal id is one domain (`aiml:foundations+mlops`), and other goals
come in through `set_goals`. That already accepts another domain's goal, so we don't need a new goal format. We
need two things:

1. The plan builder takes the **union** of the topics from all goals, so a shared core topic appears once.
   Check `roadmap/goals.py` and `build.py` for any place that assumes every goal comes from the same domain.
2. The mastery page (`mastery.needed_topics`) should show topics from **all** the student's goals, not only
   the primary one. Otherwise, a core topic needed only by the second goal never shows its progress.

**Switching domain** is then just `change_goal` to the other domain's goal. The new roadmap is built, core
topics the student mastered are skipped, and history is kept, because answers are never deleted.

### 3.4 Peer matching in circles (problem 2)

- **Merged and split topics:** both students now have `topic:core_data.sql_querying`, so `c.match` sees a match.
  No code change is needed.
- **Related topics:** add a `concept` column to every `topics.csv` (for example `sql`, `python`,
  `statistics`). Circle matching first compares exact topic keys, as today. When nothing matches exactly, it
  compares concepts **with a lower weight**, so "strong in SDE Scientific Python" can still be offered to
  "stuck on AI-ML NumPy". Doubt routing uses the same rule.

### 3.5 One question set (problem 3)

1. **Re-tag** with a new script, `apps/api/scripts/retag_questions.py`. It rewrites `topic_id` and `module_id`
   in `data/knowledge_base/questions/*.jsonl` using `aliases.csv`, and gives each changed record a new hash and
   version, the same way `append_*.py` does. The grader refuses a version mismatch, so restart the grader
   afterwards (`make grader`).
2. **Remove near-duplicates.** Both copies of a skill have questions like "purpose of a primary key". The
   script lists pairs inside each new topic whose title and statement are very similar (local TF-IDF, no
   outside calls). A person picks which to keep, and the rest are removed with the existing `--remove`
   options.
3. **Keep the level spread.** After merging, check that each core topic still has questions at levels 1, 2
   and 3 for each kind (MCQ, written, practical). The mastery ladder needs all three
   (`docs/assessment/mastery-checks.md`).
4. **SQL story plan:** write **one** case for `core_data.sql_querying`, not two. SDE's database-internals topic keeps
   its own written items (indexes, transactions), because a SELECT can't test those.
5. **Caution:** `questions_to_seed.py` rebuilds the files from the generator's bank and would bring back the
   old ids. It must run the same re-tag step at the end, or call `kb.resolve` on every topic id it writes.

### 3.6 Pooled resources

All resources for a core topic sit in `core/resources.csv`, with one new column, `from_domain` (`aiml`, `sde`,
…), plus the `format` column that exists today. When a module's resources are shown, they're sorted by:

1. the student's preferred formats (`learning_formats`, as today);
2. resources from the student's own domain, so an AI-ML student still sees Kaggle before CS186;
3. the existing `primary` flag and difficulty.

So nobody loses the resources they had. They just share one list.

---

## 4. Finding which topics to merge

We don't guess. A script lists candidates, and a person decides.

```mermaid
flowchart LR
  A["topics.csv + modules.csv + resources.csv<br/>of all four domains"] --> B["find_shared_topics.py<br/>(TF-IDF on names, descriptions,<br/>module titles, resource URLs)"]
  B --> C["candidates.csv<br/>pairs across domains, scored"]
  C --> D["optional: model labels each pair<br/>merge / split / related / different<br/>with a one-line reason (offline)"]
  D --> E["person reviews every pair"]
  E --> F["aliases.csv + related.csv<br/>+ core topics written"]
```

- **The script** (`apps/api/scripts/find_shared_topics.py`) compares every topic with every topic **in other
  domains**. It scores each pair by text similarity of names and descriptions, overlap of module titles, and
  shared resource hosts or URLs (two topics using the same MIT lecture is a strong sign). It's deterministic:
  the same files give the same list. It makes no network calls.
- **The model step is optional and offline.** It only suggests a label and a reason for each pair. It never
  writes the alias files. A person approves every line.
- **Expected outcome**, from a first manual look (to be confirmed by the script): SQL, Python basics,
  scientific Python, probability, statistics and linear algebra. Possibly Git and data structures. Most
  domain topics stay where they are.

---

## 5. Order of work

Each phase can be merged on its own and leaves the app working.

| Phase | What | Done when |
|---|---|---|
| **1. Find** | `find_shared_topics.py`, review session, approved `aliases.csv` and `related.csv` | the team signs off the list; nothing in the app changes yet |
| **2. Core loader** | `core` folder support in `kb.py` (shared flag, no tracks, cross-folder prerequisites, `kb.resolve`), tests | an empty `core` folder loads; a domain prerequisite into core works; `make test` passes |
| **3. SQL pilot** | move SQL only: `core_data.sql_querying` + `sde_…database_internals` (a split), aliases, migration, re-tag questions, pooled resources | an AI-ML student who mastered SQL adds `sde:foundations` and SQL is **not** in the new plan; circle matching pairs them with an SDE student stuck on SQL |
| **4. Several goals** | union of topics across goals, mastery page shows all goals' topics | a student with AI-ML + SDE goals sees each shared topic once |
| **5. Related links** | head start (higher starting estimate + first module skipped) and `concept` matching in circles | a test shows the head start applies only when the related topic is mastered |
| **6. The rest** | migrate the other approved merges; remove duplicate questions; check the level spread | every core topic has questions at levels 1–3 for each kind |
| **7. Docs** | update `docs/roadmap/domain-roadmaps.md`, `docs/assessment/question-bank.md`, `docs/community/study-circles.md`, `docs/assessment/sql-game/sql-story-questions.md` (one case) | |

Do **phase 3 before writing the SQL story questions**, so the story is written once, for the core topic.

---

## 6. Risks and how we handle them

| Risk | What could go wrong | How we handle it |
|---|---|---|
| Missing an id somewhere | A table or JSON field still has old ids, so the data silently stops counting | The grep audit in 3.2; `kb.resolve` at every entry point; a test that loads every stored plan and goal after migration |
| Merging things that aren't the same | A student "skips" content they never learned | Only `merge` gives a free carry-over; anything unsure becomes `split` or `related`; a person approves every link |
| Mastery jumps after the migration | Students see topics suddenly mastered or not | Recompute from answers, never copy; show a one-time note "your SQL progress from AI-ML now counts everywhere" |
| The generator brings old ids back | `questions_to_seed.py` or `skill_graph_to_seed.py` re-creates duplicates | Both scripts apply `aliases.csv`; a test fails if any seed file uses an alias id |
| Too many questions in one topic | A merged topic has 50 MCQs, while others have 12 | Remove near-duplicates (3.5); the level picker already handles large pools |
| Grader version mismatch | "This task was updated…" errors after re-tagging | Restart the grader after re-tagging (`make grader`), as every append already requires |
| Can't undo | A bad merge is hard to reverse | Migration has a downgrade; `topic_id_before` is kept for one release |

---

## 7. What we are not doing

- **Not merging whole domains.** SDE and AI-ML stay separate roadmaps. Only shared fundamentals move.
- **Not letting the model decide what is "the same".** It may suggest; people approve, and code applies.
- **Not giving free mastery for related topics.** A related topic gives a head start, and the student still
  proves it.
- **Not rewriting old plan history.** Old versions stay as they were and are read through aliases.
