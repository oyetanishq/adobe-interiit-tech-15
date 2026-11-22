# Competency inference plan

How the engine turns evidence into a validated skill list for every goal variant in `taxonomy/goals.json`.

Status: partly built, in `src/kb` with tests. Built: source selection (step 1), collection for the three job datasets
and for pinned text documents whose claims carry a quote that code checks (step 2), matching by name and alias (part
of step 3) and scoring (steps 4 to 8). Not built: claim extraction by a model call, and Postgres. Everything is stored
as JSON for now (section 14). `README.md` lists what exists. Updated 2026-11-22.

`plan.md` is a smaller version for `sde` and `chemical_core` that counts skills in job datasets and calls no model.

## 1. What it does

**Input**

- The whole `taxonomy/goals.json`: every goal, every variant with its `kind`, and the scoring numbers (the weights of
  each kind and the confidence weights). No variant id is passed in.
- The whole `taxonomy/source-registry.json`.

One pass over the file is a **batch**. The engine loops over the goals in file order and, inside each goal, over its
variants in file order.

**Output**, for every variant, one row per skill:

| Field                | Values                                                       |
| -------------------- | ------------------------------------------------------------ |
| Skill                | An entry in the canonical skill taxonomy                     |
| Importance           | MUST, SHOULD or COULD                                        |
| Required proficiency | 1 to 5                                                       |
| Confidence           | 0 to 100, separately for importance, proficiency and overall |
| Reason               | Two or three sentences, each tied to evidence                |
| Evidence supported   | The evidence records behind the row                          |

The engine answers four questions in order: which skills could be needed (discovery), which matter for this variant
(relevance), how important they are and at what level (assessment), and how far to trust the answer (validation).

## 2. Principles

1. **The model reads; the engine decides.** The LLM extracts claims from text, proposes taxonomy matches and rewords
   reasons. It never produces a score, a level, a confidence value or a new skill on its own.
2. **Every claim is traceable.** A claim is either a row in a structured table or a quoted span that code has found
   verbatim in the source.
3. **Importance and confidence are separate.** Importance comes from what the sources say. Confidence comes from how
   much evidence there is and how well it agrees. Thin evidence lowers confidence; it never makes a skill look
   unimportant.
4. **Rules differ by goal kind.** A job, an exam and a research path are judged on different evidence.
5. **Nothing is published as validated until a named person has reviewed it.**
6. **Tables before text.** Where a source is a table, code reads it. The model reads only text that has no table, and
   only after a dry run has shown how much there is to read.

## 3. Pipeline

One batch runs the eight steps over the whole of `goals.json`.

```
        goals.json                              source-registry.json
        10 goals, 83 variants,                  90 sources
        weights of each kind
                |                                       |
                +------------------+--------------------+
                                   |
                                   v
+--------------------------------------------------------------------+
| 1. SELECT SOURCES for every variant                                |
|      core (20)       read for every variant                        |
|      specific (27)   read only for a variant with depth "full"     |
|      parked (43)     not read                                      |
+--------------------------------------------------------------------+
                                   |
                                   v
+--------------------------------------------------------------------+
| DRY RUN: how many pages would the model read?                      |  --> too many? change the tiers or
+--------------------------------------------------------------------+      the caps, then select again
                                   |  accepted
                                   v
+--------------------------------------------------------------------+
| 2. COLLECT EVIDENCE, each source once                              |
|      get:   a download, one link, or up to five pinned documents   |
|             (found once by web search)                             |
|      read:  tables (O*NET, ESCO, job datasets) -> code             |
|             text (syllabi, guides, standards)  -> the model pulls  |
|             out claims, and code checks every quote                |
+--------------------------------------------------------------------+
                                   |
                                   v
+--------------------------------------------------------------------+
| 3. NORMALISE: every claim is mapped to one canonical skill         |
+--------------------------------------------------------------------+
                                   |
                                   v
                      saved documents and evidence

  = = = = = = =  above: once per batch  = =  below: once per variant  = = = = = = =

  for each goal: the goal's core first, then each of its variants
+--------------------------------------------------------------------+
| 4. AGGREGATE    group the evidence by skill and by source class    |
| 5. IMPORTANCE   MUST, SHOULD or COULD, by the rules of the kind    |
| 6. LEVEL        required proficiency, 1 to 5                       |
| 7. CONFIDENCE   0 to 100: how far to trust the row                 |
| 8. REASON       a short reason tied to evidence, then the checks   |
+--------------------------------------------------------------------+
            |                      |                       |
            v                      v                       v
          done                  skipped                  failed
     skills written     no data for its kind's      error recorded,
                        dimensions, or no source    loop moves on
            |                      |                       |
            +----------------------+-----------------------+
                                   |
                                   v
+--------------------------------------------------------------------+
| OUTPUT: one document shaped like goals.json. Every variant is in   |
| it, with its status and, when done, its skills                     |
+--------------------------------------------------------------------+
                                   |
                                   v
+--------------------------------------------------------------------+
| REVIEW: a person accepts or changes the flagged rows               |
| PUBLISH: each variant's reviewed profile is exported as seed files |
+--------------------------------------------------------------------+
```

Once per batch, for all variants together:

1. Select sources for every variant, by tier, and report which evidence each one is missing.
2. Collect evidence: read structured sources directly, extract claims from text sources. A source is fetched and read
   once, however many variants use it. A dry run shows how much the model would read before it is called.
