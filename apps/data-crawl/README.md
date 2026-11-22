# data-crawl

Collects **links to learning resources for every skill** in `taxonomy/new-goals.json` and writes them to CSV.
No model is called and nothing is scored: each source is searched by the skill's name and its first results are kept,
together with the metadata the source returned (summary, author, views, length, ratings) for re-ranking later.

An older, model-driven pipeline that builds modules and topic links is still here as `datacrawl catalogue`;
it is described in the second half of this file.

## Run

```bash
cd apps/data-crawl
uv sync
uv run datacrawl --skill dsa --per-skill 10     # one skill, 10 links
uv run datacrawl --goal mechanical_core         # every skill used by one goal
uv run datacrawl                                # every skill, 50 links each
```

No `.env` is needed for this command.

| Flag                  | Meaning                                                                                   |
| --------------------- | ----------------------------------------------------------------------------------------- |
| `--per-skill 50`      | unique links to keep per skill                                                            |
| `--goal`, `--variant` | only the skills used by these goal or variant ids (repeat or comma-separate)              |
| `--skill`             | only these skill ids                                                                      |
| `--sources`           | comma list from `web,youtube,mit,nptel,wikipedia,books` (default: all)                    |
| `--web-queries 3`     | web searches always made per skill; more are made only while a skill is short of its count |
| `--delay 3`           | seconds between web searches                                                              |
| `--out out/`          | output folder; files go to `<out>/links/`                                                 |
| `--refresh`           | ignore the cache and ask every source again                                               |
| `--goals`, `--skills-file` | input files (default `taxonomy/new-goals.json`, `taxonomy/new-skills.csv`)           |

### Inputs

- `taxonomy/new-goals.json`: goals, their variants, and a list of skill ids per variant. The crawler takes the
  unique skill ids across the whole file (385) and crawls each one once.
- `taxonomy/new-skills.csv`: `skill_id, name, crawl`. **`name` is the phrase that is searched**, so an ambiguous id
  carries context there ("Startup pitching", not "Pitching"). `crawl=no` skips a skill; three are skipped because
  they depend on the student's own choice (`optional_subject`, `engineering_discipline_paper`,
  `qualifying_language_papers`).

### Sources

| Source      | How it is searched                                                              | Gives                              |
| ----------- | ------------------------------------------------------------------------------- | ---------------------------------- |
| `web`       | free web search through `ddgs`: "`<name>` tutorial", "explained", "course", ... | blogs, tutorials, notes, courses   |
| `youtube`   | the public YouTube results page, first page of videos and of playlists          | videos and playlists               |
| `mit`       | MIT Learn search API                                                            | MIT OpenCourseWare and MITx        |
| `nptel`     | the NPTEL catalogue, matched on the course title                                | NPTEL courses                      |
| `wikipedia` | Wikipedia search API                                                            | reference articles                 |
| `books`     | Open Library search API                                                         | book records                       |

Links are taken one from each source in turn until the count is reached, so no single source fills a skill's list.
Within a source the order is the source's own ranking.

Social networks and forums (Instagram, Facebook, X, Reddit, Quora, LinkedIn, Pinterest, TikTok and similar), shops,
paywalled document sites and search-engine pages are refused. The lists are `BLOCKED_DOMAINS` and `BLOCKED_HOSTS` in
`src/datacrawl/links.py`.

### Output

| File                        | One row per    | Columns                                                                                      |
| --------------------------- | -------------- | -------------------------------------------------------------------------------------------- |
| `out/links/skill_links.csv` | skill and link | skill_id, rank, url, title, kind, domain, source, query, then the metadata columns below, fetched_on |
| `out/links/skills.csv`      | skill          | skill_id, name, goals, variants, requested, links, one count per source, note, fetched_on    |

`kind` is one of video, playlist, course, book, reference, pdf, repo, article, decided from the source or the url.
A link is unique within a skill; the same link can appear under two skills.

### Metadata kept for re-ranking

Everything a source returns with a result is stored as found. No page is opened to get more, and nothing is
turned into a score here.

