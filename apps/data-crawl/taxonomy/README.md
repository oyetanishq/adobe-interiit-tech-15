# Starter taxonomy (DRAFT, team-authored layer)

These files are the *competency layer* from the report (§4.1, §4.5, Appendix B). They are inputs to the crawler,
never outputs: the tagger chooses only from this closed list and cannot invent a skill or topic.

| File | What it is | Status |
|---|---|---|
| `skills.csv` | skill_id, domain, name, level_descriptors, crosswalk_ids, source_id | draft: 22 skills for the two deep goals |
| `topics.csv` | topic_id, skill_id, name, level, order | draft: 4-6 topics per skill |
| `goals.json` | goal profiles: skills with target_level, priority (MUST/SHOULD/COULD), weight | draft, thresholds from report §3.3 |
| `licences.csv` | licence_id, name, url, quoted_wording, checked_on, usage_mode | starting set from report §4.6 |
| `new-goals.json` | goals, their variants, and a plain list of skill ids per variant (ids follow `apps/kb/taxonomy/goals.json`) | draft, written from general knowledge, not checked against sources |
| `new-skills.csv` | skill_id, name, crawl: the 385 unique skills in `new-goals.json`; `name` is the phrase the link crawler searches | draft |

`new-goals.json` and `new-skills.csv` drive the link crawler (`datacrawl`). The four files above them drive the older
`datacrawl catalogue` pipeline.

Levels follow the report's single scale: 1 aware, 2 apply, 3 analyse, 4 create (0 = no evidence, never stored).
Crosswalk ids use ACM CS2023 knowledge-area codes for software skills and GATE-CH syllabus sections for chemical
engineering; cite them by code and title, they are not redistributed.

Replace the drafts with the team's reviewed taxonomy before seeding the product. Topic cards (`topic_cards.json`)
are written by the team and are not produced here.