3. Normalise each claim to a canonical skill.

Then for each goal, and inside it for the goal's core first and then each variant:

4. Aggregate evidence per skill across independent source classes.
5. Score importance with the rules for the variant's kind.
6. Infer the required proficiency level.
7. Compute confidence for importance and for proficiency.
8. Write the reason, run the publishing checks and send flagged rows to a reviewer.

Rules for the loop:

- **One variant never stops the batch.** Each variant ends as `done`, `skipped` or `failed`, with the reason, and the
  loop moves on.
- **Skipped, not guessed.** A variant is skipped when none of its kind's dimensions has data (section 8) or when no
  source was selected for it.
- **File order.** Goals and variants are processed in the order of the file, so two batches can be compared row by row.
- **Re-runs are cheap.** A new batch reuses the saved documents and evidence, so only steps 4 to 8 are repeated.

## 4. Step 1: source selection

- Selection is done for every variant in the batch. The collection list is the union of the sources selected, so a
  source shared by many variants is collected once.
- Keep a source when its `goals` include the variant's goal (or `all`). Where the source lists `variants` for that goal,
  the variant must be among them.
- The kind profile (section 8) says which source classes the variant needs.
- Selection ends with an evidence plan: the sources chosen per class, and the classes that are empty because a `primary`
  or `internal` source has not been collected yet.
- Sources from another region stay in and are marked as indirect.
- The run proceeds with what exists and reports the gaps. A missing class is never treated as evidence against a skill.

### Tiers

The registry keeps all 90 sources. A `tier` on each source says when it is read. The tiers are written in the registry:
the 17 sources the rule picked, plus the three job datasets, which are tables.

| Tier       | Sources | Read                                                        | What it holds                                                                                  |
| ---------- | ------- | ----------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `core`     | 20      | In every batch                                              | The fewest sources that give every variant three source classes, plus every table              |
| `specific` | 27      | Only for a variant marked `"depth": "full"` in `goals.json` | Sources that serve three variants or fewer, such as a certification syllabus for one role      |
| `parked`   | 43      | Not read until its tier is changed by hand                  | 32 broad sources the core does not need, the 7 that do not exist yet and the 4 institute files |

- **The core is picked by code.** It is the smallest set of open sources that gives every variant three source classes,
  taking the cheapest to read first: tables, then single links, then sources spread over many publishers. A source read
  as a table is always core, because the model does not read it.
- **By class count, every variant is covered by the core alone.** On today's files (83 variants) only three `cse_core`
  track variants fall short, and they have just two classes in the whole registry.
- **`depth` adds a variant's own sources.** The default is `core`. 32 of the 83 variants have at least one specific
  source to add. The batch report lists, for each variant with low confidence, the specific sources that would raise it.
- **The count rule is a floor, so a person reviews the core and changes a tier by hand where needed.** The rule counts classes
  and can pick a generic report over a sharper source. For example it parks graduate course syllabi, which the
  research variants lead with (section 8). The reviewer also checks that each variant has data for at least two
  dimensions of its kind; a variant with none is skipped.

## 5. Step 2: evidence collection

### Getting the documents

Of the 90 registry sources, 72 have a link and 18 do not. Each source carries an `acquisition` value that says how its
documents are obtained:

| `acquisition` | Used when                                                                              | How                                                                               | Sources                                                                                      |
| ------------- | -------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `api`         | The publisher offers a bulk download or an API                                         | A connector pulls the tables. No scraping and no model.                           | O\*NET, ESCO and the three job datasets (Naukri, IT job roles, 1.3M LinkedIn)                |
| `fetch`       | The source is one known link                                                           | Page fetch, with PDF extraction where the page is a PDF or links to one           | The other linked sources                                                                     |
| `search`      | The source is a type of document spread over many publishers, so it has no single link | A fixed query list finds documents once; up to five per goal are pinned and fetched | The 7 open sources without a link, such as PSU notices, graduate syllabi and hiring guides   |
| `upload`      | A person has to supply the file                                                        | The file is handed over and read by a document parser                             | The 4 institute-held sources; public sites that block automated fetching, such as Codeforces |
| `collect`     | The data does not exist yet                                                            | A written protocol: forms and interviews for panels, a sampling rule for postings | The 7 `primary` sources                                                                      |

Rules:

- The default follows from the registry: `collect` for `primary` access, `upload` for `internal`, `search` for an open
  source without a link, `fetch` otherwise. `api` and the blocked sites are set by hand.
- Search only finds documents. A search snippet is never evidence; evidence is a span from a document that was fetched
  and saved.
- Web search is used only for the 7 `search` sources, and only to find documents. It runs once per source and goal. A
  person picks up to five of the documents found, and their links are pinned in the registry. Later batches fetch the
  pinned links and do not search again.
- The query list of a `search` source is fixed and stored, so the search can be repeated when the pinned list is
  renewed.
- Every document is saved with its fetch date and hash before anything is extracted from it. Job postings are taken
  down, so this matters most for them.
- Job postings come from public datasets, not from search results, which are a ranking and not a sample: the Naukri
  jobs file for `sde`, and the 1.3M LinkedIn skills file for `chemical_core` and the other role goals. Each is
  downloaded once, and only counts are stored, never posting text. The hand-coded posting sample stays parked.

