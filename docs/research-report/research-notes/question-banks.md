# Track: Openly licensed question banks, coding problems with tests, project idea sources

Research date: 2026-11-12. Every licence line below was read on the live page on that date unless
marked "not opened". Short quotes are verbatim. I am not a lawyer; this is engineering-grade
licence triage, not legal advice.

---------------------------------------------------------------------------------------------------

## 0. Decisions in one screen

1. Write the bank, do not copy it. About 80 percent of items should be ORIGINAL: LLM-drafted offline,
   human-verified, with the answer COMPUTED BY CODE (parametric template + frozen seed). Copy only
   from sources whose licence is CC0 / MIT / BSD / Apache-2.0 / CC BY.
2. Coding problems with tests: Exercism (MIT) is the backbone. 143 language-agnostic specs with
   canonical JSON tests, and the Python track ships 142 exercises each with a reference solution and
   a test file. Add MBPP-sanitized (CC BY 4.0, 427 hand-verified tasks) for warm-ups and write about
   10 original "DSA in a chemical-engineering story" problems.
3. CS fundamentals: OpenDSA (MIT) is the only large, permissively licensed MCQ/TF bank found
   (about 306 MCQ + 99 TF + 32 fill-in files by filename). Everything else that students usually
   reach for (OSTEP, MIT OCW, NPTEL, GATE, CS50, Runestone pythonds, CSES) is NC, SA, or all rights
   reserved: link to it, do not bundle it.
4. SQL: one database, Chinook (MIT-style licence), 30 original tasks, graded by result-set equality.
5. Chemical engineering core: there is NO permissively licensed problem bank. Build 28 parametric
   templates whose answers are computed with CoolProp, thermo, chemicals, fluids, ht, Cantera and
   python-control (all MIT/BSD, about 110 MB of wheels in total).
6. Aptitude: no clean open bank exists. Generate from 10-16 parametric templates.
7. Licence policy enforced by CI: bundle only {CC0, MIT, BSD, Apache-2.0, CC BY}; SA content only as
   a segregated optional pack; NC and all-rights-reserved content is a LINK in the resource
   catalogue, never a copied question.
8. Every item carries a provenance record (schema in section 8) and the build produces a Data Bill
   of Materials plus an attribution page for the admin panel.

Three things changed recently and will trip teams that work from memory:
- OpenStax moved its library from CC BY to CC BY-NC-SA (blog post dated 2026-04-22).
- nptel.ac.in now shows "CC BY-NC-SA" in the home-page footer while other pages on the same site
  still say "Attribution-ShareAlike".
- The DWSIM GitHub repo (DanWBR/dwsim) was archived on 2026-08-11; development moved to
  DanWBR/dwsim10 (GPL-3.0, v10.2.15 dated 2026-11-06).

---------------------------------------------------------------------------------------------------

## 1. Licence ground rules (what NC and SA mean for a bundled competition submission)

Operative text read:
- CC BY-NC-SA 4.0 legal code, https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.en
  - NonCommercial = "not primarily intended for or directed towards commercial advantage or
    monetary compensation."
  - Grant is an "irrevocable license to exercise the Licensed Rights", to "reproduce and Share the
    Licensed Material, in whole or in part, for NonCommercial purposes only."
  - Attribution (s.3(a)(1)(A)): retain "identification of the creator(s) of the Licensed Material",
    "a copyright notice;", "a notice that refers to this Public License;", "a notice that refers to
    the disclaimer of warranties;", "a URI or hyperlink to the Licensed Material to the extent
    reasonably practicable;" and (B) "indicate if You modified the Licensed Material".
  - ShareAlike (s.3(b)): the adapter's licence must "be a Creative Commons license with the same
    License Elements".
  - Adapted Material = "material subject to Copyright and Similar Rights that is derived from or
    based upon the Licensed Material".
- CC FAQ, https://creativecommons.org/faq/
  - "The CC licenses are irrevocable." (so a copy obtained under CC BY stays CC BY)
  - Collections: "You may choose a license for the collection, however this does not change the
    license applicable to the original material."
  - For BY-SA and BY-NC-SA material: "your adapter's license must be the same license as the
    license on the material you are adapting." (so one adapted item cannot be derived from both a
    BY-SA and a BY-NC-SA source)
  - NC: "CC's definition does not turn on the type of user".
- MIT OCW terms, https://ocw.mit.edu/pages/privacy-and-terms-of-use/ : "Determination of
  commercial vs. non-commercial purpose is based on the use, not the user."

Verdict table for a non-commercial student competition that ships seed data inside a Docker image:

| Licence family | Bundle verbatim? | Adapt/parametrise? | What it costs you |
|---|---|---|---|
| CC0 / public domain | yes | yes | nothing (keep a source note anyway) |
| MIT / BSD-2 / BSD-3 | yes | yes | ship the licence text + copyright line |
| Apache-2.0 | yes | yes | ship LICENSE, keep NOTICE, state changes |
| CC BY 2.5/3.0/4.0 | yes | yes | creator, licence link, source URI, "modified" flag per item |
| CC BY-SA 4.0, GFDL | yes, as a separate pack | yes, but the adapted items become BY-SA | pack must carry its own licence; cannot be merged with NC-SA text; restricts what rights you can hand to an organiser/sponsor |
| CC BY-NC / BY-NC-SA | legally within "NonCommercial" for the contest itself | adapted items become NC(-SA) for ever | fails "openly licensed" in the strict (Open Definition) sense; blocks any later commercial use or hand-over; do not bundle |
| "Free to read", no licence (OSTEP, GATE, USACO, Lienhard) | no | no | link only |
| Terms of service forbid copying (LeetCode, HackerRank) | no | no | never store their text |

Decision: bundle only rows 1-4. Row 5 only for an optional, clearly separated pack (I recommend
skipping it). Rows 6-8 become resource-catalogue entries (title, URL, licence, topic tags) which the
user opens by clicking. That is consistent with the organiser statement that the product "holds no
content of its own. It recommends content."

Runner-up policy ("NC is fine, we are students"): rejected. It is defensible for the demo itself, but
(a) if the competition rules give the organiser or a sponsor any right to reuse submissions, NC
content taints the bundle, (b) NC-SA forces every adapted item to stay NC-SA, (c) the brief says
"openly licensed", and a judge can ask.

---------------------------------------------------------------------------------------------------

## 2. (a) Programming / DSA problems with tests

