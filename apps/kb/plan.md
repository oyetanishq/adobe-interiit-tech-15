# Goal variants and skills from job datasets

How `apps/kb` produces the variants of a goal and the skills each variant needs.

Status: plan. Its dataset steps (fetch, title rules, alias table, counts) are built in `src/kb/datasets.py` as part
of the full pipeline, which scores them by `plan-full-pipeline.md`; the scoring of section 6 here is not used.
Updated 2026-11-22. It replaces the multi-source pipeline, which is parked in
`plan-full-pipeline.md`.

## 1. What it produces

For two goals, `sde` and `chemical_core`:

- the variants of the goal, taken from the job titles in the data
- for each variant, its skills, each with an importance (MUST, SHOULD or COULD), a necessity score (0 to 100), a
  required level (1 to 5) and the evidence behind it

The other eight goals keep their hand-written variants and get no skills in this step. The source registry lists what
their skills will later be built from.

Everything is counted by code. No model is called, and the same input files always give the same output files.

## 2. Two kinds of evidence

Postings say what a job uses day to day. They do not say what the hiring test checks. In the 89,966 Naukri postings:

| Skill tag          | Share of postings |
| ------------------ | ----------------- |
| Any tag with "sql" | 27%               |
| JavaScript         | 20%               |
| Data structures    | 3.2%              |
| Algorithms         | 1.3%              |
| Operating systems  | 0.8%              |

Ranked by postings alone, data structures and algorithms would be optional. So each goal has two inputs:

| Evidence  | Answers                                  | Comes from                                                          |
| --------- | ---------------------------------------- | ------------------------------------------------------------------- |
| Postings  | Which roles exist and what each one uses | The three datasets in section 3                                     |
| Selection | What the hiring test or exam checks      | A small hand-written table per goal, each row linked to its sources |

**Rule: a skill tested in selection is MUST, however rarely postings mention it.** Failing the test means no offer.
Every other skill gets its importance from the share of postings that ask for it.

## 3. Data

| Dataset                                                                           | Goal            | Size                                     | Fields used                   | Licence      |
| --------------------------------------------------------------------------------- | --------------- | ---------------------------------------- | ----------------------------- | ------------ |
| Naukri jobs, software engineer file (Hugging Face, `muhammetakkurt`)              | `sde`           | 89,966 Indian postings, to December 2024 | Title, skill tags, experience | CC BY-NC 4.0 |
| IT job roles, skills and certifications (Hugging Face, `NxtGenIntern`)            | `sde`           | 207 roles                                | Skill list per role           | MIT          |
| 1.3M LinkedIn jobs and skills, `job_skills.csv` only (Kaggle, `asaniczka`)        | `chemical_core` | 1,296,381 postings, 2024                 | Job link, skill list          | ODC-By       |

- Only `job_skills.csv` is downloaded from the LinkedIn dataset (206 MB zipped). It is read as a stream and only the
  chemical rows are kept. The file has no title column, so the title and the country are read from the job link.
- Raw files stay out of git. A manifest records each file's link, download date, size and hash.
- Only counts and source links are stored, never posting text.

The selection tables are written by hand from two registry sources: employer hiring guides for `sde`, and the GATE
Chemical Engineering syllabus and past papers for `chemical_core`.

## 4. Method