### Reading the documents

Two routes, chosen per source:

| Route      | Sources                                                                                                                                      | How                                                                                                                                            |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| Structured | O\*NET ratings and core tasks, ESCO essential and optional skills, exam marks patterns, coded posting counts, panel ratings, contest ratings | An adapter reads the table. No model is involved.                                                                                              |
| Text       | Syllabi, curricula, standards, reports, job descriptions                                                                                     | The model extracts atomic claims. Each must carry a verbatim span and a locator. Code rejects any claim whose span is not found in the source. |

The extraction prompt asks what the document supports ("extract every competency this document explicitly supports"),
never what the role needs.

What the model has to read depends on the variant's kind:

| Kind                                     | Variants | Main evidence                                             | Read by the model                                    |
| ---------------------------------------- | -------- | --------------------------------------------------------- | ---------------------------------------------------- |
| role                                     | 54       | O\*NET and ESCO tables, job dataset counts, hiring guides | Only the pinned hiring guides, up to five per goal   |
| exam                                     | 5        | Official syllabus, marks in past papers                   | The syllabus, a few pages. Marks are counted by code |
| higher_studies, research, academic_track | 19       | Admission pages, graduate and qualifying-exam syllabi     | These documents. This is most of the reading         |
| competition                              | 2        | Official syllabus or rules, problem archive               | The syllabus. Archive tags are a table               |
| venture                                  | 3        | Competence framework, selection criteria                  | Both, and both are short                             |

So 54 of the 83 variants need almost no reading. Most of the reading is for the 19 study and research variants, which
share their documents across a goal.

Each evidence record holds:

- the source id, and its version or fetch date
- a locator and the quoted span
- the source class, taken from the registry
- **stance**: `requires`, `prefers`, `mentions` or `absent`
- any level signal, kept in the source's own scale
- **directness**: `direct` (this variant, India or global, entry level), `adjacent` (a sibling variant, another region
  or a more senior level) or `generic`
- **verification**: span verified by code, then checked by a person

Three rules:

- `absent` is recorded only for a source that claims to be complete for the variant, such as an official syllabus.
  Silence in any other source means nothing.
- Where a source's terms bar copying, store the code or locator and a hash, not the text.
- No model-reported confidence is stored. Extraction quality is measured instead: precision and recall per source class
  on a hand-labelled sample.

### Keeping the reading small

The cost of a batch follows the pages the model reads, not the number of sources.

- **Dry run first.** It lists every document the batch would send to the model, with its pages and estimated tokens,
  per source and in total. Nothing is sent until that total is accepted.
- **Read once.** A document's claims are stored under its hash. An unchanged document is never read again.
- **Capped.** A `search` source gives at most five pinned documents per goal.
- **Sections, not whole documents.** For a long document the registry entry names the sections to read, such as the
  knowledge-area tables of CS2023. The rest is not sent.
- **A small model extracts.** Code checks every quoted span against the source, so the reading step does not need a
  large model. Precision and recall on the hand-labelled sample decide whether the small model is good enough.

## 6. Step 3: skill normalisation

Different sources name the same skill differently, so every claim is mapped to one canonical taxonomy.

Each taxonomy node has an id, a name, a description, aliases, crosswalk ids (ESCO, O\*NET, CS2023, GATE section) and a
**type**: skill, knowledge area or tool. A tool such as React or Aspen rolls up to its parent skill and never becomes a
skill itself.

Matching order (steps 1 and 2 are built; the alias table is `taxonomy/aliases.csv`, written by hand and reviewed):

1. Exact name.
2. Known alias.
3. Shared crosswalk id.
4. An embedding shortlist, from which the model picks out of the closed list.
5. No match: the phrase goes to a candidate queue.

Rules:

- Candidates are clustered and a person approves each new skill. The taxonomy is versioned.
- Skills are never merged on similarity alone. SQL and database management are related, not the same.
- A phrase is matched once and the decision is stored. Dataset tags are matched as distinct tags, never posting by
  posting, and only the frequent ones go to the model: the 1,000 most frequent Naukri tags cover 86% of all tag
  mentions, and the rest are left unmatched.
- Skills, topics and modules stay separate. This engine produces skills; expanding a skill into topics and modules is a
  separate pipeline.

## 7. Step 4: aggregation

- Evidence is grouped per skill, then by source class, then by **lineage** within the class. Sources that derive from
  one another count once: NBA outcomes and ABET criteria both follow the Washington Accord, and postings from one
  employer or one template are one voice.
- Each class gives one verdict per skill: its strongest verified stance.
- Authority is not a number attached to a source. It is a rank (defining, strong or supporting) set by the source class
  and the goal kind, in the table below.
- No products of decimal weights. One weak factor should not erase strong evidence.
- Evidence that applies to the whole goal builds a goal-level core once, at the start of the goal's loop. A variant run
  adds its own evidence and records only where it differs from that core.

## 8. Step 5: importance

Each kind has its own profile:

