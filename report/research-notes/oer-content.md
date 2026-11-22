# OER, licences and the "content or no content" question

Research date: 2026-11-12. Not legal advice.

Method note: the shared web-search budget ran out after 4 searches, so everything else was done by opening primary pages directly. Pages that could not be opened are marked NOT OPENED and carry lower confidence.

## 1. Decisions in one screen

| Decision | Pick | Runner-up and why it lost |
|---|---|---|
| What to store per module | Metadata plus own-words descriptors (objectives, key terms, concept cards, 60-120 word abstract). No transcripts, no verbatim source text | Transcript chunks for RAG. Lost: NPTEL licence wording is ambiguous, OpenStax forbids LLM ingestion, organisers say "holds no content", and share-alike would attach to derived text |
| Where questions come from | Team-authored item bank built offline from concept cards, with parameterised numeric templates and deterministic graders | Runtime LLM generation from stored content. Lost: organisers require deterministic grading; licence exposure; latency and cost |
| External video | Plain link-out (new tab, deep link with timestamp). No iframes, thumbnails or CDN assets | Click-to-load youtube-nocookie iframe. Lost: adds third-party requests from the page for little gain while judges watch network traffic |
| Licence handling | Per-record `licence` + `usage_mode` (link_only / describe / adapt) enforced by a build-time lint | One blanket repository licence. Lost: BY-SA and BY-NC-SA sources cannot be merged into one adapted work |
| Metadata vocabulary | schema.org LearningResource / Course property names (LRMI) as JSON field names | IEEE LOM. Lost: heavy, XML-oriented; borrow only "difficulty" and "typical learning time" ideas |
| NPTEL credit | `credit_eligible` is true only if the course is on the institute's approved list held in seed data; credits come from an institute map, not from NPTEL's recommendation | Derive credits from weeks alone. Lost: NPTEL says the institution decides |
| ChemE primary spine | LearnChemE screencasts (CC BY-SA 4.0) + open textbooks, NPTEL as the credit-bearing layer | NPTEL as spine. Lost: 30-40 hour courses with coarse week-level structure and a licence footer that is internally inconsistent |
| SWE primary spine | Open Data Structures + Erickson Algorithms + OpenDSA + Missing Semester + CS50, with OSTEP link-only | freeCodeCamp / Odin as spine. Lost: web-dev heavy, weaker fit for placement DSA/OS/DBMS/CN |

## 2. Licence table (operative words quoted from the page opened)

