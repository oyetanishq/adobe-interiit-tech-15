# Domain roadmaps: pick a domain, start with the basics, add or remove parts later

Plan only. Nothing here has been built, and no data has been changed yet.

> **Shared topics (4 Dec 2026, docs/roadmap/shared-skills.md):** besides the four domains there is now a shared folder,
> `domains/core/`, for skills several domains need (Python basics, SQL querying). It has no tracks and nobody picks
> it; domain tracks and prerequisites point into it, and old per-domain ids resolve through `core/aliases.csv`.

## What we want

1. A student picks a big domain: **SDE**, **AI-ML**, **Business & finance (CBF)** or **Chemical**.
2. They don't learn the whole domain. They get a roadmap of the **basics** first.
3. Later, at any point, they can say "add backend" or "remove security". The roadmap then adds only the skills
   that are missing. For backend that means databases, JavaScript and APIs; Python they already learned is kept.
4. Each day's task shows **where to learn it**: every resource for that module, with the student's favourite
   formats at the top.

## What we have

**The skill graphs** are in `adobe-final-boss/question-generation/skills-requirement/<domain>/`. All four domains
have the same files:

| File | What it is | SDE | AI-ML | CBF | Chemical |
|---|---|---|---|---|---|
| `skills.csv` | skills, each with an area (e.g. "Web development") and a level from 1 to 4 | 81 | 83 | 79 | 98 |
| `skill_prerequisites.csv` | "learn A before B" links; hard = must, soft = better | 107 | 138 | 92 | 140 |
| `resource_skill_map.csv` | course sections, book chapters and videos per skill, with URL, type, minutes and difficulty | 585 | 869 | 236 | 981 |
| `goals.csv` | named targets | **empty** | none | **empty** | **empty** |

Problems with this data:
- **SDE resources have no minutes.** All 585 rows are 0, so we must estimate them, using word count or
  resource type.
- **Some links are weak.** Between 22 and 69 links per domain are marked "needs review". Hard links rest on
  curator judgement alone 31 times in SDE.
- **Backend is thin.** `backend_apis_nodejs` has one resource, freeCodeCamp. 39 SDE skills have fewer than
  2 resources.
- **No domain has goals.** Nothing yet says which skills "basics" or "backend" means. We have to write that
  (see Decisions).

**The engine** (`apps/api/src/api/roadmap/`) is already right for this job:
- It reads its catalogue from `data/knowledge_base/` (skills, topics, modules, prerequisites and goals). The
  catalogue lives in files, not in the database.
- `build_plan` takes a goal's skills, pulls in the modules that aren't done yet, sorts them so prerequisites
  come first, and fits them into the student's days.
- Every change goes through a **proposal**: the student sees a preview and accepts it, from chat (Buddy) or a
  button.

**What's missing:**
- AI-ML was already converted to the engine's format (`data/knowledge_base/ai-ml/`, including a `resources.csv`),
  but **nothing loads it**. The script that made it is gone; only a `.pyc` is left.
- **There is no way to add or remove part of a roadmap.** We can only change the goal, the date, the hours,
  breaks or tests.
- **No resource links are shown anywhere.** The stored `learning_formats` preference does nothing yet. This is
  item B14 in the personalisation strategy.

## The idea in one picture

```
domain graph (files)                     student settings              roadmap
--------------------                     ----------------              -------
area     -> engine "skill"               domain  = sde                 Foundations modules first,
skill    -> engine "topic"     ───────►  tracks  = [foundations,  ──►  then Backend modules;
units    -> engine "modules"             backend]                      each module carries
links    -> prerequisites                                              its resources
resources-> per-module resources.csv
tracks   -> named sets of target topics
```

**A track** is a named set of target skills inside a domain, such as *Foundations*, *Backend* or *Security*. A
roadmap is:

> every topic in the chosen tracks, **plus every topic they need first** (by following hard prerequisite links
> back), minus what the student already knows.

This is why "add backend" works without anyone listing what to add. Suppose `backend_apis_nodejs` needs
`javascript_programming` and `databases_and_sql`. Following the links pulls both in, and Python is already
done, so nothing is repeated. **Remove** works the other way: a topic leaves only if no remaining track still
needs it. Finished work stays finished, and the history is kept.

## Decisions (recommended)

1. **Map the data the way AI-ML already does.** A graph area becomes an engine skill, a graph skill becomes an
   engine topic, and resource units become modules. Ids get a domain prefix (`sde_`, `cbf_`, `chem_`, `aiml_`)
   so they never clash with today's 35 skills.
2. **Modules are made by a script, not by hand.** It takes a topic's primary resource and cuts it into modules
   of about 60–120 minutes, in the course's own order. All other resources for that topic are attached as extra
   resources. SDE minutes are estimated from `content_words`; when there is no text, a default is used per
   resource type.
3. **Every hard link blocks; soft links only set the order.** (Changed while building: with only high/medium
   links blocking, "add Backend" missed JavaScript, which Backend really needs.)