| Kind                     | Leading evidence                                                                                      | What necessity is built from                                                                        |
| ------------------------ | ----------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| role                     | No defining source. Strong: occupational frameworks, job postings, selection standards, expert panels | The five dimensions below                                                                           |
| exam                     | Defining: the official syllabus. Strong: past papers                                                  | Marks at stake                                                                                      |
| higher_studies           | Defining: programme admission requirements. Strong: the entrance-exam syllabus, faculty               | Stated requirement, tested at entrance, expected prior coursework, expert rating                    |
| research                 | Strong: graduate and qualifying-exam syllabi, research calls, faculty panel                           | Core in graduate syllabi, asked for in research calls, faculty rating                               |
| academic_track           | Strong: curriculum standards, graduate syllabi of the track, faculty panel                            | Core in the track's curriculum, assumed by its graduate courses, faculty rating                     |
| competition              | Defining: the official rules or syllabus. Strong: the problem archive                                 | In the official syllabus, frequency in the archive at the target rating, expert rating              |
| venture                  | No defining source. Strong: founder and investor panel, selection criteria                            | Competence framework, incubator and fund selection criteria, panel rating. Expect lower confidence. |

Weights are fixed for every kind, so no variant is skipped for want of them. All are starting values: `role` and
`exam` are calibrated in the first benchmark, the other kinds when their first variant is benchmarked.

**The numbers live in `taxonomy/goals.json`, not in code.** `kind_profiles` holds each kind's weights, its floor and
the exam's marks shares; `necessity_cutoffs` holds the 75/50/30 cut-offs. The engine reads them from there and
hard-codes none, so calibrating is an edit to that file. Before a batch starts it checks that every kind in use has a
profile and that each kind's weights sum to 100. A dimension's id in the file is its name below in lower case with
underscores. The tables below define each dimension and show the values of version 0.2.0 of the file.

### Role variants

| Dimension            | Weight | Computed from                                                                                                                                                                                                                                              |
| -------------------- | ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Task criticality     | 30     | Share of the role's core tasks that need the skill. Core tasks come from O\*NET's core-task flag; posting text is not read. The model proposes skill-to-task links from closed lists; a person confirms them once per goal. |
| Explicit requirement | 25     | Strongest stance in frameworks and standards: requires 100, prefers 50, none 0.                                                                                                                                                                            |
| Tested in selection  | 20     | Share of selection evidence (test patterns, hiring guides, interview reports) in which the skill is tested.                                                                                                                                                |
| Market prevalence    | 15     | Share of the variant's postings in the job datasets that list it, taken at the lower end of its 95% interval. Tags do not separate required from preferred.                                                                                                                               |
| Expert rating        | 10     | The panel's content validity ratio, rescaled. Left out until a panel exists.                                                                                                                                                                               |

Necessity (0 to 100) is the weighted mean over the dimensions that have data. A dimension with no data is dropped and
the rest renormalised; the gap is recorded and lowers confidence.

The first real run showed that the mean alone gives wrong answers, so three rules were added. Their numbers are in
`goals.json` with the weights:

- **Posting shares go through a curve.** A posting carries about eight tags, so even a skill most jobs need is listed
  in well under half of them. The share of postings is mapped to a score: 3% is 30, 10% is 50, 25% is 75, 60% is 100.
- **One dimension can carry a skill when the others are silent** (`alone`). Hiring guides and curricula do not mention
  Git or web development, and a plain mean would let that silence erase what half the postings ask for. Necessity is
  the higher of the weighted mean and the strongest dimension on its own, which is capped: selection 80, postings 70,
  task criticality 70, explicit requirement 45. A profile that has data for only one dimension is capped the same way.
- **A count implies a stance.** A posting count has no wording, so a record whose score reaches the MUST cut-off counts
  as `requires`, and one that reaches the SHOULD cut-off as `prefers`.

| Necessity | Label                              |
| --------- | ---------------------------------- |
| 75 to 100 | MUST                               |
| 50 to 74  | SHOULD                             |
| 30 to 49  | COULD                              |
| Below 30  | Kept as a candidate, not published |

### Exam variants

- A skill outside the official syllabus is excluded, unless it enters as a prerequisite (section 12).
- Skills are ranked by marks at stake: the share of marks on the skill across the last five papers, with the official
  pattern used wherever it fixes a share.
- MUST is the set of skills that together carry the first 70% of marks, SHOULD the next 20%, COULD the rest.
- Here importance means priority by marks. Everything in the syllabus can still be asked.
- An exam has no weights, because marks decide. The necessity score is the skill's share of marks, scaled so the
  largest share is 100. The label comes from the 70% and 20% rule above, not from the 75/50/30 cut-offs.

### Other kinds

Necessity is computed as for role variants: the weighted mean over the dimensions that have data, with the same
cut-offs.