| Resource | Licence (quoted) | Source opened | usage_mode |
|---|---|---|---|
| NPTEL (nptel.ac.in) | Footer: "Distributed under Creative Commons Attribution-ShareAlike CC BY - NC - SA" and "(c) - 2026 All rights reserved". Name says BY-SA, code says BY-NC-SA. Treat as BY-NC-SA (stricter reading) | https://nptel.ac.in/aboutus | link_only + describe |
| NPTEL transcripts | FAQ B10: "For certain online courses, the text transcription of the video material has been made available for free download." No separate licence | https://archive.nptel.ac.in/noc/noc_faq.html | link_only |
| NPTEL assignments | No explicit licence found on any page opened. Do not copy | same | link_only |
| SWAYAM | "(c) 2026 SWAYAM. All rights reserved." Terms of Use page NOT OPENED | https://swayam.gov.in/about | link_only |
| MIT OCW | "Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)". "Non-commercial use means that users may not sell, profit from, or commercialize OCW materials or works derived from them." AI section "Permitted Use of AI Training": allowed with attribution, non-commercial only, share-alike for derivative models. "Last Updated: 08/11/2026" | https://ocw.mit.edu/pages/privacy-and-terms-of-use/ | describe; adapt only with BY-NC-SA + attribution |
| OpenStax Chemistry 2e | "licensed under a Creative Commons Attribution-NonCommercial-ShareAlike 4.0 (CC BY-NC-SA) license". Also: "This book may not be used in the training of large language models or otherwise be ingested into large language models or generative AI offerings without OpenStax's prior written permission." | https://openstax.org/books/chemistry-2e/pages/preface | link_only. Never send text to the LLM |
| LibreTexts | Licence is per book/page, shown in the page footer ("shared under a ... license"). Bookshelf page itself: "shared under a not declared license". Legal page NOT OPENED (404) | https://eng.libretexts.org/Bookshelves/Chemical_Engineering | per book |
| LearnChemE | "This work is licensed under a Creative Commons Attribution-ShareAlike 4.0 International License" | https://learncheme.com/contact-us/ | describe; adapt allowed under BY-SA |
| Open Data Structures | "The book and accompanying source code are free" ... "released under a Creative Commons Attribution License" (link to CC BY 2.5 Canada) | https://opendatastructures.org/ | adapt |
| Erickson, Algorithms | Book: "Creative Commons Attribution 4.0 International license". "All other lecture notes are licensed under a more restrictive Attribution-NonCommercial-ShareAlike 4.0 International license." Asks for a link back | https://jeffe.cs.illinois.edu/teaching/algorithms/ | book: adapt; other notes: describe |
| OSTEP | No CC licence. "This book is and will always be free in PDF form". Instructors asked to "please just link to them directly" | https://pages.cs.wisc.edu/~remzi/OSTEP/ | link_only |
| Missing Semester | CC BY-NC-SA 4.0 covering "the website source code, lecture notes, exercises, and lecture videos" | https://missing.csail.mit.edu/license | describe |
| CS50x | "Attribution-NonCommercial-ShareAlike 4.0 International" | https://cs50.harvard.edu/x/license/ | describe |
| freeCodeCamp | Software: "licensed under the BSD-3-Clause license". Curriculum: README says only "copyright (c) 2014 freeCodeCamp.org"; no open licence named in the text returned; curriculum/LICENSE.md returned 404 | https://github.com/freeCodeCamp/freeCodeCamp | link_only (medium confidence) |
| The Odin Project | "This curriculum is licensed under the Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International License" | https://raw.githubusercontent.com/TheOdinProject/curriculum/main/license.md | describe |
| OpenDSA | "OpenDSA is distributed under an MIT open source license." RST modules, Exercises/, AV/ (JSAV), config/ per book | https://github.com/OpenDSA/OpenDSA | adapt |
| Runestone (pythonds) | NOT OPENED (403) | - | verify before use |
| Woolf, Chemical Process Dynamics and Controls | "shared under a CC BY 3.0 license" (U. Michigan), 14 chapters | LibreTexts page (URL in section 8) | adapt |
| Verret, Qiao, Barghout, Foundations of Chemical and Biological Engineering I (UBC) | "is shared under a CC BY-NC-SA 4.0 license" | LibreTexts mirror | describe |
| Lamm and Jarboe, Chemical Engineering Separations (Iowa State) | "is shared under a CC BY-NC 4.0 license" | LibreTexts mirror | describe |
| Wikibooks, Introduction to Chemical Engineering Processes | "Text is available under the Creative Commons Attribution-ShareAlike License; additional terms may apply." | https://en.wikibooks.org/wiki/Introduction_to_Chemical_Engineering_Processes | adapt under BY-SA |
| Holistic Numerical Methods (Kaw) | "Attribution-NonCommercial-NoDerivatives 4.0 International (CC BY-NC-ND 4.0)" | https://nm.mathforcollege.com/ | link_only. ND: never adapt |
| Lienhard, A Heat Transfer Textbook (6th ed, v6.00, 19 Apr 2024) | Not CC. "The authors grant you the right to download and print it for your personal use or for non-profit instructional use." | https://ahtt.mit.edu/ | link_only |

Things that changed recently and should be re-checked before submission: OpenStax AI-ingestion clause and NC-SA licence on Chemistry 2e; MIT OCW AI-training section (terms dated 08/11/2026); NPTEL footer wording; freeCodeCamp curriculum licence.

## 3. Compliance reasoning for stored text

Primary texts used: CC BY-NC-SA 4.0 legal code and the CC FAQ.