| Source | Licence (operative words) | Licence URL | Size and format | NC/SA? | Use |
|---|---|---|---|---|---|
| Exercism problem-specifications | "The MIT License (MIT)", "Copyright (c) 2014, 2019, 2021 Exercism" | https://github.com/exercism/problem-specifications/blob/main/LICENSE | 152 exercise dirs, 143 with canonical-data.json, 13 deprecated, 135 active with tests (GitHub tree API, 2026-11-12). Files: description.md or instructions.md, metadata.toml (title, blurb, source, source_url), canonical-data.json (cases with uuid, description, property, input, expected) | no / no | PRIMARY. Convert canonical JSON to hidden tests |
| Exercism Python track | MIT (GitHub licence API) | https://github.com/exercism/python/blob/main/LICENSE | 142 practice exercises, each with .meta/example.py (reference solution) and *_test.py; 21 concept exercises | no / no | PRIMARY. Ready-made Python tests and reference solutions |
| MBPP | "License: cc-by-4.0" | https://huggingface.co/datasets/google-research-datasets/mbpp | 974 tasks (train 374 / test 500 / validation 90 / prompt 10); hand-verified sanitized subset 427. README: "around 1,000 crowd-sourced Python programming problems, designed to be solvable by entry level programmers"; "Each problem consists of a task description, code solution and 3 automated test cases." Fields: task_id, text, code, test_list, test_setup_code, challenge_test_list | no / no | SECONDARY: 15 warm-up items from the sanitized subset. Only 3 asserts per task: add tests |
| HumanEval | "The MIT License", "Copyright (c) OpenAI" | https://github.com/openai/human-eval/blob/master/LICENSE | 164 hand-written problems: prompt, canonical_solution, test, entry_point | no / no | optional. Function-completion style, weak tests (see EvalPlus) |
| EvalPlus (HumanEval+, MBPP+) | Apache-2.0 (code) | https://github.com/evalplus/evalplus | adds about 80x more tests to HumanEval | no / no | use the idea (test adequacy), optional data |
| ClassEval | MIT | https://github.com/FudanSELab/ClassEval | 100 class-level Python tasks with unit tests, about 500 person-hours | no / no | optional OOP coding tasks |
| CRUXEval | MIT (repo archived) | https://github.com/facebookresearch/cruxeval | 800 short Python functions with input/output pairs | no / no | idea source for "predict the output" items; better to generate your own |
| TheAlgorithms/Python | MIT | https://github.com/TheAlgorithms/Python | reference implementations "for education" | no / no | reference solutions and oracles for original problems |
| OpenDSA | "Distributed under the MIT License", "Copyright (c) 2011-2025 - Ville Karavirta and Cliff Shaffer" | https://github.com/OpenDSA/OpenDSA/blob/master/MIT-license.txt | Exercises/ has 2,197 files, of which 1,650 are HTML exercise files, in 30 topic folders (HTML files per folder: Sorting 147, AlgAnal 75, List 72, Hashing 47, Binary 32, Design 31, Graph 30 ...). By filename over the 1,597 topic-folder HTML files: about 306 MCQ, 99 TF, 32 FIB, 84 PRO, 260 Summ (GitHub tree API, 2026-11-12) | no / no | PRIMARY for DS&A concept MCQ. Khan-exercise HTML: p.question, div.solution, ul.choices, div.hints |
| APPS | "MIT License", "Copyright (c) 2021 Dan Hendrycks" | https://github.com/hendrycks/apps/blob/main/LICENSE | 10,000 problems, 131,777 tests, 232,421 solutions; intro 3,639 / interview 5,000 / competition 1,361 | label says no / no | DO NOT BUNDLE. Paper: curated "from open-access sites ... including Codewars, AtCoder, Kattis, and Codeforces". The MIT label does not clear upstream rights |
| CodeContests (DeepMind) | code Apache-2.0; "All non-code materials ... CC BY 4.0" | https://github.com/google-deepmind/code_contests | about 13k training problems, 3 GiB riegeli; sources Aizu, AtCoder, CodeChef, Codeforces, HackerEarth via CodeNet / description2code; repo archived | label says no / no | DO NOT BUNDLE. Same upstream-rights problem, and far too big |
| CSES Problem Set | "The license of the problem set is Creative Commons BY-NC-SA 4.0." | https://cses.fi/problemset/text/2433 | "The current collection has 400 problems" | NC + SA | link only |
| Project Euler | "Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)"; "problems must not be used for commercial purposes." | https://projecteuler.net/copyright | "The problems archives table shows problems 1 to 1008."; single numeric answer each | NC + SA | link only. Requested credit: "The following problem is taken from Project Euler." |
| Advent of Code | "Please don't. Advent of Code is free to use, not free to copy." | https://adventofcode.com/about | yearly puzzles | not licensed | link only |
| Rosetta Code | footer "Content is available under GNU Free Document License 1.3 unless otherwise noted."; the Copyrights page (an old revision was served) says GFDL v1.2 | https://rosettacode.org/wiki/Rosetta_Code:Copyrights | "Rosetta Code currently has 1,363 tasks, 423 draft tasks, and is aware of 1,023 languages" | copyleft (GFDL) | link only: GFDL needs the full licence text shipped and is awkward for short items |
| Kattis | per problem. Package format values: "unknown" ("In practice means that the problem can not be used."), "public domain", "cc0", "cc by", "cc by-sa", "educational", "permission" | https://kattis.com/problem-package-format/spec/legacy.html | open.kattis.com problem "hello" shows a "Public Domain" badge | varies | link only unless you check each problem; not worth the week |
| USACO | no licence or reuse statement found on the contests page | https://usaco.org/index.php?page=contests | historical problems with solutions | none stated = all rights reserved | link only |
| CS50 problem sets | "Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)" | https://cs50.harvard.edu/x/license/ | C/Python/SQL psets with check50 | NC + SA | link only |
| Runestone "Problem Solving with Algorithms and Data Structures" | "Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International License." | https://github.com/RunestoneInteractive/pythonds | interactive book with self-check questions | NC + SA | link only. Runestone as a whole: "All textbooks on Runestone are Open Source either GNU-FDL or Creative Commons." (check each book) |

Exercism slugs that exist today and map cleanly to DSA skills (from the tree listing):
- arrays/strings/hashing: anagram, isogram, pangram, word-count, run-length-encoding, series,
  largest-series-product, sublist, flatten-array, saddle-points, spiral-matrix, transpose, matrix,
  nucleotide-count, high-scores
- searching: binary-search
- stack/queue: matching-brackets, circular-buffer, forth, wordy
- linked lists: linked-list, simple-linked-list
- trees: binary-search-tree, tree-building, satellite, zipper, pov, sgf-parsing
- graphs/grid search: two-bucket (BFS over states), connect, go-counting, dominoes, word-search,
  game-of-life, flower-field, rectangles
- dynamic programming / greedy: change, knapsack, book-store, palindrome-products
- backtracking / constraints: alphametics, zebra-puzzle, queen-attack, killer-sudoku-helper
- number theory / maths: sieve, nth-prime, prime-factors, perfect-numbers, collatz-conjecture,
  pythagorean-triplet, all-your-base, square-root, rational-numbers, pascals-triangle, luhn
- bits/sets: custom-set, allergies, secret-handshake, eliuds-eggs
- OOP/design: bank-account, clock, robot-simulator, react, rest-api, ledger, grade-school, tournament
Graph algorithms (Dijkstra, topological sort, union-find, MST) and classic interview DP are thin, so
those are where the 10 original problems go.

### LeetCode / HackerRank / Codeforces copyright position