| Kind           | Dimension                      | Weight | Computed from |
| -------------- | ------------------------------ | ------ | ------------------------------------------------------------ |
| higher_studies | Tested at entrance             | 35     | Share of the programme's entrance evidence (exam syllabus, past papers, interview formats) in which the skill is tested. Where the exam publishes marks: the skill's share of marks, scaled so the largest share is 100. |
|                | Stated requirement             | 30     | Strongest stance in the admission requirements: requires 100, prefers 50, none 0. |
|                | Expected prior coursework      | 25     | Share of the sampled programmes whose prerequisites or first-term courses assume the skill. |
|                | Expert rating                  | 10     | The faculty panel's content validity ratio, rescaled. Left out until a panel exists. |
| research       | Core in graduate syllabi       | 40     | Share of the sampled graduate and qualifying-exam syllabi of the area that treat the skill as core. An elective topic counts half. |
|                | Asked for in research calls    | 35     | Share of research-group, internship and doctoral admission calls that require it. A preferred mention counts half. |
|                | Faculty rating                 | 25     | The faculty panel's content validity ratio, rescaled. Left out until a panel exists. |
| academic_track | Core in track curriculum       | 45     | Strongest stance in the curriculum standards and the institute's courses for the track: core 100, elective 50, none 0. |
|                | Assumed by graduate courses    | 35     | Share of the sampled graduate syllabi of the track that list the skill as a prerequisite or an opening topic. |
|                | Faculty rating                 | 20     | The faculty panel's content validity ratio, rescaled. Left out until a panel exists. |
| competition    | Frequency in the archive       | 50     | Share of archive problems, or of past accepted projects, at the target rating that need the skill, scaled so the most frequent skill is 100. |
|                | In the official syllabus       | 35     | Stance in the official syllabus or rules: included 100, optional 50, absent 0. A topic the syllabus excludes is not published. |
|                | Expert rating                  | 15     | The panel's content validity ratio, rescaled. Left out until a panel exists. |
| venture        | Selection criteria             | 40     | Share of the sampled incubator, accelerator and fund criteria that assess the skill. |
|                | Competence framework           | 30     | Strongest stance in the competence frameworks: a named competence 100, mentioned 50, absent 0. |
|                | Panel rating                   | 30     | The founder and investor panel's content validity ratio, rescaled. Left out until a panel exists. |

How the weights were set:

- **The evidence closest to selection or admission weighs most:** the entrance test, the contest archive, the
  selection criteria. Research and study tracks have no single test, so their syllabi lead.
- **A panel weighs 10 to 15 where harder evidence exists and 20 to 30 where it does not** (research, academic track,
  venture).
- **No panel exists today, so every panel dimension is dropped and the rest renormalised.** Research, for example,
  runs on syllabi at 53% and calls at 47%.
- **`academic_track` has its own profile** because the registry has no selection or call evidence for a study track,
  only curricula and graduate syllabi.

### Rules for every kind

- **MUST gate.** A MUST is published only with (a) one direct, verified `requires` record from a defining or strong
  class and (b) support from a second independent class. A defining source passes the gate alone. Without the gate the
  row keeps its label, stays `proposed` and is flagged `needs_corroboration`.
- **Selection floor.** A skill tested in at least half of a variant's selection or entrance evidence, and required or
  preferred by a second source class, has necessity at least 75, whatever the weighted mean says. Selection is a gate, not one voice among five: data structures are in
  3.2% of Naukri postings, and failing that round still means no offer. Applies to `role` and `higher_studies`.
- **Borderline.** A score within 5 points of a cut-off is flagged, and the reviewer decides.
- **Under-researched.** A skill supported by one class while other expected classes are still uncollected is flagged,
  not demoted.

## 9. Step 6: proficiency

Importance says whether a skill is needed. Proficiency says how well. They are inferred separately; MUST at level 3 is
normal.

One scale, each level defined by what the student can do and by the evidence that proves it:

| Level | Name      | The student can                                                        | Proved by                                                                     | Report scale |
| ----- | --------- | ---------------------------------------------------------------------- | ----------------------------------------------------------------------------- | ------------ |
| 1     | Awareness | Recognise the terms and explain the basic ideas                        | Recall questions; a completed introductory course                             | 1 Aware      |
| 2     | Basic     | Solve standard problems with guidance                                  | Untimed standard exercises; a course grade supports at most this level        | 2 Apply      |
| 3     | Competent | Solve typical unseen problems of the target independently, at its pace | Timed tests, coding problems with hidden tests, multi-step numerical problems | 3 Analyse    |
| 4     | Advanced  | Handle complex or combined problems, and design and defend a solution  | Project checkpoints with questioning, design reviews, mock interviews         | 4 Create     |
| 5     | Expert    | Produce original work on open problems                                 | Externally judged work: research output, top contest results                  | none         |

Level 5 means original work, not organisational seniority, so it is a realistic target only for research and
competition variants. The target is always the level needed at selection or entry, not at career peak.

Where the level comes from, strongest evidence first:

1. **What selection actually tests**: the difficulty of past papers, interview problems and contest problems.
2. **Frameworks that state levels**: O\*NET level ratings, SkillsFuture proficiency levels, certification syllabi that
   mark the cognitive level examined, curriculum outcome verbs.
3. **Expert standard-setting**: the panel states what a just-acceptable candidate must be able to do.
4. **Wording in job postings** ("strong", "familiarity with"): a tie-break only.

Rules:

- Each source scale gets one crosswalk table to the five levels, written once, reviewed and versioned. The model never
  converts a number.
- Each class contributes one mapped level. The result is their weighted median: weight 3 for defining, 2 for strong and
  1 for supporting evidence, halved when the evidence is not direct.
- With no level signal at all, the level is set from the generic scale and marked `estimated`, pending expert review.
- Every skill gets its own behavioural anchors for the five levels, written from the evidence and checked by faculty.
  These anchors are what assessment later tests.

## 10. Step 7: confidence

Confidence means how likely the answer is to survive new evidence. It is computed twice, once for the importance label
and once for the level, from four measured parts (each 0 to 1):