4. **A track is a small goal built for that student.** The engine already has `goal_items`, which reads
   `skills` and `topic_levels` from a goal. So for each student we build one goal on the fly from their tracks:
   track targets are MUST, prerequisites pulled in are MUST, and optional extras are SHOULD. The engine core
   barely changes, and compress, fit, replan and verify keep working.
5. **Resources stay in files**, like the rest of the catalogue: `resources.csv` per domain, loaded with the KB.
   We add no database table. We *do* store events when a student opens a resource or rates it.
6. **Rank resources, never hide them.** The order is: formats the student picked first, then primary
   resources, then confidence, then a difficulty that suits the student's level, then shorter ones. Each resource
   shows its type and minutes, and a "matches your preference" tag where it fits. Books with no link show as
   "Book · chapter".

## Build phases

| # | What | Done when |
|---|---|---|
| 0 | **You decide** the open questions below, and sign off the track lists | Track list agreed per domain |
| 1 | **Converter script** `apps/api/scripts/skill_graph_to_seed.py`: domain folder → `data/knowledge_base/<domain>/` with skills, topics, modules, prerequisites, resources and `tracks.json`. Re-run AI-ML through it so all four domains match. It prints a report: hours per track, topics with no resource, and links it dropped | 4 folders generated; the KB loads with no cycles; tests check counts against the source CSVs |
| 2 | **Engine**: `load_kb` also loads the domain subfolders. Add `tracks_to_goal(kb, domain, tracks, extra_add, extra_remove)` with prerequisite closure. `build_plan` uses it when `profile.domain` is set | Tests: Foundations alone; Foundations + Backend adds only what is missing; removing a track keeps topics another track needs; `verify` passes |
| 3 | **Settings + proposals**: a migration adds `domain`, `tracks text[]`, `topic_adds text[]` and `topic_removes text[]` to `learner_settings`. Endpoints: `GET /api/me/tracks` (what's on, what's off, hours each) and `POST /api/me/tracks/preview` (makes a proposal) | Previewing "add Backend" shows the new modules, extra hours, new finish date and whether it still fits |
| 4 | **Buddy tools** `add_track`, `remove_track`, `add_topic` and `remove_topic` in `tools.py`, using the same proposal cards. Removing a topic that another topic needs is refused, with the reason | Saying "add backend" in chat gives a preview card, and accepting it updates the roadmap |
| 5 | **Edit roadmap UI**: a "Tracks" panel on `/journey` with toggles and the hours for each. A toggle opens the same preview card. New tracks show as new islands | Clicked through in the browser at 1440×900 |
| 6 | **Resources on Today and Journey**: `_activities()` in `dashboard.py` adds `resources[]`, ranked as in decision 6. Today's task card shows the top 2 with "See all (n)", and the Journey panel shows the full list. A "Prefer this format" control on the card writes `learning_formats` | Today shows links; changing the preference changes the order straight away |
| 7 | **Use behaviour**: log `resource_opened`/`resource_helpful` events, and let the stuck flow's "try another resource" offer the next resource in the list, not the next module (B12) | The next resource is offered when a student is stuck |
| 8 | **Onboarding**: the goal step becomes "pick a domain" and then "pick tracks", with Foundations already ticked. Format options come from that domain's list in `calm-catalog.ts` | A new student gets a Foundations roadmap in under 2 min |

Phases 1 and 2 come first; nothing else works without them. Phases 3–5 deliver "add or remove later", and
phase 6 delivers the resources. Phases 6 and 7 can start as soon as phase 1 is done.

## Mapping resource types to formats

Each domain's catalogue in `apps/web/src/lib/calm-catalog.ts` has its own format ids. The converter tags every
resource with one of them:

| Resource type in the data | Format id |
|---|---|
| Course, Lecture | `vid` (SDE), `cvid` (AI-ML), `lec` (core) |
| YouTube, Videos | `yt` / `cvid` / `vis` |
| Book, Notes, Docs, Reference | `doc` / `txt` |
| Problems, Exercises, Challenges, Competition | `chal` / `num` |
| Repo, Code, Book / notebooks | `gh` / `nb` |
| Tool, Interactive, Platform | `ide` / `viz` / `sim` |

CBF has no format list in the catalogue yet, so we add one (Videos, Books, Case studies, Worked problems).

## Draft tracks for SDE (for you to edit)