- LeetCode Terms of Service (page shows "Last modified: 04/05/2024"), https://leetcode.com/terms/ :
  "You agree that all Content is our sole and exclusive property, which includes all software,
  images, questions, solutions, or any material associated with the Service platform. All Our
  Content is copyrighted under United States copyright laws" and "Activities such as 'crawling,'
  'scraping,' or 'spidering' any part of the Service ... are strictly forbidden."
  Position: proprietary. Never store or display LeetCode statements, tests or editorials. A pattern
  name ("sliding window", "two pointers") is an idea, not their text, and is safe to use as a tag.
- HackerRank Terms of Service, https://www.hackerrank.com/terms-of-service : s.4.1 "HackerRank or
  its licensors exclusively own and reserve all rights in and to the Services"; s.6.1(e) forbids to
  "copy, distribute, resell, publicly display, modify, reverse engineer, or create derivative works
  of any part of the Services"; s.6.1(h) forbids use "for the development or provision of a
  competing service or product". Position: proprietary.
- Codeforces Terms, https://codeforces.com/terms : no licence is granted for problems. Users are
  restricted from "selling, sublicensing and/or otherwise commercializing any Website material".
  Footer "(c) Copyright 2010-2026 Mike Mirzayanov". The page is served with robots meta
  "noai, noimageai". Position: copyright stays with Codeforces and the individual problem setters;
  not redistributable without permission. Datasets that repackage Codeforces text (APPS,
  CodeContests) inherit this problem whatever licence label they carry.

---------------------------------------------------------------------------------------------------

## 3. (b) CS fundamentals (DBMS, OS, networks, OOP, discrete maths)

| Source | Licence (operative words) | URL | NC/SA? | Use |
|---|---|---|---|---|
| OpenDSA | MIT (see above) | https://github.com/OpenDSA/OpenDSA | no / no | adapt 40 MCQ/TF on sorting, lists, hashing, trees, graphs, algorithm analysis; hints become explanations |
| Algorithms, Jeff Erickson | "The textbook Algorithms (in both paper and electronic forms) is licensed under a Creative Commons Attribution 4.0 International license"; other lecture notes are BY-NC-SA | https://jeffe.cs.illinois.edu/teaching/algorithms/ | no / no (book) | exercises without solutions; use as resource link and inspiration |
| Open Data Structures, Pat Morin | "released under a Creative Commons Attribution License" (CC BY 2.5 Canada) | https://opendatastructures.org/ | no / no | resource link; exercises reusable with attribution |
| Computer Networks: A Systems Approach (Peterson, Davie) | "available on GitHub under terms of the Creative Commons (CC BY 4.0) license" | https://github.com/SystemsApproach/book | no / no | resource link; reusable with the requested attribution block |
| Discrete Mathematics: An Open Introduction, 4th ed. (Levin) | "is licensed under CC BY-NC-SA 4.0"; "Over 750 exercises" | https://discrete.openmathbooks.org/dmoi4.html | NC + SA | link only |
| OSTEP (Arpaci-Dusseau) | no licence. "This book is and will always be free in PDF form"; "please just link to them directly (instead of making a copy locally)" | https://pages.cs.wisc.edu/~remzi/OSTEP/ | all rights reserved | link only |
| ostep-homework repo | no LICENSE file (GitHub API spdx = none) | https://github.com/remzi-arpacidusseau/ostep-homework | none | do not bundle the simulators; link |
| MIT OCW (6.042J, 6.006, 6.033 ...) | "Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)"; "Non-commercial use means that users may not sell, profit from, or commercialize OCW materials or works derived from them." | https://ocw.mit.edu/pages/privacy-and-terms-of-use/ | NC + SA | link only |
| NPTEL weekly assignments | no separate licence. Site footers: home page "Distributed under Creative Commons Attribution-NonCommercial-ShareAlike CC BY-NC-SA" and "(c) 2026 NPTEL - All rights reserved"; books and FAQ pages say "Distributed under Creative Commons Attribution-ShareAlike" next to a "CC BY - NC - SA" badge; books page: "the permanent distribution rights of NPTEL under CC-BY-SA should be retained" | https://nptel.ac.in/ , https://nptel.ac.in/nptelbooks , https://nptel.ac.in/faq | treat as NC + SA | link only. The site contradicts itself, so assume the stricter reading |
| GATE CS past papers | "(c) GATE 2026, Indian Institute of Technology Guwahati. All Rights Reserved." No licence or reuse terms on the papers page; 38 master papers + keys as PDF (CS-1, CS-2, CH among them) | https://gate2026.iitg.ac.in/QPs-answer-keys.html | all rights reserved | link only. Owner is the organising institute for that year, acting for the GATE consortium. Use the syllabus and topic weights (facts) as a blueprint; write original GATE-style items |
| CS-Bench | "Our dataset are distributed under the CC BY-NC 4.0 license."; about 5K samples, 26 subfields, 4 areas (DSA, computer organisation, networks, OS) | https://github.com/csbench/csbench | NC | do not bundle |
| MMLU | "MIT License"; college_computer_science 116 rows, computer_security 116, formal_logic 145, college_chemistry 113 (rows incl. dev/val) | https://huggingface.co/datasets/cais/mmlu | label says no / no | do not rely on it: source data section is "[More Information Needed]", few items per subject, widely memorised |

Indian law note. Section 52(1) of the Copyright Act 1957 contains an education exception covering
reproduction "(i) by a teacher or a pupil in the course of instruction, or (ii) as part of the
questions to be answered in an examination, or (iii) in answers to such questions" (text read on an
aggregator copy, https://www.advocatekhoj.com/library/bareacts/copyright/52.php ; the official
copyright.gov.in page failed with a TLS error, so the clause letter is not confirmed). It is a
defence for setting examinations, not a licence to publish a question bank inside a product. Do not
rely on it.

---------------------------------------------------------------------------------------------------

## 4. (c) SQL practice

| Source | Licence | URL | Size | NC/SA? | Use |
|---|---|---|---|---|---|
| Chinook | MIT-style permission text, "Copyright (c) 2008-2024 Luis Rocha" (GitHub API shows NOASSERTION because the file has no title) | https://github.com/lerocha/chinook-database/blob/master/LICENSE.md | "represents a digital media store, including tables for artists, albums, media tracks, invoices and customers"; SQL scripts for SQLite and other engines in the release assets (table count and file size not re-verified) | no / no | PRIMARY practice DB |
| Sakila | "The contents of the sakila-schema.sql and sakila-data.sql files are licensed under the New BSD license." Docs are NOT open. jOOQ port: BSD-2-Clause | https://dev.mysql.com/doc/sakila/en/sakila-license.html , https://github.com/jOOQ/sakila | DVD-rental schema (table count not re-verified) | no / no | optional second DB |
| Northwind | Microsoft sql-server-samples: "MIT License", "Copyright (c) Microsoft Corporation"; SQLite port jpwhite3/northwind-SQLite3: MIT | https://github.com/microsoft/sql-server-samples/blob/master/license.txt | orders/customers | no / no | optional |
| Spider 1.0 | "distributed under the CC BY-SA 4.0 license"; "10,181 questions and 5,693 unique complex SQL queries on 200 databases" covering 138 domains; HF: 7k train + 1.03k validation rows (db_id, query, question) | https://yale-lily.github.io/spider | SA | optional segregated pack; question + gold SQL pairs |
| BIRD | "we now modify the license of our data to CC BY-SA 4.0" (news entry 2024-04-27); 12,751 pairs, 95 DBs, 33.4 GB | https://bird-bench.github.io/ | SA | no: 33.4 GB breaks the 5 GB image cap |
| SQL Murder Mystery | "Original code ... MIT License."; "Original text and other content is released under Creative Commons CC BY-SA 4.0." | https://github.com/NUKnightLab/sql-mysteries | SA (content) | link as a fun resource |
| PostgreSQL Exercises | BSD-style licence, "Copyright (c) 2013-2014, Alisdair Owens"; sub-directories may carry their own licences | https://github.com/AlisdairO/pgexercises | check sub-dirs | link |