| Column         | What it holds                                                                                          |
| -------------- | ------------------------------------------------------------------------------------------------------ |
| `source_rank`  | position in the source's own result list for that search (1 = first)                                   |
| `hits`         | how many result lists returned this url; above 1 means independent searches agreed on it               |
| `description`  | the source's snippet or summary, one line, at most 500 characters                                      |
| `author`       | YouTube channel, MIT instructors, book authors, or NPTEL professor and institute                       |
| `year`         | year published. Exact for books and for MIT courses that state one; for YouTube it is worked out from "2 years ago" |
| `duration_min` | video length in minutes                                                                                |
| `views`        | YouTube views, MIT Learn views, or Wikipedia page views in the last 30 days                            |
| `rating`, `rating_count` | reader rating out of 5 and the number of ratings (Open Library books only)                   |
| `extra`        | a JSON object with whatever else the source gave (see below); `also_found_by` lists other sources that returned the same url |

What each source fills:

| Source      | description | author | year | duration_min | views | rating | `extra` keys                                                              |
| ----------- | ----------- | ------ | ---- | ------------ | ----- | ------ | ------------------------------------------------------------------------- |
| `web`       | yes         |        |      |              |       |        |                                                                           |
| `youtube`   | yes         | yes    | videos | videos     | videos |       | published, verified_channel; for playlists: videos (their count)          |
| `mit`       | yes         | yes    | courses |           | yes   |        | type, platform, topics, departments, level, features, free, certification, last_modified |
| `nptel`     |             | yes    |      |              |       |        | institute, discipline, content, noc, match                                |
| `wikipedia` | yes         |        |      |              | yes   |        | length, last_edited                                                       |
| `books`     | some        | yes    | yes  |              |       | some   | editions, pages, want_to_read, already_read, ebook_access, subjects, language |

Two things to keep in mind when ranking with these:

- `views` means something different in each source, so compare it only between rows of the same source.
- Reviews exist only where a source returns them, which today is the book ratings. Course ratings on sites such as
  Coursera, and YouTube likes and comments, are on the page itself and are not collected.

Both files are rewritten after every skill, and every answer is cached under `.cache/`. A stopped run loses nothing:
run the same command again and finished skills are read from the cache in well under a second each.

### Choosing `--per-skill`

50 is the default. It fills from the first results of each source, where the source's own ranking is still a fair
guide. The number can be set to anything, but the sources run out: in testing, asking for 1000 returned 153 and 189
unique links for two mainstream skills (`dsa`, `heat_transfer`). Links beyond the first 50 or so come from extra,
looser searches, and nothing here tells a good link from a poor one.

### Limits

- **No relevance check.** A link is kept because a search returned it. Expect some off-topic rows, more for skills
  with general names. Fix the `name` in `new-skills.csv` and re-run that skill.
- **Web search is throttled.** The free engines refuse automated clients after a burst of requests; in testing this
  began after roughly 40 searches. A refused search comes back empty or with one or two results instead of seven or
  more, so an answer with fewer than three results is treated as refused: retried once after 30 seconds, never
  cached, and after three in a row web search is switched off for the rest of the run. Affected skills are marked
  `failed: web` in the `note` column; run again later and only their web searches are repeated. Expect the full run
  to need several passes for web links, or use `--sources youtube,mit,nptel,wikipedia,books` to skip web.
- **The YouTube page format is unofficial** and can change. If it does, skills are marked `failed: youtube`.
- A full run took about 20 seconds per skill in testing, so about two hours for all skills when web search is not
  throttled.

---

# Older pipeline: `datacrawl catalogue`

Builds the **open-resource half of the knowledge base** in the seed-file layout from the report (Appendix B):
`catalogue/resources.csv`, `modules.csv`, `module_topics.csv`, `licences.csv` and `provenance/sources.csv`.
It reads the team's closed taxonomy (skills, topics, goal profiles, licences) and never invents a skill, topic or URL.

The institute layer (courses, rules, offerings, calendar) is entered by hand; this tool does not touch it.

## Run

```bash
cd apps/data-crawl
cp .env.example .env               # LiteLLM model + key (see "Model configuration")
uv sync
uv run datacrawl catalogue --goal software_placement
uv run datacrawl catalogue --goal core_chemical_career   # merges into the same out/ files
```

| Flag                       | Meaning                                                                     |
| -------------------------- | --------------------------------------------------------------------------- |
| `--taxonomy taxonomy/`     | folder with `skills.csv`, `topics.csv`, `goals.json`, `licences.csv`        |
| `--goal <goal_id>`         | focus discovery on one goal profile's skills; omit to use every skill       |
| `--out out/`               | output folder; rows merge into existing files by id                         |
| `--sources nptel,ocw,ossu` | discovery sources; add `web` (DuckDuckGo) only if you will review every row |
| `--per-skill 3`            | max resources per skill per source                                          |
| `--no-llm`                 | keyword heuristics only; no descriptors; topic edges by name match          |
| `--strict`                 | exit 1 if a validation check fails                                          |
| `--refresh`                | ignore the HTTP and LLM cache                                               |