| Part       | Importance                                                                                                                    | Proficiency                                           |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| Stability  | Share of re-runs, each leaving one source class out, in which the label does not change. A defining source is never left out. | The same, for the level                               |
| Coverage   | Classes with evidence, out of the classes the kind profile expects                                                            | Classes that gave a level signal, out of two          |
| Agreement  | Share of classes whose stance points the same way as the label                                                                | Share of mapped levels within one level of the result |
| Directness | Share of evidence that is direct                                                                                              | The same                                              |

```
confidence = 40 x stability + 20 x coverage + 20 x agreement + 20 x directness
```

**These numbers live in `taxonomy/goals.json`, not in code**, under `confidence`: the four weights, the three caps
and the bands. The engine reads them from there and checks before a batch that the weights sum to 100. The values
shown in this section are those of version 0.2.0 of the file.

Caps:

- At most 49 when a single class supports the row and none is a defining source.
- At most 69 until a person has checked the evidence.
- Proficiency confidence at most 29 when the level is `estimated`.

Overall confidence is the lower of the two, not their average.

| Confidence | Reading               |
| ---------- | --------------------- |
| 85 to 100  | Strong evidence       |
| 70 to 84   | Good evidence         |
| 50 to 69   | Moderate evidence     |
| 30 to 49   | Weak evidence         |
| Below 30   | Insufficient evidence |

These bands are working labels. They become meaningful only after the benchmark shows that each band is confirmed by
experts more often than the one below it.

## 11. Step 8: reason and output

The reason is assembled from the row's evidence: which classes support the skill, the strongest requirement, what sets
the level, and any flag. The model may reword it. A check rejects any sentence that has no evidence id behind it.

A batch writes one document. It mirrors `goals.json`, with the skills under each variant:

```json
{
	"taxonomy_version": "0.1.0",
	"registry_version": "0.1.0",
	"generated_at": "2026-11-19",
	"variants": { "done": 1, "skipped": 1, "failed": 0 },
	"goals": [
		{
			"goal_id": "sde",
			"variants": [
				{
					"variant_id": "sde_entry_level",
					"kind": "role",
					"run_status": "done",
					"missing_classes": ["expert_judgement"],
					"skills": [
						{
							"skill_id": "dsa",
							"skill_name": "Data structures and algorithms",
							"importance": "MUST",
							"necessity_score": 89,
							"required_proficiency": 3,
							"proficiency_basis": "evidence",
							"confidence": { "overall": 79, "importance": 93, "proficiency": 79 },
							"flags": [],
							"status": "proposed",
							"reason": "Algorithmic foundations are core in the computing curriculum [EV_001] and required in most coded postings [EV_002]. Level 3 because campus coding tests set unseen timed problems [EV_003].",
							"evidences_supported": [
								{
									"evidence_id": "EV_001",
									"source_id": "acm_cs2023",
									"class": "curriculum_standard",
									"stance": "requires",
									"supports": ["relevance", "importance"],
									"locator": "Knowledge area AL",
									"quote": null
								}
							]
						}
					]
				},
				{
					"variant_id": "sde_open_source",
					"kind": "competition",
					"run_status": "skipped",
					"run_note": "no data for any competition dimension: its sources are in the specific tier",
					"skills": []
				}
			]
		}
	]
}
```

The numbers in this example are illustrative, not measured. `run_status` is `done`, `skipped` or `failed`; a variant
that is not `done` has no skills and carries a `run_note` with the reason. `flags` can hold `borderline`,
`needs_corroboration`, `under_researched`, `estimated_level` and `derived_prerequisite`. `status` moves from `proposed`
to `validated` when a named reviewer accepts the row.

## 12. Checks before publishing

- **Prerequisites.** Job postings rarely name prerequisites. Each published skill pulls in its prerequisites from the
  prerequisite graph as rows flagged `derived_prerequisite`.
- **MUST budget.** If the MUST skills take more than about 60% of the planned effort, the profile is flagged for review.
- **Sibling consistency.** A variant that differs from its goal's core by more than one level or one importance class on
  a core skill is flagged. This is checked when the goal's loop ends and all its variants are scored.
- **Review queue.** Borderline, uncorroborated, under-researched and estimated rows go to the reviewer with their
  evidence.

## 13. How we know it works

Benchmark variants:

| Use         | Variants                                                                                 |
| ----------- | ---------------------------------------------------------------------------------------- |
| Calibration | `sde_entry_level`, `ai_ml_ml_engineer`, `upsc_cse`, `chemical_core_graduate_trainee`     |
| Held out    | `sde_backend`, `ai_ml_data_scientist`, `finance_financial_analyst`, `chemical_core_gate` |

A batch covers every variant in `goals.json`; only these eight are compared with expert labels.
Weights and cut-offs are tuned on the calibration variants only. The held-out variants are compared once, after tuning
ends.

Protocol:

- Experts first list the skills unaided, then review the system's output. Without the unaided list, recall cannot be
  measured.
- The benchmark panel is separate from the panel used as evidence, or the run is scored with the expert dimension off.
- Agreement between experts is measured first. It is the ceiling for agreement between the engine and experts.
- The same model, asked directly for a skill list, is the baseline the pipeline has to beat.
- Panel votes are scored with the content validity ratio. A panel under eight needs unanimity; at eight, seven must
  agree.