| Track | Target skills (what's needed first is pulled in automatically) |
|---|---|
| **Foundations** (always on) | python_core_programming, python_builtin_data_types, python_classes_oop, exceptions_and_files, version_control, shell_and_dev_tooling, debugging_and_testing, algorithm_efficiency, stacks_queues_lists, sorting_and_searching, hashing_dictionaries, trees_and_traversals, computer_systems_intro, networking_fundamentals |
| DSA for interviews | dynamic_programming, graph_traversal, shortest_paths_and_mst, heaps_priority_queues, backtracking_recursion, competitive_programming_practice |
| Backend | databases_and_sql, backend_apis_nodejs, sockets_and_network_io, system_design_fundamentals, concurrency_and_events |
| Frontend | html_css_javascript, javascript_programming, frontend_react_redux |
| Full stack | Backend + Frontend + full_stack_web_development |
| Systems / OS | processes_threads_ipc, synchronization_primitives, virtual_memory_and_paging, filesystems, virtualization_and_containers |
| System design | system_design_case_studies, fault_tolerance_distributed_systems, system_performance_engineering |
| Security | cryptography, web_application_attacks, network_attacks, memory_safety_attacks |
| Parallel / HPC | openmp_programming, mpi_point_to_point, mpi_collectives, task_parallelism |

AI-ML, CBF and Chemical get the same kind of list: a Foundations track made from their level-1 roots, and one
track per area. I will draft them for review in phase 0.

## What was built (2 Dec 2026)

**Your answers:** old goals and old question bank removed (the archive was deleted on 2 Dec 2026; the tests keep a trimmed copy in `apps/api/tests/fixtures/`);
questions hidden for now; college courses kept but no longer part of the roadmap; one domain per student;
draft tracks for all four domains, for review.

**The goal id holds everything.** No new columns were needed. A student's goal is stored as
`sde:foundations+backend;add=topic1;drop=topic2` in `learner_settings.goal_variant_id`. The engine builds that goal
when asked for it. Foundations always comes first, then the tracks in the order they were added.

| Part | Where |
|---|---|
| Converter: graph folder → seed files, with a report per domain | `apps/api/scripts/skill_graph_to_seed.py`, output in `data/knowledge_base/domains/<d>/` |
| Track lists (drafts, **please review**) | `apps/api/scripts/domain_tracks/<d>.json` |
| Goal ids, prerequisite closure, ordering | `apps/api/src/api/roadmap/tracks.py` |
| Add/remove a track or topic, with refusals | `apps/api/src/api/domain_goal.py`, buddy tools in `tools.py` |
| `GET /api/me/tracks`, `POST /api/me/tracks/preview` | `apps/api/src/api/routes/tracks.py` |
| Resource ranking (your formats first, nothing hidden) | `apps/api/src/api/resources.py` |
| Students on old goals go back to onboarding | migration `0030_domain_goals_reset.py` |
| Onboarding track picker | `apps/web/src/pages/onboarding/direction.tsx` |
| Today: top 2 + "See all"; task view: full list + "Show first" | `apps/web/src/pages/home/` |
| Journey: Tracks panel and resources on each stop | `apps/web/src/pages/journey/` |

**To rerun the converter** after editing a track list or the graph:
`cd apps/api && uv run python scripts/skill_graph_to_seed.py`. Then rebuild the API image, and before a Cloud Run
deploy commit and push `data/`.

**Tests** keep using the old catalogue through `apps/api/tests/fixtures/old-catalogue/`, plus the new domains.

**Known data gaps:** SDE minutes are estimated from word counts; Backend has few resources; phase 7
(resource events, "try another resource") is not built yet.

## Goal variants (built 5 Dec 2026)

See **`docs/roadmap/career-goals.md`**. Onboarding asks for a career goal, and tracks become add-ons on My Journey with a
depth (Basics, Working or Full). The goals come from
`adobe-final-boss/goals-to-modules/output/<d>/goals.csv` and `goal_skills.csv`. The plan imports their `target`
rows (priority `must` / `should` / `nice` becomes MUST / SHOULD / COULD) into a new
`data/knowledge_base/domains/<d>/goals.json`. It does not import the `prerequisite` rows, because our prerequisite links
already produce all of them. `apps/api/scripts/goals_to_seed.py` writes them; hand edits are in
`apps/api/scripts/domain_goals/<d>.json`.

| Domain | Goal variants |
|---|---|
| AI-ML | `data_scientist`, `ml_engineer`, `llm_engineer`, `computer_vision_engineer`, `research_ms` |
| SDE | `backend_developer`, `full_stack_web_developer`, `dsa_interview_prep`, `systems_os_engineer`, `defensive_security_foundations` |
| CBF | `management_consulting`, `corporate_finance_analyst`, `investment_markets_analyst`, `fpa_management_accounting`, `marketing_growth` |
| Chemical | `chemical_engineering_core` (GATE CH), `process_design_engineer`, `reaction_engineer` |

Every domain also keeps "Just the basics" (`<d>:foundations`). A goal id becomes `<d>:@<goal>+<track>@<depth>`,
for example `aiml:@data_scientist+nlp@1`. Today's ids without `@` keep working. `docs/roadmap/career-goals.md` has the
hours and track coverage of each goal, and the goal each seed student moves to.

## Open questions (answered 2 Dec 2026, kept for the record)

1. **What happens to the three goals we have now** (Entry-level SDE, Backend SDE, Chemical trainee)? Should they
   stay beside the new domains, or be replaced? I recommend keeping them until the new domains are tested, then
   replacing them.
2. **Can a student pick more than one domain at once**, for example SDE + AI-ML? The engine already supports
   lanes for several goals. I recommend one domain to start.
3. **The question bank only covers today's topics.** New domain topics will have no diagnostic or practice
   questions. Is that acceptable for now (the gap check skips them, and modules are marked done by hand)? Or
   should the generator in `adobe-final-boss/question-generation` produce questions for them?
4. **Should we fix the review backlog first**, or ship with decision 3 (weak links don't block)?