Every HTTP response and LLM answer is cached under `.cache/` with its fetch date and sha256, so re-runs are free,
identical, and still produce provenance rows.

## How a run works

`uv run datacrawl catalogue --goal software_placement`:

```mermaid
flowchart TB
    T[taxonomy/: skills, topics, goals, licences] --> S[scope = the goal's skills and their topics]
    S --> D1[NPTEL catalogue JSON<br/>disciplines from skill domain]
    S --> D2[MIT Learn search API<br/>skill name + 2 topic names]
    S --> D3[OSSU README tables]
    S -. opt-in .-> D4[DuckDuckGo<br/>listicles filtered]
    D1 --> SEL{{"select: model scores each title<br/>relevance 0..1 against the skill list"}}
    D2 --> CLS{{"classify: model marks relevant,<br/>relevance 0..1, skills, kind, hours, licence quote"}}
    D3 --> CLS
    D4 --> CLS
    SEL --> R1[/"drop if relevance < 0.6"/]
    CLS --> R1
    R1 --> CAP[/"keep top --per-skill per skill<br/>(by relevance, then skills covered)"/]
    CAP --> O1[NPTEL outline JSON<br/>lessons chunked by code into 1-3 h]
    CAP --> O2[OCW calendar / lecture-notes / syllabus<br/>one line per session]
    CAP --> O3[no outline: OSSU, web]
    O1 --> M{{"describe + tag: one model call per resource<br/>titles, objectives, key terms, abstract,<br/>topic edges from the closed list with a quoted span"}}
    O2 --> M
    M --> V[/"code checks every edge:<br/>topic id in list AND span verbatim in outline,<br/>else edge dropped"/]
    V --> R2[/"drop resource if no edge survived"/]
    O3 --> L[usage_mode = link_only, no modules]
    R2 --> LIC[licence text -> licence_id -> usage_mode]
    L --> LIC
    LIC --> W[(out/catalogue/*.csv<br/>out/provenance/sources.csv<br/>crawl-report.json)]
```

Every HTTP response and model answer is cached under `.cache/`, so a repeat of the same goal makes no network or model
calls and writes byte-identical files; a second goal reuses the catalogue fetches and pays only for its own model calls.

### The three keep-or-drop decisions, and nothing else

The crawler does **not** judge quality. No ratings, views, or comparisons between two resources on the same topic.
Ranking is a later pass over the rows. What it does decide:

| Decision | Where | How the number is produced | Threshold |
|---|---|---|---|
| Relevance | `select` (NPTEL title lists, batches of 150) and `classify` (OCW, OSSU, web, batches of 12) | The model is shown the goal's skills with MUST/SHOULD/COULD and target levels, and returns `relevance` in 0..1 per candidate: "how directly and completely it teaches those skills at university level, 1.0 = a full course on exactly this skill". It is a model judgement, not computed from data. Temperature 0 and cached, so it is repeatable, not calibrated. Heuristic mode (`--no-llm`) uses 0.5 for every keyword match. | drop below **0.6** (`RELEVANCE_MIN` in `enrich.py`) |
| Cap per skill | after relevance, per source | candidates sorted by relevance desc, then by number of skills covered; each skill keeps its first `--per-skill` | default 3; raise to 15+ to collect broadly |
| Verified topic edge | after the describe-and-tag call | an edge survives only if its topic id is in the taxonomy and its `quoted_span` appears verbatim (case- and whitespace-insensitive) in the outline text; a resource with an outline but zero surviving edges is dropped as off-goal | zero edges = drop |

Everything else is recorded, never judged: licence, usage mode, hours and their basis, provider, institution, module count,
provenance. `crawl-report.json` lists what was dropped and why, and which skills in scope still have no topic edge.

## What comes out