- Adapted Material = "material subject to Copyright and Similar Rights that is derived from or based upon the Licensed Material".
- NonCommercial = "not primarily intended for or directed towards commercial advantage or monetary compensation". The CC FAQ says the test is the use, not the type of user.
- ShareAlike: the adapter's licence "must be a Creative Commons license with the same License Elements, this version or later".
- Exceptions: "where Exceptions and Limitations apply to Your use, this Public License does not apply".
- CC FAQ: "Facts are not subject to copyright, nor are the ideas underlying copyrighted content."
- CC FAQ: collections are allowed; choosing a licence for the collection "does not change the license applicable to the original material".
- CC FAQ on linking: "In some countries, linking to copyrighted content doesn't require permission under copyright law." Jurisdiction-dependent.

Consequences by tier:

| Tier | What it is | Licence duty | Verdict |
|---|---|---|---|
| T0 | URL, title, author, institution, duration, week/lecture numbering, topic names | None beyond honest citation (facts) | Store freely |
| T1 | Objectives, key terms, concept cards and abstract written in the team's own words from the public syllabus and general domain knowledge | Likely none (ideas, not expression). Attribute anyway | Store. This is the recommended ceiling |
| T2 | Summary produced from a transcript or lecture notes (human or LLM) | Plausibly Adapted Material. If stored and shipped: attribute, mark changes, keep NC, license that text under the source's SA licence | Avoid. Allowed only for CC BY / BY-SA / MIT sources |
| T3 | Verbatim transcript, notes, assignment or problem text | Full licence compliance; for NPTEL assignments no licence found | Do not store |

Why T2 is avoided even though a student competition is non-commercial:
1. A question adapted from a BY-SA source (LearnChemE, Wikibooks) must be BY-SA; one adapted from a BY-NC-SA source (OCW, CS50) must be BY-NC-SA. An item drawing on both cannot satisfy both. Keeping the bank at T1 removes the problem.
2. OpenStax text must not go to an LLM at all, at build time or run time.
3. NPTEL's footer is contradictory and its assignments carry no stated licence.
4. The organisers' line is that the product holds no content of its own.