| Metric                 | What it measures                                                  |
| ---------------------- | ----------------------------------------------------------------- |
| Extraction precision   | Share of extracted claims the source really supports              |
| Skill precision        | Share of suggested skills that are relevant                       |
| Skill recall           | Share of the experts' unaided skills that the engine found        |
| Importance agreement   | Macro-F1 and per-class precision and recall against expert labels |
| Proficiency error      | Mean absolute error and weighted kappa against expert levels      |
| Evidence precision     | Share of cited evidence that supports the row it is cited for     |
| Confidence calibration | Whether higher bands are confirmed more often                     |
| Stability              | How much the profile changes when one source class is removed     |

## 14. Storage

**For now everything is kept as JSON files under `apps/kb/data`, and Postgres is deferred.** The design below stays
as the later target; its tables map to files like this:

| Table in the design          | File now                                                        | In git |
| ---------------------------- | --------------------------------------------------------------- | ------ |
| `documents`                  | `data/manifest.json`: each file with its link, size, hash, date | Yes    |
| Original files               | `data/raw/<source_id>/`                                         | No     |
| `evidence`                   | `data/evidence/<source_id>.jsonl`, one record per line          | Yes    |
| `runs`, `requirements`       | `data/out/profiles.json`, the output document of section 11     | Yes    |
| Candidate queue              | `data/reports/datasets.json`: the most frequent unmatched tags  | Yes    |
| Claims before checking       | `data/claims/<source_id>.jsonl`: phrase, stance and quote       | Yes    |
| Pinned documents             | `taxonomy/documents.json`; their text in `data/raw/documents/`  | List only |
| `reviews`                    | Not kept yet                                                    |        |

A new batch overwrites `profiles.json`; git keeps the earlier versions.

Everything the engine reads and writes is stored in the project's PostgreSQL, in its own schema, `competency`. The
report already plans tables called `goals`, `evidence` and `sources` with other meanings (a student's chosen goals, the
student evidence ledger, provenance), and a separate schema keeps the names apart.

The chain from goal to skill, and from each output row back to its sources:

```
goals -> variants -> runs -> requirements -> skills -> skill_edges -> skills
                             requirements -> requirement_evidence -> evidence -> documents -> sources
          batches -> runs
```

### Reference tables, loaded from files in `taxonomy/`

| Table         | One row is                         | Main columns                                                                                              |
| ------------- | ---------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `goals`       | A goal                             | `goal_id`, name, description                                                                              |
| `variants`    | A variant of a goal                | `variant_id`, `goal_id`, name, `kind`, `depth`, description                                                        |
| `sources`     | A registry source                  | `source_id`, `class`, `region`, `access`, `tier`, `acquisition`, `lineage`, `url`, `answers`, `goals`, `variants` |
| `skills`      | A node of the canonical taxonomy   | `skill_id`, name, description, `type`, anchors for the five levels                                        |
| `skill_refs`  | Another name or id for a skill     | `skill_id`, `scheme` (alias, esco, onet, cs2023, gate), `value`. Unique on scheme and value.              |
| `skill_edges` | A directed link between two skills | `from_skill_id`, `to_skill_id`, `relation` (prerequisite, broader), reviewer                              |

### Collected tables

| Table       | One row is                       | Main columns                                                                                                                                     |
| ----------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `documents` | One fetched or supplied document | `document_id`, `source_id`, link, `fetched_at`, `sha256`, version, `lineage` where it differs from the source's, extracted text                  |
| `evidence`  | One claim taken from a document  | `evidence_id`, `document_id`, `skill_id`, the phrase as written, locator, quote, `stance`, level signal and its scale, span verified, checked by |

### Produced tables

| Table                  | One row is                                 | Main columns                                                                                                                                                                            |
| ---------------------- | ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `batches`              | One pass over the whole `goals.json`       | `batch_id`, started and finished at, hash of `goals.json`, the taxonomy, registry and profile versions, counts of variants done, skipped and failed                                     |
| `runs`                 | One goal core or one variant in a batch    | `run_id`, `batch_id`, `goal_id`, `variant_id`, `base_run_id`, `run_status`, `run_note`, `missing_classes`, `published`                                                                  |
| `requirements`         | One output row: a skill needed in a run    | `requirement_id`, `run_id`, `skill_id`, importance, necessity score, required proficiency and its basis, the three confidence values, flags, `status`, reason. Unique on run and skill. |
| `requirement_evidence` | One piece of evidence behind a requirement | `requirement_id`, `evidence_id`, `directness`, `supports`                                                                                                                               |
| `reviews`              | A reviewer's decision on a requirement     | `requirement_id`, reviewer, decision (accept, change, reject), the values the reviewer set, note, date                                                                                  |

### Rules

- **Files stay the source of truth for reference data.** Goals, variants, the registry and the skill taxonomy are files
  in `taxonomy/`, versioned in git and loaded at start-up; the tables exist so that joins and foreign keys work. Kind
  profiles are part of `goals.json`, level crosswalks are files there too, and each batch records the versions it used.
- **A batch is one pass over `goals.json`.** It adds one `batches` row, and one `runs` row for each goal core and each
  variant, including the variants that were skipped or failed.
- **Nothing is overwritten.** Documents and evidence are only added. A new batch adds new `runs` rows. A reviewer's
  change is a `reviews` row beside the engine's value, so both can be compared.
- **A variant needs evidence of its own.** A variant with only goal-wide evidence is skipped, with a note that the
  goal's core for its kind applies, instead of being given a copy of the core.