| File                          | Key                  | Columns                                                                                                                                                                                                                  |
| ----------------------------- | -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `catalogue/resources.csv`     | resource_id          | title, provider, url, kind, language, licence_id, usage_mode, credit_eligible, source_id, institution, instructors, description, total_hours, hours_basis, fetched_at, needs_review, verified_by, verified_on, discovery |
| `catalogue/modules.csv`       | module_id            | resource_id, position, title, hours, hours_basis, level, objectives (JSON list), key_terms (JSON list), abstract, url, source_id, descriptor_status                                                                      |
| `catalogue/module_topics.csv` | module_id + topic_id | level_reached, quoted_span, status (`proposed` until verified), annotators                                                                                                                                               |
| `catalogue/licences.csv`      | licence_id           | copied from the taxonomy                                                                                                                                                                                                 |
| `provenance/sources.csv`      | source_id            | document_type, version_date, section (url), sha256                                                                                                                                                                       |
| `crawl-report.json`           |                      | counts, usage-mode split, skills without edges, validation checks, tagging warnings                                                                                                                                      |

Design rules carried from the report:

- **Resources are goal-independent** (§4.9 item 10). Skills are reached only through `module_topics`; goals point to skills in `goals.json`.
- **One hand-tagged primitive**: module-to-topic edges with a `quoted_span` that must appear verbatim in the source outline, else the edge is dropped (§4.5). Course-to-skill weights are derived later.
- **Modules are 1 to 3 hours** (§7.1). NPTEL lessons are grouped by lesson count; OCW sessions are grouped by the model and marked `llm_estimate`. `hours_basis` says which.
- **Descriptions, never content** (§4.2). Objectives, key terms and abstracts are own-words drafts (`descriptor_status=draft`) for the team to rewrite.
- **Licence record + usage mode** (§4.6): `adapt` (CC BY, MIT, BSD, Apache, public domain), `describe` (CC BY-NC-SA, NPTEL, OCW), `link_only` (OpenStax, free-to-read, unknown, gated platforms, anything without modules, every web find).
- **`needs_review` is always true** (§4.9 item 5) until `verified_by`/`verified_on` are filled by a person.
- **No anonymisation here**. The codebook/mapping step (§4.8) is deliberately left out for now.

## Levels

1 aware, 2 apply, 3 analyse, 4 create (§4.5). Used for module `level` and edge `level_reached`.

## Model configuration

All model calls go through LiteLLM; model, key and base URL come from `.env` (`LLM_MODEL`, `LLM_API_KEY`, `LLM_API_BASE`).

- `LLM_MODEL` is `provider/model`. A bare model id plus `LLM_API_BASE` is routed as `openai/<model>` (OpenAI-compatible
  endpoint). Tested on AWS Bedrock's `/openai/v1` endpoint with `openai/openai.gpt-oss-120b-1:0`.
- Reasoning models return `<reasoning>...</reasoning>` before the JSON; the parser strips it. `LLM_REASONING_EFFORT=low` keeps calls short.
- Some gateways corrupt `response_format=json_object`; the client detects it on the first bad reply and continues without.
- `LLM_MAX_TOKENS` (default 8000) caps completion length.

What the LLM decides: which titles are relevant, module descriptors, topic edges from the closed list, hours only where
no source states them, licence wording quoted from the page. What code decides: everything else, and every model output
is checked (ids in the list, spans verbatim, enums valid) before it is written.

## Sources

| Source       | Endpoint                                                                                                           | Licence handling                                                                                                                   |
| ------------ | ------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| NPTEL        | `nptel.ac.in/courses/__data.json`, `nptel.ac.in/courses/<id>/__data.json`                                          | `nptel-terms` -> describe; `credit_eligible=true` (only for courses on the institute's approved list; that list is institute data) |
| MIT OCW      | `api.learn.mit.edu/api/v1/learning_resources_search/?platform=ocw`, `ocw.mit.edu/courses/<slug>/pages/*/data.json` | `cc-by-nc-sa-4.0` -> describe                                                                                                      |
| OSSU         | `github.com/ossu/computer-science` README                                                                          | licence from the page if stated, else unknown; Coursera/edX targets -> link_only                                                   |
| Web (opt-in) | DuckDuckGo via `ddgs`                                                                                              | always link_only; aggregator and listicle pages filtered by title                                                                  |

Only GET requests, only to those hosts plus the model provider.

## Before seeding

Run with `--strict` and clear: unknown licences, modules outside 0.5-3.5 h, modules without a topic edge, schedulable
resources without modules. Then a named person reviews each row, sets `verified_by`/`verified_on`, flips edges to
`verified`, and rewrites descriptors in the team's words.