Rule for the question bank: every item is original, written against a concept card, and carries `aligned_module_ids` plus `source_refs` (where the concept is taught), never `copied_from`. Items adapted from a permissive source (Erickson's book, ODS, OpenDSA, Woolf) set `derived_from` and inherit attribution. License the team's own descriptors and items under CC BY-SA 4.0 so they stay compatible with the BY-SA sources.

## 4. Minimum content per module

Target 150-300 words of own text per module. 120 modules is about 36k words, a few hundred KB of JSON.

| Purpose | Fields |
|---|---|
| Recommend precisely | title, resource_id, position, url (+ start_seconds), learning_resource_type, time_required_min, educational_level, in_language, teaches[{skill_id, weight}], requires[{skill_id or module_id}], topic_tags, credit link |
| Generate and align questions | objectives (2-4, each with a Bloom verb and level), key_terms (5-12), concept_cards (3-8 atomic own-words statements: definition, governing equation, assumption, typical misconception), formula_refs with variable names and units for parameterised numeric items |
| Explain the choice | abstract (60-120 words, own words), quality signals (source authority, has_worked_examples, has_practice), and the deterministic match record computed at plan time (skill gap covered, prerequisites satisfied, level match, minutes vs weekly budget, licence/free flag) |

Concept cards are the bridge that lets questions "come from course content in the KB" without holding the content: the KB holds what the module teaches, not the lecture.

Embedding input = title + objectives + key_terms + abstract only, hashed and cached, with a lexical fallback when the embedding call fails.

## 5. Link versus embed

- Runtime constraint is on the service. A link the user clicks is the user's request. An iframe, thumbnail, web font or CDN script is fetched by the browser as soon as the page renders, without a click, and shows up in any network capture.
- Decision: link-out only, `target="_blank" rel="noopener noreferrer"`, deep links with `?t=` start times where the source supports it. No remote thumbnails; use bundled type icons.
- Since viewing happens off-site, "time spent" on a resource is self-reported (or timed from click to "mark done") and is weak evidence. Mastery evidence comes from the follow-up quiz, which fits the completed-versus-proficient distinction the brief demands.
- Link rot: check links offline at build time and store `last_verified`; never at runtime.

## 6. NPTEL / SWAYAM certification and credit

From the UGC (Credit Framework for Online Learning Courses through SWAYAM) Regulations, 2021, Gazette of India, 25 March 2021 (read from the PDF):
- 3(1)(f): "credit" ... "study effort for one credit means time required by a student to understand the contents equivalent to fifteen hours classroom teaching".
- 4(7): an institution "may allow only up to forty per cent. of the total courses, being offered in a particular programme in a semester" through SWAYAM. Note: courses, not credits.
- 5(2): internal assessment "with a maximum of thirty per cent. marks".
- 6(1): "The parent institution shall give the equivalent credit weightage".
- 3(1)(h): four quadrants; Quadrant II includes "transcriptions of video lectures"; Quadrant IV is "multiple choice questions, problems, quizzes, assignments and solutions".

From NPTEL:
- FAQ B21: "For 12 weeks/8 weeks/4 weeks courses, NPTEL recommends 3/2/1 credits respectively." and "It is upto your college/university how much credit should be given for each course."
- Pass: "Average assignment score (out of 100) >= 40" and final exam score >= 40/100. Score = 25% assignment + 75% proctored exam. Exam fee Rs 1000. E-certificates only.
- About page: "upto 40% of course credits can be obtained by taking courses on SWAYAM" (NPTEL's paraphrase; the regulation says courses).

One IIT's published policy as a worked example (IIT Guwahati notices of 29 Nov 2023 and 04 Aug 2025):
- 12 weeks (30 h) = 6 institute credits; 8 weeks (20 h) = 4; 4 weeks (10 h) = 2.
- Maximum 6 credits over the degree (12 for doctoral students).
- Only in lieu of departmental or open electives from a Senate-approved basket. "Compulsory Courses cannot be replaced with NPTEL-MOOCs."
- 2023: electives in the final semester cannot be replaced; 2025: a course already completed can be claimed in the final semester.
- No supplementary exam; a failed MOOC is repeated or replaced by an institute elective.
- Grade map: S>=90 AA; 80<S<90 AB; 71<S<=80 BB; 63<S<=71 BC; 55<S<=63 CC; 47<S<=55 CD; 40<=S<=47 DD; S<40 F.
The team must replace these numbers with its own institute's rules; the structure is what transfers.

Suggested fields:

```json
"credit": {
  "credit_eligible": true,
  "scheme": "NPTEL_SWAYAM",
  "duration_weeks": 12,
  "provider_recommended_credits": 3,
  "institute_credits": 6,
  "approved_basket_id": "CHE-ELEC-MOOC-2026",
  "substitutes_category": ["dept_elective", "open_elective"],
  "cannot_substitute": ["core"],
  "lifetime_cap_credits": 6,
  "per_semester_course_share_cap": 0.40,
  "pass_rule": {"assignment_min": 40, "exam_min": 40, "weights": {"assignment": 0.25, "exam": 0.75}},
  "grade_map_id": "moocs_default",
  "exam_fee_inr": 1000,
  "offered_in": ["Jan-Apr", "Jul-Oct"],
  "rule_source": {"doc_id": "RULE-017", "clause": "7", "retrieved": "2026-11-12"}
}
```

## 7. Metadata standard mapping

Use schema.org names so judges can see the lineage; keep it flat JSON.

| KB field | schema.org / LRMI | Note |
|---|---|---|
| teaches | LearningResource.teaches | skill ids with weights |
| assesses | LearningResource.assesses | on question items |
| requires | competencyRequired / AlignmentObject alignmentType "requires" | prerequisites |
| educational_level | educationalLevel | intro / intermediate / advanced, plus Bloom ceiling |
| time_required | CreativeWork.timeRequired | ISO 8601 duration (PT45M) |
| learning_resource_type | learningResourceType | video, textbook_chapter, problem_set, simulation |
| licence | CreativeWork.license | SPDX-style id + URL |
| credit_text | creditText | ready-made attribution line |
| is_part_of / position | isPartOf / position | resource -> module order |
| is_based_on | isBasedOn | for adapted items |
| abstract, keywords | abstract, keywords | own words |
| course_code, credits, prerequisites | Course.courseCode, numberOfCredits, coursePrerequisites | institute catalogue |
| difficulty, typical learning time | IEEE LOM 5.8, 5.9 (from memory, standard NOT OPENED) | only these two ideas borrowed |
| source, rights, date | Dublin Core | provenance block |

schema.org pages opened: LearningResource, Course, AlignmentObject. The DCMI LRMI terms page rendered empty; the LRMI landing page confirmed DCMI maintains it.

## 8. Resource shortlist

### Chemical engineering core (about 15 resources -> 120 modules)

| Area | Primary (module source) | Secondary | Modules |
|---|---|---|---|
| Material and energy balances | LearnChemE MEB screencasts (230+) | Wikibooks Intro to ChemE Processes (10 chapters); UBC Foundations (ch 1-4) | 14 |
| Thermodynamics | LearnChemE Thermo 1 (250+) and Thermo 2 (230+) | NPTEL course (credit layer) | 16 |
| Fluid mechanics | LearnChemE Fluid Mechanics (240+) | NPTEL | 13 |
| Heat transfer | LearnChemE Heat Transfer (130+) | Lienhard AHTT (link only) | 13 |
| Mass transfer and separations | LearnChemE Separations/Mass Transfer (140+) | Lamm and Jarboe (CC BY-NC) | 14 |
| Reaction engineering | LearnChemE Kinetics/Reactor Design (330+) | MIT OCW 10.37 (notes, problem sets and exams with solutions) | 15 |
| Process control | Woolf, Chemical Process Dynamics and Controls (CC BY 3.0, 14 chapters) | LearnChemE Process Control (75+) | 13 |
| Process design and economics | LearnChemE Process Design (70+) | UBC Foundations ch 6-8 (economics, green engineering, safety) | 10 |
| Numerical methods | LearnChemE Engineering Computing (190+) | Holistic Numerical Methods (link only, ND) | 12 |

A module = one topic cluster of 3-6 screencasts or one textbook section, 45-90 minutes, not a single 6-minute video and not a 12-week course.

URLs:
- https://learncheme.com/screencasts/
- https://eng.libretexts.org/Bookshelves/Industrial_and_Systems_Engineering/Chemical_Process_Dynamics_and_Controls_(Woolf)
- https://eng.libretexts.org/Bookshelves/Chemical_Engineering/Foundations_of_Chemical_and_Biological_Engineering_I_(Verret_Qiao_Barghout)
- https://eng.libretexts.org/Bookshelves/Chemical_Engineering/Chemical_Engineering_Separations%3A_A_Handbook_for_Students_(Lamm_and_Jarboe)
- https://ocw.mit.edu/courses/10-37-chemical-and-biological-reaction-engineering-spring-2007/
- https://en.wikibooks.org/wiki/Introduction_to_Chemical_Engineering_Processes
- https://nm.mathforcollege.com/ and https://ahtt.mit.edu/

Not confirmed: an MIT OCW 10.213 page (guessed URL returned 404); individual NPTEL chemical-engineering course pages (the course page is a client-rendered app that returned "Loading about course data..."; the downloads endpoint refused the connection).

### Software engineering

| Skill area | Resource | Licence | Role |
|---|---|---|---|
| Data structures | Open Data Structures | CC BY 2.5 CA | module spine, adaptable exercises |
| Algorithms | Erickson, Algorithms | CC BY 4.0 (book) | module spine, adaptable exercises |
| DSA practice | OpenDSA | MIT | exercise patterns and visualisations |
| Operating systems | OSTEP | free, not CC | link only; chapters map cleanly to modules |
| Tools / shell / git | Missing Semester | CC BY-NC-SA 4.0 | describe |
| Programming foundations | CS50x | CC BY-NC-SA 4.0 | describe |
| Web development | The Odin Project | CC BY-NC-SA 4.0 | describe |
| Web / JS practice | freeCodeCamp | software BSD-3; curriculum copyright only in text seen | link only |
| DBMS, networks, OOP | NPTEL courses | BY-NC-SA reading | link + credit layer |

DSA question bank without copyrighted problem sets: write original problems; adapt end-of-chapter exercises from Erickson (CC BY 4.0) and Open Data Structures (CC BY) with attribution; write own test cases. (That those books carry exercises is from general knowledge, not re-verified this session.)

## 9. Schema

```json
{
  "resource": {
    "id": "RES-LCE-THERMO1",
    "title": "...", "provider": "LearnChemE", "creator": "...",
    "url": "https://...", "learning_resource_type": "video_series",
    "in_language": "en", "educational_level": "intermediate",
    "time_required_total": "PT14H", "is_accessible_for_free": true,
    "licence": {"id": "CC-BY-SA-4.0", "url": "https://creativecommons.org/licenses/by-sa/4.0/",
                "verbatim": "This work is licensed under ...", "source_url": "https://learncheme.com/contact-us/",
                "checked_on": "2026-11-12"},
    "usage_mode": "describe",
    "ai_ingestion_allowed": true,
    "credit_text": "LearnChemE, University of Colorado Boulder, CC BY-SA 4.0",
    "credit": null,
    "maps_to_course_codes": ["CH2xx"],
    "provenance": {"retrieved_on": "2026-11-12", "extractor": "crawler@v3", "content_hash": "sha256:..."},
    "last_verified": "2026-11-12", "status": "active"
  },
  "module": {
    "id": "MOD-LCE-THERMO1-07", "resource_id": "RES-LCE-THERMO1", "position": 7,
    "title": "...", "url": "https://...", "start_seconds": 0,
    "time_required": "PT60M", "educational_level": "intermediate", "bloom_ceiling": "apply",
    "objectives": [{"text": "Apply ...", "bloom": "apply"}],
    "key_terms": ["fugacity", "..."],
    "concept_cards": [{"id": "CC-...", "kind": "equation", "text": "...", "variables": [{"sym": "P", "unit": "kPa"}]}],
    "abstract": "own words, 60-120 words",
    "teaches": [{"skill_id": "SK-THERMO-VLE", "weight": 0.7}],
    "requires": [{"skill_id": "SK-MEB-BASIC", "min_level": 0.6}],
    "has_worked_examples": true, "has_practice": false,
    "descriptor_origin": "team_authored", "descriptor_licence": "CC-BY-SA-4.0",
    "reviewed_by": "initials", "reviewed_on": "2026-11-20"
  },
  "item": {
    "id": "Q-...", "assesses": ["SK-THERMO-VLE"], "aligned_module_ids": ["MOD-..."],
    "concept_card_ids": ["CC-..."], "bloom": "apply", "difficulty_b": 0.4,
    "type": "numeric_param", "template": "...", "params": {"T": [300, 350, 400]},
    "answer_fn": "vle_bubble_p", "tolerance_rel": 0.02,
    "origin": "original", "derived_from": null, "licence": "CC-BY-SA-4.0"
  }
}
```

## 10. QA checklist

Licence and compliance
1. Every resource has licence.id, licence.url, verbatim quote, source_url, checked_on.
2. usage_mode is consistent with the licence: ND or no-licence or "all rights reserved" => link_only.
3. ai_ingestion_allowed=false resources never appear in any build-time prompt (lint on the build log).
4. No stored field longer than 25 consecutive words matches source text (spot check 10 percent).
5. Items with derived_from carry credit_text and a compatible licence; no item derives from two incompatible sources.
6. An attribution page lists every resource with title, author, source link and licence link.

Accuracy and completeness
7. Required fields non-null: url, time_required, educational_level, teaches (at least 1), objectives (at least 2), key_terms (at least 5).
8. Sum of module time_required is within 20 percent of the resource total.
9. Each of the 20-30 skills is taught by at least 3 modules and assessed by at least 4 items; no module teaches zero skills.
10. Second-person review of objectives against the actual resource for 100 percent of modules (5 minutes each).

Consistency
11. Prerequisite graph is acyclic; every `requires` id resolves.
12. position values are contiguous within a resource; no duplicate URLs.
13. Controlled vocabularies only (level, type, Bloom, licence id).
14. Near-duplicate modules across resources are linked as `alternative_of`, so the planner never assigns redundant content.

Currency and traceability
15. All URLs checked at build time (offline step); last_verified within 30 days of submission.
16. content_hash and extractor version recorded; re-crawl diff reviewed.
17. Credit rules cite rule document id and clause.
18. Institute anonymisation applied to codes but not to external resource names.

Runtime safety
19. Rendered pages make zero third-party requests (check in browser dev tools with the LLM proxy excluded).
20. Reset restores exactly the seed counts; admin-added resource appears in recommendations after re-processing.

## 11. Effort estimate: chemical-engineering core, 15 resources / 120 modules

| Task | Basis | Hours |
|---|---|---|
| Final resource selection and licence capture | 15 x 20 min | 5 |
| Structure extraction (playlist / TOC parsers on top of the existing crawler) | 4 source families | 14 |
| Module clustering and dedupe into 9 areas | 120 x 6 min | 12 |
| Objectives, key terms, concept cards, abstract (LLM draft offline for permitted sources, human edit) | 120 x 10 min | 20 |
| Skill and prerequisite mapping | 120 x 3 min + graph review | 10 |
| Items: about 110 for the 9 areas with answer functions | 110 x 15 min | 28 |
| Validation scripts and licence lint | once | 8 |
| Second-person review | 120 x 5 min | 10 |
| Total | | about 105 person-hours |

Two people for about 8 working days, or three for about one week. The SWE side is cheaper per module because the existing crawler already covers OCW/OSSU/NPTEL: about 50-60 hours for 80-100 modules.

## 12. Papers verified this session

- Kurdi, Leo, Parsia, Sattler, Al-Emari (2020). A Systematic Review of Automatic Question Generation for Educational Purposes. IJAIED 30, 121-204. 93 papers, 2015 to early 2019; little work on controlled difficulty and feedback. https://link.springer.com/article/10.1007/s40593-019-00186-y
- Scaria, Chenna, Subramani (2024). Automated Educational Question Generation at Different Bloom's Skill Levels using LLMs. AIED 2024. Five LLMs; quality varies by model; "automated evaluation is not on par with human evaluation". https://arxiv.org/abs/2408.04394
- Moore, Nguyen, Chen, Stamper (2023). Assessing the Quality of Multiple-Choice Questions Using GPT-4 and Rule-Based Methods. EC-TEL 2023. 200 MCQs, 19 item-writing flaws; rule-based found 91 percent of human-identified flaws, GPT-4 79 percent. https://arxiv.org/abs/2307.08161
- Guo, Kim, Rubin (2014). How Video Production Affects Student Engagement. L@S 2014. 6.9 million video sessions across four edX courses; "shorter videos are much more engaging". https://up.csail.mit.edu/other-pubs/las2014-pguo-engagement.pdf
- Yu et al. (2020). MOOCCube. ACL 2020, 3135-3142. Over 700 MOOC courses, 100k concepts, 8 million student behaviours. https://aclanthology.org/2020.acl-main.285/
- Pan, Li, Li, Tang (2017). Prerequisite Relation Learning for Concepts in MOOCs. ACL 2017, 1447-1456. +5.9 to 48.0 percent F1 over baselines on three Coursera datasets. https://aclanthology.org/P17-1133/

Not verified (publisher page blocked): the ASEE papers on LearnChemE screencasts. Not cited.

## 13. Open items

- NPTEL footer contradiction; ask NPTEL or stay link-only.
- freeCodeCamp curriculum licence.
- Runestone, LibreTexts legal page, SWAYAM Terms of Use, IEEE LOM, LRMI terms: not opened.
- The team's own institute rules for MOOC credit must replace the worked example.
- Whether judges treat browser-side iframes as "outbound calls": the recommendation avoids the question.