Decision: Chinook only. Write 30 original tasks (10 single-table, 8 joins, 6 aggregation/HAVING,
4 subquery/CTE, 2 window functions). Runner-up Spider: lost because its questions are
text-to-SQL benchmark prompts, not a graded learning sequence, and BY-SA needs a segregated pack.

Deterministic SQL grader:
```
def grade_sql(student_sql, gold_sql, db_path, ordered):
    con = sqlite3.connect(f"file:{db_path}?mode=ro&immutable=1", uri=True)
    con.execute("PRAGMA query_only=ON")
    con.set_progress_handler(abort_after_n_ops, 1000)      # hard stop, no wall clock in the verdict
    if not is_single_select(student_sql): return fail("only one SELECT allowed")
    got  = normalise(con.execute(student_sql).fetchall())    # round floats to 6 dp, None stays None
    want = normalise(con.execute(gold_sql).fetchall())       # precomputed and stored as sha256 too
    if ordered:  ok = got == want
    else:        ok = sorted(got, key=repr) == sorted(want, key=repr)
    return ok, diff_summary(got, want)                       # row count, first differing row
```
"ordered" is true iff the task statement asks for an order. Column names are ignored, column count
and order must match.

---------------------------------------------------------------------------------------------------

## 5. (d) Chemical engineering core

| Source | Licence (operative words) | URL | NC/SA? | Use |
|---|---|---|---|---|
| Chemical Process Dynamics and Controls (Woolf, Univ. of Michigan) | "is shared under a CC BY 3.0 license and was authored, remixed, and/or curated by Peter Woolf et al."; Open Textbook Library lists "CC BY" | https://eng.libretexts.org/Bookshelves/Industrial_and_Systems_Engineering/Chemical_Process_Dynamics_and_Controls_(Woolf) | no / no | the ONE chem-eng text you can adapt freely: 14 chapters incl. PID, P&ID, MIMO, DOE |
| Computational Thermodynamics (Niemeyer, Oregon State) | "This work is licensed under a Creative Commons Attribution 4.0 International License."; code repo BSD-3-Clause | https://kyleniemeyer.github.io/computational-thermo/ | no / no | worked problems solved with Cantera, CoolProp, Pint: first/second law, exergy, pure fluids, mixtures, combustion, chemical equilibrium |
| Introduction to Chemical Engineering Processes (Wikibooks) | "Text is available under the Creative Commons Attribution-ShareAlike License" | https://en.wikibooks.org/wiki/Introduction_to_Chemical_Engineering_Processes | SA | link; practice problems exist for chapters 1-3 only |
| LearnChemE (CU Boulder) | "This work is licensed under a Creative Commons Attribution-ShareAlike 4.0 International License." ConcepTests: "For access, email us using your university account to verify instructor status." | https://learncheme.com/contact-us/ , https://learncheme.com/instructor-resources/ | SA; ConcepTests gated | link screencasts and simulations; ConcepTests cannot be bundled |
| OpenStax (Chemistry 2e, University Physics) | "Chemistry 2e is licensed under a Creative Commons Attribution-NonCommercial-ShareAlike 4.0 (CC BY-NC-SA) license"; blog 2026-04-22: "OpenStax has transitioned our textbook library from a mix of CC BY and CC BY-NC-SA licensing to CC BY-NC-SA licensing across the library" | https://openstax.org/blog/openstax-licensing | NC + SA (changed 2026) | link only. No chemical-engineering title anyway |
| LibreTexts Engineering | per page. Bookshelf: "shared under a not declared license". Verret et al. "Foundations of Chemical and Biological Engineering I": "CC BY-NC-SA 4.0" on the LibreTexts copy (a search snippet said CC BY-SA 4.0 for the Pressbooks original, which returned 403: unresolved). Lamm and Jarboe "Chemical Engineering Separations": "CC BY-NC 4.0" | https://eng.libretexts.org/Bookshelves/Chemical_Engineering | mixed, mostly NC | link only; read the licence line at the bottom of each page |
| MIT OCW course 10 (10.37 reaction engineering Spring 2007 with pset solutions; 10.302 transport Fall 2004; 10.40 thermodynamics Fall 2003, psets 1-11; 10.34 numerical methods Fall 2005; 10.32 separations Spring 2005) | CC BY-NC-SA 4.0 (site terms) | https://ocw.mit.edu/courses/10-37-chemical-and-biological-reaction-engineering-spring-2007/ | NC + SA | link only |
| NPTEL chemical engineering assignments | as NPTEL above | https://nptel.ac.in/ | NC + SA (assume) | link only |
| GATE CH papers | all rights reserved (as GATE above) | https://gate2026.iitg.ac.in/QPs-answer-keys.html | none | link only; blueprint for topic weights |
| A Heat Transfer Textbook (Lienhard) | "this material is copyrighted under U.S. Copyright Law. The authors grant you the right to download and print it for your personal use or for non-profit instructional use." | https://ahtt.mit.edu/ | no redistribution licence | link only |
| Kantor CBE30338 process control notebooks | text "for noncommercial use under terms of the Creative Commons Attribution Noncommericial ShareAlike License"; code MIT | https://github.com/jckantor/CBE30338 | text NC + SA; code open | link; code snippets reusable |
| AIChE Concept Warehouse | not openly licensed; "over 2,000 concept questions and 10 concept inventories" (Koretsky et al. 2014) | https://scholars.uky.edu/en/publications/the-aiche-concept-warehouse-a-web-based-tool-to-promote-concept-b/ | closed | inspiration for concept-question style only |

Reference-answer libraries (PyPI metadata read 2026-11-12, linux x86_64 cp312 wheels):