1. **Fetch** the three files and write the manifest.
2. **Select postings** by title rules, with an exclude list for look-alike titles (for example "chemical dependency
   counsellor"). `sde` keeps postings that ask for at most 2 years of experience (34,652 in the file). `chemical_core`
   drops senior, lead and manager titles, because its file has no experience field.
3. **Assign variants** by title rules (section 5).
4. **Map tags to skills** with a hand-written alias table: the 300 most frequent tags per goal, which cover about 69%
   of all tag mentions in the Naukri file. A tool rolls up to its skill (Java and Python count as programming).
   Generic tags such as "development" are ignored. Existing skill ids are reused; a new id is added only when a
   frequent tag has no home.
5. **Count**, for each variant and skill, the share of the variant's postings that mention the skill.
6. **Score** importance and necessity (section 6).
7. **Set the level** (section 6).
8. **Write** the output files and the quality report (section 7).

## 5. Variants

- Every existing role variant of the two goals is tried with a title rule. It is kept only if enough postings match:
  200 for `sde` and 100 for `chemical_core`. Below that a share is uncertain by more than 7 and 10 points.
- `sde_entry_level` is every selected posting that asks for 0 or 1 year of experience (15,698 in the file), whatever
  its title.
- `chemical_core_graduate_trainee` is all selected chemical postings pooled. Only 92 titles in the file say intern,
  graduate or junior, which is too few to stand alone.
- Expected to pass, to be confirmed by the counts:

| Goal            | Variants                                                                                  |
| --------------- | ----------------------------------------------------------------------------------------- |
| `sde`           | Entry level, backend, frontend, full stack, mobile, DevOps, data engineer                 |
| `chemical_core` | Graduate trainee, process engineer, process safety, process control, operations, R&D      |

- Variants that fail the count are removed from `goals.json`. So are the exam, higher-studies, research and
  competition variants, which job data cannot describe. `chemical_core_gate` returns first, since its syllabus is
  already the chemical selection table.

## 6. Importance, necessity and level

**From postings.** Necessity rises in a straight line between these points:

| Share of the variant's postings | Necessity | Importance    |
| ------------------------------- | --------- | ------------- |
| 60% or more                     | 100       | MUST          |
| 25%                             | 75        | MUST          |
| 10%                             | 50        | SHOULD        |
| 3%                              | 30        | COULD         |
| Below 3%                        | none      | Not published |

**From selection.** A skill in the goal's selection table is MUST, with necessity
`75 + 25 x (documents that test it / documents in the table)`. A row enters the table only if an official syllabus
lists the skill or two independent documents test it. The table belongs to the goal and applies to every variant,
because every variant is an entry-level one.

**Final.** The higher of the two necessity values, and the importance of its band (75 MUST, 50 SHOULD, 30 COULD).

**Confirmation.** The IT job roles list has no stated source, so it never sets importance. It only marks a skill as
seen in a second place. A MUST that rests on postings alone is flagged for review.

**Level.** Postings carry no level, so it is estimated and marked `estimated`: 3 for MUST, 2 for SHOULD and COULD.

| Level | Name      | The student can                                                        |
| ----- | --------- | ---------------------------------------------------------------------- |
| 1     | Awareness | Recognise the terms and explain the basic ideas                        |
| 2     | Basic     | Solve standard problems with guidance                                  |
| 3     | Competent | Solve typical unseen problems of the target independently, at its pace |
| 4     | Advanced  | Handle complex or combined problems, and design and defend a solution  |
| 5     | Expert    | Produce original work on open problems                                 |

A course grade supports at most level 2.

## 7. Files

All in `apps/kb/taxonomy/`, all in git.

| File                    | Written by | Holds                                                                                        |
| ----------------------- | ---------- | -------------------------------------------------------------------------------------------- |
| `variant-rules.json`    | Hand       | Title rules per goal and variant, the exclude lists, the matching IT roles                   |
| `aliases.csv`           | Hand       | Tag, and the skill it maps to or `ignore`                                                    |
| `selection/<goal>.csv`  | Hand       | Skill, the documents that test it, their links                                               |
| `source-registry.json`  | Hand       | The 20 sources of section 8                                                                  |
| `goals.json`            | Code       | Variants of `sde` and `chemical_core` with their posting counts. Other goals unchanged       |
| `skills.csv`            | Code       | The skills in use                                                                            |
| `variant-skills.csv`    | Code       | One row per variant and skill: postings, share, tested by, necessity, importance, level, evidence, flags |
| `report.md`             | Code       | Postings per variant, share of tag mentions mapped, the most frequent unmapped tags, flagged rows |

The hand-written files are drafted once, reviewed by a person, and versioned. They are the only place judgement enters.

## 8. Source registry

Cut from 87 sources to 20. The two posting entries that had to be collected by hand are replaced by the datasets.

| Group            | Sources                                                                                                   | For                                           |
| ---------------- | --------------------------------------------------------------------------------------------------------- | --------------------------------------------- |
| Datasets (3)     | Naukri jobs, IT job roles, 1.3M LinkedIn                                                                  | `sde`, `chemical_core`                        |
| Selection (4)    | Employer hiring guides, GATE syllabus, GATE past papers, UPSC syllabus                                    | Both goals now; exams and placements later    |
| Frameworks (4)   | O\*NET, ESCO, India's qualification register, institute curriculum                                        | All role goals                                |
| Per goal (9)     | CS2023, AICTE model curriculum, UPSC past papers, GMAC recruiter survey, CFA body of knowledge, CMC consulting framework, EntreComp, accelerator criteria, SME Four Pillars | The other eight goals |

Each of the other eight goals keeps at least two sources.

## 9. Checks

- Two runs on the same raw files give byte-identical outputs.
- Every published row has a posting count or a selection document behind it.
- Data structures and algorithms are MUST for `sde_entry_level`; the core GATE subjects are MUST for every chemical
  variant.
- The report shows the share of tag mentions that are mapped, ignored and unmapped. The alias table is extended until
  unmapped mentions are under a third.
- A person reviews the alias table, the selection tables and each variant's skill list. Rows are `proposed` until then.

## 10. Known limits

- **Chemical data is not Indian.** Of 1,296,381 LinkedIn postings, 64 are from India and 5 of those are chemical. The
  chemical tools and practices reflect the US, UK, Canada and Australia, and are labelled so.
- **Chemical core subjects all score the same**, because the GATE syllabus lists them without marks. Counting marks in
  past papers would separate them.
- **Naukri is one snapshot** ending December 2024, and its licence is non-commercial with attribution.
- **Tags are what recruiters typed.** They are noisy and uneven between the two datasets (about 8 tags per Naukri
  posting, about 21 per LinkedIn posting), so the cut-offs in section 6 are starting values, tuned once on the two
  entry-level variants and then frozen.
- **"Process engineer" includes non-chemical manufacturing roles.** The exclude list reduces them; it does not remove
  them.
- **Levels are estimates**, not evidence.

## 11. Left out

Parked in `plan-full-pipeline.md`: claim extraction by a model, confidence scores, the Postgres evidence tables, expert
panels and the benchmark, and skills for the other eight goals.

The roadmap engine (`apps/recommendation-model-v1`) keeps its current 12-skill profile until the new profiles are
reviewed. New skills have no topics or modules yet.

## 12. Build order

| Step | What                                                                      |
| ---- | ------------------------------------------------------------------------- |
| 1    | `apps/kb` as a small Python package: fetch, manifest, stream filter       |
| 2    | Title rules and variants, with the count per variant                      |
| 3    | Alias table for `sde`, then `chemical_core`, with the coverage report     |
| 4    | Selection tables for both goals                                           |
| 5    | Scoring, output files, checks                                             |
| 6    | Registry cut to 20                                                        |
| 7    | Review, then switch the roadmap seed to the new profiles                  |

## 13. To confirm

1. The chemical profile is built from mostly non-Indian postings and labelled so.
2. Variants without enough postings, and the exam, higher-studies, research and competition variants, are removed for
   now.
3. Existing skill ids are reused.
4. Levels are estimated (MUST 3, others 2).
5. The roadmap engine switches over only after review.
6. The documents behind each selection table are named before the table is written.