- **Goal core and variants.** A core run has no `variant_id`. A variant run points to its core run through
  `base_run_id` and stores only the rows that differ from it (section 7), so a core skill is reviewed once and not once
  per variant. A view, `variant_profiles`, returns the full list for a variant.
- **Published.** At most one run per variant is marked `published`. It is exported as seed files in the format of the
  report's Appendix B, so the product never reads these tables directly.
- **Candidate queue.** An evidence row with no `skill_id` is in the candidate queue (section 6). No separate table.
- **Directness sits on the link**, not on the evidence row: the same claim is direct for one variant and adjacent for
  its sibling.
- **Copy limits.** Where a source's terms bar copying, the document text and the quote stay empty; the hash and the
  locator remain (section 5).
- **Original files** are kept on disk under their hash. The table holds the extracted text.
- **No graph database.** Walking prerequisites is a recursive query on `skill_edges`. The report's engineering section
  rules out a graph database; a read-only export for graph viewing can be added later without changing the store.

## 15. What has to exist first

- **Canonical taxonomy** with node types, aliases, crosswalk ids and five-level anchors per skill.
- **Registry**: four new fields. `lineage`, so derived sources count once; `acquisition` (section 5); `tier`
  (section 4); and, for a `search` source, the pinned document links per goal. `tier` and `acquisition` are in the
  registry, and the three job datasets are added as `job_postings` sources. Version and fetch date are recorded on
  each document, not in the registry.
- **`goals.json`**: an optional `depth` on a variant, `core` by default.
- **Kind profiles**: the weights of section 8 as data. Done: they are in `goals.json` under `kind_profiles`.
- **Level crosswalk tables**, one per source scale.
- **Postgres schema**: deferred. JSON files are the store of record for now (section 14).
- **Panels**: faculty and industry for evidence, a separate one for the benchmark.

Collection needs one tool per `acquisition` value: API connectors for O\*NET and ESCO, page fetch, PDF and document
parsing, and web search. A vector index is useful only for retrieval inside long text sources and for the normalisation
shortlist. The crawler's cache, model client and span check can be reused.

## 16. Build order

| Phase | What to build                                                                        |
| ----- | ------------------------------------------------------------------------------------ |
| 1     | Canonical taxonomy for the two deep goals, with types and crosswalks                 |
| 2     | Registry `lineage`, `acquisition` and `tier` fields with the reviewed core, kind profiles, the Postgres tables, the dry run |
| 3     | Structured adapters: O\*NET, ESCO, the job datasets, GATE syllabus and past papers   |
| 4     | Text extraction with span verification, and its precision check                      |
| 5     | Normalisation and the candidate queue                                                |
| 6     | The batch loop over `goals.json`, with importance for every kind. Checked first on `sde_entry_level` and the chemical core variants |
| 7     | Level crosswalks, skill anchors and proficiency inference                            |
| 8     | Confidence by leave-one-class-out                                                    |
| 9     | Expert benchmark, calibration, held-out test                                         |
| 10    | Calibration of the remaining kinds and goals                                         |

## 17. Open decisions

1. **Proficiency scale.** This plan uses 1 to 5; the report and the crawler use 0 to 4. Proposed: levels 1 to 4 map one
   to one and level 5 is added for original work. Confirm that, or drop to four levels.
2. **Level sources.** SFIA left the registry with the other registration-gated sources, and it is the framework with the
   most explicit level descriptions. Decide whether level evidence justifies re-admitting it.
3. **Panels.** Who, how many and when. The expert dimension and the whole benchmark depend on them.
4. **Postings for the other role goals.** The LinkedIn file covers every occupation, but only its chemical titles have
   been counted, and 85% of it is from the US. Decide whether it is good enough for `ai_ml`, `business`, `finance`,
   `consulting` and `mechanical_core`. A variant needs about 200 postings for a prevalence figure within 7 points.
5. **Starting numbers.** The dimension weights of every kind, the selection floor, the 75/50/30 cut-offs, the 70% and
   90% marks thresholds and the confidence weights are proposals to calibrate, not findings.
6. **Depth.** Which variants are marked `full`. Proposed: the variants of the two deep goals, `sde` and
   `chemical_core`.
7. **Reading cost.** Page counts are not measured, so there is no cost figure until the dry run exists.

## 18. References

- O\*NET scales and the core-task rule (relevance at least 67%, mean importance at least 3.0): https://www.onetonline.org/help/online/scales
- Campion et al. (2011), Doing competencies well: best practices in competency modeling. https://doi.org/10.1111/j.1744-6570.2010.01207.x
- Ayre and Scally (2014), Critical values for Lawshe's content validity ratio. https://doi.org/10.1177/0748175613513808
- Xiong et al. (2024), Can LLMs express their uncertainty? Models overstate their own confidence. https://arxiv.org/abs/2306.13063
- Nguyen et al. (2024), Rethinking skill extraction in the job market domain using large language models. https://arxiv.org/abs/2402.03832
- Moore et al. (2024), unreviewed model tags matched human tags for 35 to 56% of items. https://arxiv.org/abs/2405.20526
- Clavié and Soulié (2023), retrieve then re-rank for matching text to ESCO skills. https://arxiv.org/abs/2307.03539
- The team's earlier notes: `report/research-notes/skills-taxonomy.md`