| Library | Version | Licence | Wheel size | Computes |
|---|---|---|---|---|
| CoolProp | 8.0.0 (2026-06-27) | MIT, "Copyright (c) 2012-2018 Ian H. Bell and other CoolProp developers" | 10.8 MB | steam/refrigerant properties, humid air, cycles |
| Cantera | 3.2.0 | BSD-3-Clause | 19.3 MB | equilibrium, kinetics, reactors, flame temperature; site lists 15 thermo, 11 kinetics, 22 reactor-network, 17 1D-flow examples |
| thermo | 0.6.1 (2026-07-13) | MIT | 6.4 MB | EOS, flash, VLE, mixtures |
| chemicals | 1.5.2 | MIT | 22.3 MB | vapour pressure, heat capacity, Rachford-Rice, critical data |
| fluids | 1.3.1 | MIT | 0.6 MB | friction factor, fittings, pumps, orifice, packed bed, terminal velocity |
| ht | 1.2.0 | MIT | 0.8 MB | LMTD, effectiveness-NTU, convection correlations |
| pint | 0.26.2 | BSD-3-Clause | 0.4 MB | unit parsing/conversion of student answers |
| control | 0.10.2 | BSD-3-Clause | 0.6 MB | transfer functions, margins, step response |
| sympy | 1.14.0 | BSD | 6.3 MB | symbolic checks, Routh arrays |
| scipy | 1.18.1 | BSD | 35.3 MB | ODE integration, root finding |
| DWSIM | 10.2.15 (2026-11-06) | GPL-3.0; old repo archived 2026-08-11, now DanWBR/dwsim10 | desktop app | flowsheet simulator. Keep OUT of the image; students run it themselves for design projects |

All of the pip libraries together are about 110 MB, so they fit easily under the 5 GB cap. Pin exact
versions: CoolProp 8.0.0 is a recent major release.

---------------------------------------------------------------------------------------------------

## 6. (e) Aptitude / quantitative / logical reasoning

- No clean, openly licensed campus-placement aptitude bank was found. IndiaBIX carries
  "(c) IndiaBIX Technologies" and no reuse grant.
- AQuA-RAT (DeepMind): "Licensed under the Apache License, Version 2.0", "Copyright 2017 Google
  Inc.", about 100,000 five-option algebra word problems with rationales
  (https://github.com/google-deepmind/AQuA). The paper (Ling et al., ACL 2017, section 2.1) says:
  "We first collect a set of 34,202 seed problems ... Examples of exams with such problems include
  the GMAT ... and GRE ... Many websites contain example math questions in such exams", then
  crowd workers wrote 70,318 similar questions, and "Some Turkers also copy math problems available
  on the web". Total 104,519; train 100,949, dev 250, test 250. So about a third of the set is
  scraped exam-prep material under an Apache label. Do not bundle.
- BIG-bench (Apache-2.0, "more than 200 tasks", repo archived) has logic tasks but they are LLM
  probes, not placement-style items.
- Two small Hugging Face aptitude sets surfaced in search (Apache-2.0 and MIT labels) with no
  provenance for the underlying questions. Not opened, not recommended.

Decision: generate. Each template is a Python function with a solver and a uniqueness check.
Template list (pick 10 for week one): time-speed-distance, time-and-work/pipes, percentages and
profit-loss, simple/compound interest, ratio and alligation, permutations and combinations
(brute-force oracle with itertools), probability with exact fractions, number series (polynomial
differences), clock angles, calendar day-of-week (datetime), syllogisms (model check over all
subsets of a 3-set Venn diagram), linear seating arrangement (enumerate permutations, require exactly
one solution), blood relations (graph), direction sense (vector sum), letter coding (shift cipher),
data interpretation over a generated table.

---------------------------------------------------------------------------------------------------

## 7. (f) Project idea sources and open datasets

| Source | Licence (operative words) | URL | Size | NC/SA? | Use |
|---|---|---|---|---|---|
| app-ideas (florinpop17) | "MIT License", "Copyright (c) 2018 Florin Pop" | https://github.com/florinpop17/app-ideas | about 88 ideas in 3 tiers (35 beginner, 33 intermediate, 20 advanced, my tally); each has an objective, user stories, bonus features, links | no / no | PRIMARY for SWE projects. User stories become deterministic checkpoints |
| build-your-own-x (CodeCrafters) | README: "To the extent possible under law, CodeCrafters, Inc. has waived all copyright and related or neighboring rights to this work." (CC0 badge; GitHub API detects no licence file) | https://github.com/codecrafters-io/build-your-own-x | 30 categories (database, git, shell, regex engine, web server, OS ...) | no / no | bundle titles + links for advanced systems projects; linked tutorials keep their own copyright |
| project-based-learning | "MIT License", "Copyright (c) 2021 practical-tutorials" | https://github.com/practical-tutorials/project-based-learning | tutorials grouped by 22 languages | no / no | link list |
| karan/Projects | MIT | https://github.com/karan/Projects | about 90 small project prompts in 13 categories | no / no | beginner project prompts |
| freeCodeCamp | software "BSD-3-Clause"; BUT "The learning resources in the /curriculum directory including their subdirectories therein are copyright (c) 2014 freeCodeCamp.org" | https://github.com/freeCodeCamp/freeCodeCamp | certification projects | curriculum is NOT open | link only |
| The Odin Project | "This curriculum is licensed under the Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International License." | https://github.com/TheOdinProject/curriculum/blob/main/license.md | full-stack path with projects | NC + SA | link only |
| UCI Machine Learning Repository | per dataset, e.g. Iris: "This dataset is licensed under a Creative Commons Attribution 4.0 International (CC BY 4.0) license." | https://archive.ics.uci.edu/dataset/53/iris | hundreds of datasets | no / no (check each) | analytics project data, referenced by link |
| data.gov.in (GODL-India) | not opened (HTTP 403) | https://www.data.gov.in/ | Indian public data | unverified | link; verify before citing |
| FOSSEE DWSIM Flowsheeting Project (IIT Bombay) | "This work is licensed under a Creative Commons Attribution-ShareAlike 4.0 International License" | https://dwsim.fossee.in/flowsheeting-project | community flowsheets of real processes | SA | link as chem-eng design project catalogue |
| Cantera examples | BSD-3-Clause (repo licence) | https://cantera.org/stable/examples/python/index.html | 15 thermo, 11 kinetics, 22 reactor networks, 17 1D flows | no / no | seeds for reactor and combustion mini-projects |
| Niemeyer Computational Thermodynamics | CC BY 4.0 + BSD-3 code | https://kyleniemeyer.github.io/computational-thermo/ | cycles, exergy, equilibrium | no / no | seeds for thermodynamic cycle projects |

Chem-eng project briefs to write (original text, open tools only): Rankine cycle optimiser with
CoolProp; binary flash and bubble/dew curves with thermo; shell-and-tube exchanger sizing with ht and
fluids; pipe-network pressure drop and pump selection with fluids; PFR vs CSTR for a non-isothermal
reaction with Cantera or scipy; PID tuning of a FOPDT tank model with python-control; McCabe-Thiele
stage calculator; pinch analysis for 4 streams; a small DWSIM flowsheet reproduced from a FOSSEE
entry (student runs DWSIM outside the product and uploads results).

---------------------------------------------------------------------------------------------------

## 8. Is it safer to write original questions? Yes, legally and practically

Legal:
- Copyright protects expression, not ideas or methods. 17 U.S.C. 102(b): "In no case does copyright
  protection for an original work of authorship extend to any idea, procedure, process, system,
  method of operation, concept, principle, or discovery" (https://www.law.cornell.edu/uscode/text/17/102).
  Indian courts apply the same idea-expression split (R.G. Anand v. Delux Films, Supreme Court,
  18 Aug 1978, AIR 1978 SC 1613: read through secondary summaries only).
- A syllabus topic ("LMTD for a counter-current exchanger", "LRU page replacement") is an idea. A
  fresh scenario with fresh numbers and your own wording is your expression.
- What is NOT safe: close paraphrase of one specific source problem (same scenario, same numbers,
  same structure). That is an adaptation.

Practical:
- Licence labels drift (OpenStax 2026-04-22; NPTEL footers; Discrete Mathematics 4th edition is
  now BY-NC-SA) and ML datasets launder upstream rights (APPS, CodeContests, AQuA-RAT).
- Copied text problems rarely have machine-checkable answers. Original parametric items do.
- The organisers want questions tied to KB course content and deterministic grading. A template
  attached to a KB skill gives both.
- LLM drafts are not trustworthy on their own:
  - GPT-4 MCQs: 81.7 percent passed all quality criteria; 4.9 percent had multiple correct options
    vs 1.1 percent for human-written (Doughty et al., ACE 2024).
  - Codex exercises: 75.0 percent sensible, 81.8 percent novel, 76.7 percent had a matching sample
    solution, and only 30.9 percent of sample solutions passed their own generated tests
    (Sarsa et al., ICER 2022).
  - HumanEval's original tests were too weak: 80x more tests cut pass@k by up to 19.3-28.9 percent
    (Liu et al., NeurIPS 2023).
  So: the LLM writes the stem and the generator skeleton; code computes the key; a human signs off.
- Rule-based checks beat an LLM reviewer for item-writing flaws: 91 percent vs 79 percent of
  human-identified flaws detected over 200 questions and 19 flaw types (Moore et al., EC-TEL 2023).
- Parametric families are an established method: one item model produced 1,248 MCQs (Gierl, Lai,
  Turner 2012). Pools of 3-4 randomised variants cut the cheating advantage from about 13 to 2-3
  percentage points (Chen, West, Zilles, L@S 2018). PrairieLearn's generate()/grade() pattern
  ("params and correct_answers are set per-variant in generate()", seeded by variant_seed) is the
  design to copy; PrairieLearn itself is AGPL-3.0, so copy the pattern, not the code.

Residual risk with LLM drafting: the model may reproduce a memorised famous problem. Mitigation:
give the LLM the scenario and parameters yourself, forbid named well-known problems in the prompt,
and have the reviewer reject anything recognisable.

---------------------------------------------------------------------------------------------------

## 9. Sourcing mix: 300+ verified items in about one week

Target after QA: at least 350. Draft about 460 and expect 15-20 percent rejection.

Case 1: chemical engineering student aiming at SWE placement (draft 280)

| Block | Count | Source | Answer comes from |
|---|---|---|---|
| Coding with tests, imported | 45 | Exercism (MIT) | Exercism tests + 1-2 generated large-input tests |
| Coding warm-ups | 15 | MBPP sanitized (CC BY 4.0) | asserts + added tests |
| Coding, original, chem-eng flavoured DSA (sensor-log sliding window, pipe-network Dijkstra, batch scheduling with heaps, union-find on plant sections, topological order of unit operations) | 10 | original | reference solution + brute-force oracle + property tests |
| DS&A concept MCQ/TF | 40 | adapted from OpenDSA (MIT) | source key, re-checked by a second person |
| DS&A trace items (state after k passes, heap after ops, hash table after inserts, BFS order, MST weight) | 20 | 5 templates x 4 seeds | executed code |
| OS / networks / DBMS / OOP / discrete parametric | 60 | 20 templates x 3 seeds | executed code |
| OS / networks / DBMS / OOP conceptual MCQ | 30 | original | human key + second reviewer |
| SQL on Chinook | 30 | original | gold query executed on SQLite |
| Aptitude | 30 | 10 templates x 3 seeds | solver + uniqueness check |

Case 2: chemical engineering student aiming at a core career (draft 180)

| Block | Count | Source | Answer comes from |
|---|---|---|---|
| Parametric numeric, 7 subjects x 4 templates x 4 seeds | 112 | original | CoolProp / thermo / chemicals / fluids / ht / Cantera / control |
| Conceptual MCQ with misconception-tagged distractors, 7 subjects x 8 | 56 | original (2-3 adapted from Woolf CC BY 3.0 for control) | human key + second reviewer |
| Multi-part mini-cases (exchanger sizing, reactor choice, control loop tuning) | 12 | original | chained solvers |

Template shortlist.
- Material and energy balances: two-stream mixer composition; recycle with purge (single-pass vs
  overall conversion); combustion with excess air and flue-gas analysis; sensible heating with a
  Cp(T) polynomial.
- Thermodynamics: steam property lookup and quality; Rankine cycle efficiency; bubble pressure of a
  binary by Raoult's law; Rachford-Rice flash fraction.
- Fluid mechanics: Reynolds number and regime; Darcy-Weisbach pressure drop with Colebrook friction
  factor; pump power and NPSH available; orifice meter flow.
- Heat transfer: composite wall with convection; LMTD and area, counter vs co-current;
  effectiveness-NTU outlet temperature; Dittus-Boelter coefficient.
- Mass transfer: Fenske minimum stages; Kremser absorber stages; equimolar/stagnant-film diffusion
  flux; single-stage extraction with a distribution coefficient.
- Reaction engineering: CSTR volume, first order; PFR volume, second order (numerical integral);
  activation energy from two rate constants; CSTRs in series.
- Process dynamics and control: first-order step response time; Ziegler-Nichols settings from Ku and
  Pu; Routh stability limit on Kc; offset under P-only control.
- OS: FCFS/SJF/RR average waiting time; page faults under FIFO/LRU/OPT; multi-level page-table bits;
  effective access time with a TLB; SCAN/SSTF head movement; banker's safe sequence.
- Networks: subnet/broadcast/host count; CRC remainder; propagation vs transmission delay; minimum
  frame size for CSMA/CD; Dijkstra on a 6-node graph; sliding-window sequence bits.
- DBMS: attribute closure and candidate keys; highest normal form; conflict serialisability by
  precedence graph; B+ tree fan-out and height; predict the output of a query (run on SQLite).
- OOP / discrete: method resolution order (computed from Python __mro__); polymorphic dispatch
  output; counting with constraints (itertools oracle); truth-table equivalence (sympy.logic).

Effort (5 people x 5 days x about 5.5 productive hours = about 138 h):

| Task | Hours |
|---|---|
| Schema, loader, licence gate, verify CI | 12 |
| Exercism importer (4 h) + curation 45 x 10 min | 11.5 |
| MBPP importer + curation | 3.5 |
| 10 original coding problems x 60 min | 10 |
| OpenDSA parser (4 h) + curation 40 x 6 min | 8 |
| 63 templates x 40 min | 42 |
| 86 original conceptual MCQ x 10 min | 14 |
| 30 SQL tasks x 15 min | 7.5 |
| 12 mini-cases x 30 min | 6 |
| Second-person verification, 460 x 3 min | 23 |

Day plan: D1 schema + gate + importers + 6 exemplar templates. D2-D3 authoring sprint, each person
owns two subjects. D4 cross-verification (nobody verifies their own items) and make verify-items.
D5 KB tagging (skill, module, course code), difficulty priors, attribution page, freeze.

---------------------------------------------------------------------------------------------------

## 10. Per-item provenance schema

```json
{
  "item_id": "che.ht.lmtd#v1.s03",
  "family_id": "che.ht.lmtd",
  "version": 1,
  "type": "numeric",
  "stem_md": "Hot oil enters a counter-current exchanger at 150 C and leaves at 90 C ...",
  "options": null,
  "answer": {"value": 62.13, "unit": "K", "rel_tol": 0.02, "abs_tol": 0.05},
  "kb_links": {"skill_ids": ["SK-HT-03"], "module_ids": ["CH204-M5"], "course_codes": ["CH204"]},
  "difficulty_prior": 0.3,
  "bloom": "apply",
  "est_time_s": 240,
  "provenance": {
    "origin": "original",
    "source": null,
    "inspired_by": "syllabus topic only",
    "licence_in": null,
    "licence_out": {"spdx": "CC-BY-4.0"},
    "attribution_text": null,
    "modifications": null,
    "authoring": {"author": "member-2", "llm_assisted": true, "llm_model": "from LLM_MODEL env at build",
                  "prompt_sha256": "...", "drafted_at": "2026-11-14"},
    "generator": {"template_id": "che.ht.lmtd", "template_version": 1, "seed": 3,
                  "params": {"Th_in": 150, "Th_out": 90, "Tc_in": 30, "Tc_out": 70},
                  "code_sha256": "..."},
    "answer_derivation": {"method": "computed",
                          "solver": [{"lib": "ht", "version": "1.2.0", "fn": "ht.LMTD"}],
                          "cross_check": {"method": "closed-form formula", "agreement_rel": 1e-9}},
    "verification": {"status": "verified", "verified_by": "member-4", "verified_at": "2026-11-17",
                     "checks": ["schema", "solver_rerun", "second_solver", "flaw_lint", "human_solve"]},
    "content_sha256": "..."
  }
}
```

Adapted or verbatim items fill the source block instead:
```json
"provenance": {
  "origin": "adapted",
  "source": {"name": "Exercism problem-specifications", "locator": "exercises/binary-search",
             "url": "https://github.com/exercism/problem-specifications/tree/main/exercises/binary-search",
             "commit": "<sha at import>", "retrieved_at": "2026-11-13",
             "upstream_source": "metadata.toml source/source_url if present"},
  "licence_in": {"spdx": "MIT", "url": "https://github.com/exercism/problem-specifications/blob/main/LICENSE",
                 "copyright_notice": "Copyright (c) 2014, 2019, 2021 Exercism", "nc": false, "sa": false},
  "licence_out": {"spdx": "MIT"},
  "attribution_text": "Adapted from Exercism, exercise 'binary-search', MIT License.",
  "modifications": "statement shortened; 2 large-input tests added",
  ...
}
```

Field rules:
- origin in {original, adapted, verbatim}. licence_in is required unless origin = original.
- licence_in.spdx must be on the allow-list or the loader refuses the row.
- commit / version and retrieved_at are mandatory for third-party items because licences drift.
- answer_derivation.method in {computed, tests, sql_exec, human_key, source_key}.
- verification.status in {verified, provisional, rejected}. Only verified items may count as strong
  mastery evidence; provisional items (for example generated at runtime for a judge-injected course)
  carry a lower evidence weight until an admin verifies them.
- content_sha256 is the hash of the canonical JSON of stem + options + answer. A graded response
  stores item_id + content_sha256, so a later edit never silently changes old evidence.

---------------------------------------------------------------------------------------------------

## 11. Pseudocode

Template (PrairieLearn-style, but frozen):
```
def generate(seed):                         # pure function of seed
    rng = random.Random(seed)
    p = draw_params(rng)                    # ranges chosen so the physics is sensible
    assert valid(p)                         # e.g. no temperature cross, single phase
    ans = solve(p)                          # library call
    ans2 = solve_independent(p)             # second library or closed form
    assert abs(ans - ans2) <= 5e-3 * abs(ans)
    distractors = [m(p) for m in MISCONCEPTION_MODELS]   # each returns (value, misconception_id)
    distractors = keep_separated(distractors, ans, min_rel_gap=0.05)[:3]
    return Item(stem=render(STEM, p), answer=ans, options=shuffle_seeded([ans] + distractors, seed))

variant_seed = int(sha256(f"{template_id}|{template_version}|{k}").hexdigest(), 16) % 2**32
```
Misconception models are code, for example: gauge instead of absolute pressure; Celsius instead of
kelvin; arithmetic instead of log-mean temperature difference; co-current formula for a
counter-current exchanger; Fanning vs Darcy friction factor (factor 4); mass fraction used as mole
fraction; stoichiometric coefficient dropped; CSTR equation used for a PFR. A wrong option therefore
tells the adaptation engine WHICH misconception fired, not just "wrong".

Numeric grader:
```
x = pint_parse(student_text).to(answer.unit).magnitude     # reject if dimension mismatch
correct = abs(x - ref) <= max(abs_tol, rel_tol * abs(ref))
if not correct:
    for d in item.distractor_values:                         # free-response still gets diagnosed
        if abs(x - d.value) <= max(abs_tol, rel_tol * abs(d.value)): tag = d.misconception_id
```
Defaults: rel_tol 0.02 for calculations, 0.01 for property look-ups, abs_tol set per template.

Code judge (Python only, function-call format):
```
for t in item.tests:                                         # frozen JSON, not regenerated
    r = run_subprocess(["python", "-I", "runner.py", sol_path, t.json],
                       user="nobody", cpu_s=2, mem_mb=256, no_network=True, max_out_kb=64)
    passed += (r.exit == 0 and r.stdout_json == t.expected)
score = passed / len(item.tests)                             # deterministic
solved = (passed == len(item.tests))
```
Time limits are generous (about 20x the reference solution) so the verdict does not depend on
machine load; algorithmic complexity is separated by input size, not by fine timing. Runner-up
Judge0 (GPL-3.0, "90+ languages"): rejected as heavy and unnecessary for one language. Runner-up
in-browser Pyodide (MPL-2.0): keeps untrusted code off the server but grading then happens on the
client, which a judge can tamper with.

Licence gate (runs in CI and at seed load):
```
ALLOW      = {"CC0-1.0", "MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "CC-BY-4.0", "CC-BY-3.0", "CC-BY-2.5-CA"}
SEGREGATED = {"CC-BY-SA-4.0"}
for item in items:
    lic = item.provenance.licence_in
    if item.provenance.origin == "original": continue
    if lic.spdx in ALLOW: require(lic.url, item.provenance.source.commit, item.provenance.attribution_text)
    elif lic.spdx in SEGREGATED: require(item.pack == "sa-pack")
    else: fail(f"{item.item_id}: licence {lic.spdx} may only appear as a resource link")
write("THIRD_PARTY_NOTICES.md", group_by_source(items))      # also rendered on an admin page
write("dbom.json", counts_by(origin, licence, source, verification_status))
```

make verify-items:
1. JSON schema validation and content hash check.
2. Re-run every generator with its stored seed and compare with the stored answer.
3. Run every reference solution against its tests; run 3-5 deliberately wrong solutions (off-by-one,
   wrong boundary, quadratic instead of n log n on the large test) and require each to FAIL.
4. Execute every gold SQL query and compare with the stored result hash.
5. Rule-based flaw lint for MCQs: exactly one key; no duplicate options; no "all/none of the above";
   key not the unique longest option; numeric options sorted; no negation in the stem without
   emphasis; 4 options.
6. Refuse to build if any verified item fails.

---------------------------------------------------------------------------------------------------

## 12. Ideas other teams are unlikely to ship

1. Answer by code, twice: every numeric key is produced by a library call and confirmed by an
   independent second route before the item is accepted.
2. Misconception-tagged computed distractors (section 11): "topics repeatedly missed" becomes
   "misconception M-HT-02 fired three times", which is a far better explanation and adaptation signal.
3. Isomorph families for mastery: a skill counts as demonstrated only after correct answers on two
   different seeds of the same family at different times. The same mechanism gives the reproducible
   "strong vs weak mid-semester quiz" persona demo.
4. DSA problems told in chemical-engineering stories: original by construction, and motivating for
   the chemical-to-software persona.
5. Data Bill of Materials + live "Sources and licences" admin page: a judge clicks any question and
   sees origin, licence, commit, verifier and solver. This is the Data and KB criterion made visible.
6. Evidence weight tied to verification status, so runtime-generated items for a judge-injected
   course are usable immediately but cannot by themselves certify mastery.
7. A "regrade x10" admin button that re-runs grading and shows ten identical hashes.
8. Project checkpoints from user stories (app-ideas format): each story is a checkbox with required
   evidence, so project progress is scored without asking an LLM to judge quality.

Handling a course injected by a judge: items are attached to skills, not courses, so a new course
that maps to existing skills has diagnostics instantly. For a genuinely new skill, the LLM drafts
MCQs from the injected syllabus text once, the deterministic validators run, the result is frozen
with a content hash (so later grading is deterministic) and marked provisional.

---------------------------------------------------------------------------------------------------

## 13. Papers (all metadata confirmed on arXiv, Crossref, publisher or OpenAlex pages)

1. Austin et al. (2021) Program Synthesis with Large Language Models. arXiv:2108.07732. MBPP has 974
   tasks; largest models solve 59.6 percent few-shot.
2. Chen et al. (2021) Evaluating Large Language Models Trained on Code. arXiv:2107.03374. HumanEval;
   Codex solves 28.8 percent, 70.2 percent with 100 samples.
3. Hendrycks et al. (2021) Measuring Coding Challenge Competence With APPS. NeurIPS 2021.
   arXiv:2105.09938. 10,000 problems, 131,777 tests, sourced from Codewars, AtCoder, Kattis, Codeforces.
4. Li et al. (2022) Competition-level code generation with AlphaCode. Science 378(6624):1092-1097.
   Top 54.3 percent average ranking; releases CodeContests.
5. Liu, Xia, Wang, Zhang (2023) Is Your Code Generated by ChatGPT Really Correct? NeurIPS 2023.
   arXiv:2305.01210. HumanEval+ has 80x more tests; pass@k falls by up to 19.3-28.9 percent.
6. Yu et al. (2018) Spider. EMNLP 2018. arXiv:1809.08887. 10,181 questions, 5,693 queries, 200 DBs.
7. Li et al. (2023) Can LLM Already Serve as A Database Interface? (BIRD). NeurIPS 2023.
   arXiv:2305.03111. 12,751 pairs, 95 DBs, 33.4 GB; ChatGPT 40.08 percent vs human 92.96 percent.
8. Ling, Yogatama, Dyer, Blunsom (2017) Program Induction by Rationale Generation. ACL 2017,
   pp. 158-167. AQuA: 34,202 seed + 70,318 crowd-sourced problems.
9. Sarsa, Denny, Hellas, Leinonen (2022) Automatic Generation of Programming Exercises and Code
   Explanations Using Large Language Models. ICER 2022, pp. 27-43. 75.0 percent sensible, 81.8
   percent novel, 30.9 percent of solutions pass own tests.
10. Doughty et al. (2024) A Comparative Study of AI-Generated (GPT-4) and Human-crafted MCQs in
    Programming Education. ACE 2024, pp. 114-123. 651 generated vs 449 human MCQs; 81.7 percent pass
    all criteria; 4.9 percent multi-correct.
11. Moore, Nguyen, Chen, Stamper (2023) Assessing the Quality of Multiple-Choice Questions Using
    GPT-4 and Rule-Based Methods. EC-TEL 2023. arXiv:2307.08161. Rule-based 91 percent vs GPT-4 79 percent.
12. Kurdi, Leo, Parsia, Sattler, Al-Emari (2020) A Systematic Review of Automatic Question Generation
    for Educational Purposes. IJAIED 30:121-204. 93 studies; difficulty control under-studied.
13. Gierl, Lai, Turner (2012) Using automatic item generation to create multiple-choice test items.
    Medical Education 46(8):757-765. 1,248 items from one item model.
14. Chen, West, Zilles (2018) How much randomization is needed to deter collaborative cheating on
    asynchronous exams? L@S 2018. 425 students; advantage 13 points drops to 2-3 with pools of 2-4.
15. West, Herman, Zilles (2015) PrairieLearn. ASEE Annual Conference 2015. Metadata confirmed only;
    PDF host returned errors. Design pattern confirmed from docs.prairielearn.com.
16. Koretsky et al. (2014) The AIChE concept warehouse. Advances in Engineering Education 4(1).
    Over 2,000 concept questions and 10 concept inventories.
17. Du et al. (2024) Evaluating Large Language Models in Class-Level Code Generation (ClassEval).
    ICSE 2024. arXiv:2308.01861. 100 class-level tasks, about 500 person-hours.
18. Gu et al. (2024) CRUXEval. ICML 2024, PMLR 235:16568-16621. 800 Python functions.

Lead not opened: Tsai, Ong, Chen (2023) Exploring the use of LLMs in chemical engineering education,
Education for Chemical Engineers 44:71-95 (metadata from Crossref; abstract not accessible).

---------------------------------------------------------------------------------------------------

## 14. Things I could not verify

- copyright.gov.in (TLS error) and data.gov.in GODL page (403): Indian statute clause lettering and
  the GODL text are unconfirmed.
- Pressbooks originals of the Verret and Lamm/Jarboe books (403): licences taken from LibreTexts copies.
- USACO: only the contests page was read; no licence statement there.
- Individual MIT OCW course-10 pages were not each opened; URLs came from search results.
- HackerRank terms page shows no last-updated date.
- Competition IP terms are unknown to me. If the rules transfer or license submissions to the
  organiser or a sponsor, drop any SA pack and re-check every third-party item.
