# Track notes: reliable question generation and deterministic, reproducible grading

Date of research: 2026-11-12. All numbers below were read from the cited page on that date unless marked otherwise.
Method: 30+ distinct searches (web + paper index), 60+ primary pages opened (papers, official docs, LICENSE files).
Where a page could not be opened, the entry says so and the confidence is lowered.

---------------------------------------------------------------------------------------------------

## 0. Bottom line (read this first)

1. Do NOT generate or grade with an LLM at quiz time. Build an OFFLINE question factory that emits a versioned,
   verified item bank (seed JSON), and grade at runtime with code. The LLM is used at runtime only as a
   per-criterion yes/no evidence extractor for the small share of free-text items, and its output is memoised.
2. Make >= 85 percent of items deterministic types: single-best-answer MCQ, multi-select, parameterised numeric,
   code with hidden unit tests, SQL result-set comparison, ordering/Parsons. Free-text "explain" items <= 15 percent
   and they can never be the only evidence behind a mastery decision.
3. Every generated item must pass: rule validators (code) -> two independent blind solvers agree with the key ->
   "select all that are correct" returns exactly the key -> options-only blind test does not find the key ->
   answerable from the module fact sheet -> content critique -> (seed bank) one human approval.
   Numeric and code items are verified by EXECUTION, not by reading.
4. Ground generation on a small "module fact sheet" (5 to 12 atomic facts/formulas with source spans) built from the
   syllabus objective plus openly licensed text. This is the minimum that gives traceability and round-trip checks.
   Do not feed OpenStax text to an LLM: its books now carry an explicit no-LLM-ingestion clause (section 2.3).
5. Reproducibility comes from content-addressed memoisation in our own DB, not from temperature=0 or seed.
   Provider docs call those "best effort"; measured agreement at temperature 0 is far from 100 percent; and the
   current Claude Messages API reference does not even list a temperature parameter (section 4.3).
6. Free-text grading contract: analytic rubric -> binary criteria -> one LLM call per criterion -> JSON
   {verdict, verbatim evidence quote} -> code verifies the quote is in the answer, applies lexical anchors, weights,
   thresholds and caps -> score. The LLM never outputs a number.
7. Report a "quality card": key-agreement rate, flaw rate by criterion, human-audit validity with Wilson CI,
   test-retest identity, Cohen kappa per criterion and QWK on totals against a human-audited sample, evidence-quote
   validity, prompt-injection attack success rate.

---------------------------------------------------------------------------------------------------

## 1. State of the art: LLM-generated assessment questions (2022-2026)

### 1.1 Defect taxonomy (what goes wrong)

A. Key defects (fatal)
   - wrong option keyed; no correct option; more than one defensible option.
B. Cueing / structural flaws (item answerable without knowledge)
   - longest option is the key; key repeats stem words; grammatical cues; convergence cues; "all/none of the above";
     absolute terms; correct answer concentrated at one position (position bias).
C. Distractor defects
   - implausible or "obviously wrong" distractors; distractors not tied to real misconceptions.
D. Stem defects
   - ambiguous/unclear; missing context (item refers to something only visible in the source); unfocused stem;
     gratuitous information; negative wording; stem gives away the answer.
E. Alignment defects
   - on-topic but not testing the stated learning objective; wrong cognitive level; difficulty mis-labelled.
F. Executable-item defects
   - reference solution fails its own tests; tests contradict the statement; under-specified edge cases and input
     limits; weak tests that accept wrong solutions; print-vs-return mismatches.
G. Open-set key defects
   - fill-in-the-blank / short closed answers where the accepted-answer set is over- or under-inclusive.

The standard instrument is the 19-criterion Item-Writing Flaws (IWF) rubric (derived from the 31 guidelines of
Haladyna et al.). The 19 criteria as listed in Moore et al. 2023 (Table 1): ambiguous or unclear information;
implausible distractors; none of the above; longest option correct; gratuitous information; true/false question;
convergence cues; logical cues; all of the above; fill-in-blank; absolute terms; word repeats; unfocused stem;
complex or K-type; grammatical cues; lost sequence; vague terms; more than one correct; negative worded.
Convention used there: 0-1 flaws = acceptable, >= 2 flaws = unacceptable.
Source: https://arxiv.org/abs/2307.08161

### 1.2 Reported defect rates (all opened unless noted)

| Study | Setting | Reported numbers |
|---|---|---|
| Doughty et al., ACE 2024, https://arxiv.org/abs/2312.03173 | GPT-4 (gpt-4-0613, temperature 1.0), 651 MCQs for 246 learning objectives in 6 Python courses, generated from course description + module LO only (no source text); 449 human MCQs as comparison | correct answer present and correctly marked: 90.0% (human 93.5%); multiple correct answers: 4.9% (human 1.1%); no correct answer: 3.5% (human 2.9%); options give away the answer: 4.0% (human 0.9%); LO-aligned: 82.9% (human 67.3%); 81.7% of generated MCQs passed all criteria |
| Arif, Asthana, Collins-Thompson, L@S 2024, https://doi.org/10.1145/3657604.3664714 (PDF opened: https://public.websites.umich.edu/~kevynct/pubs/L_S_2024_WorkInProgress_Question_Generation_CRFinal2.pdf) | 1709 GPT-3.5 and 1850 GPT-4 MCQs generated from lecture video transcripts; rule-based IWF audit + 100 human-rated | average IWFs per MCQ 1.6 (rules) to 2.18 (LLM judge); only 15% (GPT-3.5) / 18% (GPT-4) pass all rule checks; "more than one correct" check passed by 73% (GPT-3.5) vs 97% (GPT-4); lack of enough context 17%; at least one implausible distractor 57%; human raters: 51-65% good items |
| Gundam, JEEHP 2026 (epub 2026-11-05), https://doi.org/10.3352/jeehp.2026.23.36 | 15 LLMs, 12,000 vignette items, 14-rule detector, compared with 667 retired NBME items | 23.4% of plain-prompt items had a structural flaw (NBME items 17.3%); adding 10 item-writing guidelines halved the odds (OR 0.50, 95% CI 0.45-0.56) to 13.6%; under the plain prompt 7 models put the key at position A in 61-94% of items; removing the example letter from the output template cut the pooled share from 54% to 23%; physicians found a content defect in 12-13% of items (kappa 0.59); best LLM judge kappa 0.53-0.56 vs physicians |
| Camarata et al., Adv Physiol Educ 49(3) 2025, doi:10.1152/advan.00106.2024 (abstract read on https://researchdiscovery.drexel.edu/esploro/outputs/journalArticle/LLM-Generated-Multiple-Choice-Practice-Quizzes-for/991022059818004721 ; PubMed page blocked by cookie wall) | ChatGPT, renal physiology practice items | 49% had item-writing flaws; 22% had factual or conceptual errors; 59/65 (91%) a reasonable starting point for revision |
| Li et al., Front. Med. 2026, doi:10.3389/fmed.2026.1978708 (abstract via paper index) | 7 LLMs x 60 tasks = 420 epilepsy MCQs | keyed-answer accuracy 61.67% to 98.33% by model; only 2/420 (0.48%) directly usable, 28.33% after minor revision, 71.19% needed substantial revision; distractor quality median 2-3 of 5 |
| Sarsa et al., ICER 2022, https://arxiv.org/abs/2206.11861 | Codex, 240 programming exercises with sample solution + tests | 84.6% had a sample solution; 89.7% of those ran; 70.8% had tests; only 51/165 (30.9%) sample solutions passed their own tests; of 120 manually reviewed: 75.0% sensible, 81.8% novel, 76.7% matching sample solution. Most common cause: tests expected a return value while the solution printed |
| Chen et al. ("CLAIM"), arXiv 2609.26087, https://arxiv.org/abs/2609.26087 | 43,227 K-12 items, ten LLMs, generate-then-attack loop | 97.8% pass rate under the deployed LLM evaluator, BUT cross-vendor judges agree on accept/reject only at kappa about 0.13; MCQ and multi-select generation saturate at >= 98% while fill-in-the-blank ranges 82.8-96.7% with answer-key over-inclusion/omission errors |
| Kiyak, Kaya, Emekli, Postgrad Med J 2026, doi:10.1093/postmj/qgag057 (NOT opened in full; numbers from the authors' institutional summary pages) | systematic review, 71 studies | error rates from <1% to 45%; median difficulty 0.67, discrimination 0.28; conclusion: evidence does not support unsupervised use in summative exams |
| Riehm et al., PLoS One 2026, doi:10.1371/journal.pone.0340277 (full text passages read via paper index) | systematic review + network meta-analysis (GPT-3.5/4, Bard, Llama 2 era) | pooled expert-judged accuracy 0.73 (95% CI 0.57-0.87); GPT-4 not significantly different from humans on relevance/clarity/distractor quality; all evidence graded VERY LOW certainty |

Reading across: with a strong model and a careful prompt, expect roughly 10% key defects and 15-25% structural or
context flaws before QC; much worse for specialised content and weaker models. "The item looks fine" is not evidence.

### 1.3 Quality-control techniques with evidence

1. Rule-based IWF detection beats asking an LLM to judge.
   Moore et al. (EC-TEL 2023): on 200 MCQs the rule-based detector found 91% of human-identified flaws vs 79% for GPT-4,
   and GPT-4 over-flagged (299 flags vs 104 human flags in one course). SAQUET (AIED 2024), built on the same IWF
   rubric with GPT-4, word embeddings and text-complexity transformers, reports > 94% accuracy in detecting flaws
   found by humans across 5 domains.
   https://arxiv.org/abs/2307.08161 , https://arxiv.org/abs/2405.20529
2. Which flaws matter most: Schmucker and Moore (arXiv 2503.10533): 7,126 MCQs with responses from 448,000 students;
   IWF count correlates negatively with IRT discrimination (Pearson r = -0.17 overall, -0.28 physical science);
   the three most damaging flaws are "more than one correct", "longest option correct" and "all of the above".
   https://arxiv.org/abs/2503.10533
3. Generate -> critique -> revise loops work when measured on students: Isley et al. (arXiv 2508.08314) field study in
   91 classes, about 1700 students: iteratively critiqued-and-revised AI questions performed comparably to expert
   items under IRT. https://arxiv.org/abs/2508.08314
4. Independent verification is load-bearing, and LLM judges are not ground truth:
   - ActuBench (arXiv 2604.20273): "the independent verifier flags a majority of drafted items on first pass, most of
     which the one-shot repair loop resolves" (abstract; no number given).
   - CLAIM: pass rates are judge-relative (kappa about 0.13 between judges).
   - Scaria et al. (AIED 2024): automated LLM evaluation "is not on par with human evaluation".
     https://arxiv.org/abs/2408.04394
   - Asgari et al. (arXiv 2610.24971): letting a model "self-review" a rubric drifts it toward the reviser's own
     standard. => freeze checklists; do not let the generator grade itself.
5. Options-only solvability is a real phenomenon: Balepur et al. (ACL 2024) show LLMs given ONLY the answer choices
   beat the majority baseline in 11 of 12 settings, by up to 0.33 accuracy. => use an options-only blind solver as a
   cueing detector. https://arxiv.org/abs/2402.12483
6. Position bias comes mostly from the output template: remove any example key letter from the prompt and shuffle in
   code (Gundam 2026; also Tang, Duan, Cai, arXiv 2605.01846 on position planning).
7. Distractors: LLMs produce valid but not misconception-targeted distractors (Feng et al., NAACL 2024 Findings,
   https://arxiv.org/abs/2404.02124). => for numeric items compute distractors from explicit error models instead.
8. Executable verification for code items:
   - Sarsa et al.: regenerate until the sample solution passes its tests ("a valid strategy in practice").
   - Alkafaween, Albluwi, Denny (J Comput Assist Learn 41:e13100, 2025, https://arxiv.org/abs/2411.09261): GPT-4 test
     suites generated from statement + reference solution, validated on 25,736 student solutions to 26 CS1 problems:
     precision 99.8% (instructor suites 93.1%), recall 92.8% (instructor 100%), false-positive rate 0.2% (instructor
     14.6%); valid solutions were rejected in only 3 of 26 problems, and in two of them the cause was four generated
     tests that exercised scenarios the problem statement ruled out. Cost about 10 US cents and one minute per problem.
   - Konstantinou et al. (arXiv 2607.05139): tests generated AFTER faulty code detect fewer faults (14% vs 25% when
     generated independently). => generate tests from the specification, not from the solution.
   - TestPrism (arXiv 2610.12289): validating tests against a single reference overstates quality (59.67% single-
     reference success vs 28.00% when tests must also accept all valid and reject all invalid implementations).
   - EvalPlus (arXiv 2305.01210): 80x more tests on HumanEval cut pass@k by up to 19.3-28.9% => thin test suites
     accept wrong code.
   - AutoCode (arXiv 2510.12803): reference + brute-force solutions cross-verified against tests; about 99%
     consistency with official judgments vs < 81% for the prior method.
9. Deterministic QC around a generative draft is an established pattern: Shintani (arXiv 2603.08729) "black-box
   minimization": hard checks (schema, exactly one key, near-duplicate >= 0.92 similarity, numeric constant
   equivalence within 1e-9, parametric equivalence over 5 random trials) + warnings (missing rounding instruction in
   5.8% of items, duplicated numeric distractors 0.8%); the released artefact is a static bank needing no LLM at
   quiz time. https://arxiv.org/abs/2603.08729

### 1.4 Difficulty labels without students (secondary)

- LLM respondents can approximate item parameters: Liu, Bhandari, Pardos (arXiv 2407.10899): item parameters
  calibrated on LLM respondents correlate > 0.8 with human-calibrated ones (college algebra); no single model mimics
  the human ability spread, an ensemble is better.
- Simulated classrooms: correlations up to 0.75-0.82 with NAEP item statistics (Acquaye et al., arXiv 2601.09953);
  but LLMs systematically under-rate misconception-driven difficulty ("Easy Trap", arXiv 2607.26067) and are poor at
  discrimination (arXiv 2606.18709). (abstracts via paper index)
- Decision: store a coarse 3-level difficulty prior (rule: Bloom level + number of solution steps), sanity-check it
  with weak/medium/strong simulated respondents, then update from real attempts. Do not present it as calibrated.

---------------------------------------------------------------------------------------------------

## 2. Grounding: what minimum content is needed to generate "from course content"

### 2.1 Evidence

- Objective-only generation works for mainstream topics: Doughty et al. supplied only course description, module list
  and the module-level LO; 82.9% of GPT-4 MCQs were LO-aligned (humans 67.3%) and 81.7% passed all criteria. The
  authors warn it "may not be directly applicable in highly specialized domains with less abundant content".
- Retrieval does not automatically raise correctness: Thesen et al. (Br J Clin Pharmacol 2025, doi:10.1002/bcp.70119;
  abstract only): expert-judged accuracy 88.0% non-RAG vs 69.2% RAG, not significant, 50 questions.
  A curriculum-grounded RAG study (arXiv 2508.04442) reports better alignment and validity for RAG but with automated
  metrics only.
- Transcript grounding creates its own flaw: 17% of transcript-generated items lacked enough context (Arif et al.).
- Scaria et al. (AIED 2024): LLMs generate good questions at different Bloom levels only "when prompted with adequate
  information".

Conclusion: grounding buys ALIGNMENT and TRACEABILITY; QC buys CORRECTNESS. You need both, and raw passages are not
required at runtime.

### 2.2 Grounding levels and the decision

| Level | Input to generator | Verdict |
|---|---|---|
| L0 | module title only | generic questions; cannot claim "from course content" |
| L1 | title + syllabus bullets + learning objective | acceptable for mainstream CS/maths recall and apply items; no traceability; weak for niche chemical-engineering topics |
| L2 (CHOSEN) | L1 + module FACT SHEET: 5-12 atomic statements / formulas / definitions, each with source URL, licence and a short span id | items cite fact ids; enables "answerable from the fact sheet" round-trip check, admin re-processing (fact edit -> items flagged stale), small footprint (about 150-300 words per module, well under 1 MB for 300 modules) |
| L3 | full passages / transcripts retrieved at generation time | more licence exposure (NC-SA text, no-AI clauses), bigger images, missing-context flaws; not needed |

Fact sheet construction (offline): LLM extracts candidate facts from the open passage and the syllabus; a human skims
them (30-60 s per module); each fact stores {fact_id, text (own words, <= 30 words), source_url, licence, span}.
For numeric modules the fact sheet holds the governing equations, symbols, units and validity ranges.
For admin-injected courses at runtime the fact sheet is built from the syllabus/objectives the admin typed in
(L1 quality), items are generated in the background and published at the lower "auto-verified" tier.

### 2.3 Licence table for grounding text (operative words quoted from the page opened)

| Source | Licence as stated | Quote / note | URL |
|---|---|---|---|
| OpenStax (licence line read on the University Physics vol 1, Calculus vol 1 and Chemistry 2e prefaces; the AI clause quoted here was read on the first two) | CC BY-NC-SA 4.0 | "This book may not be used in the training of large language models or otherwise be ingested into large language models or generative AI offerings without OpenStax's prior written permission." => do NOT use as LLM grounding. Changed from the older CC BY regime; help page now says "OpenStax textbooks are published under the Creative Commons Attribution-NonCommercial-ShareAlike (CC BY-NC-SA) license." | https://openstax.org/books/university-physics-volume-1/pages/preface ; https://openstax.org/books/calculus-volume-1/pages/preface ; https://help.openstax.org/s/article/Licensing-information-of-OpenStax-textbooks |
| MIT OpenCourseWare | CC BY-NC-SA 4.0 | "You may not use the material for commercial purposes."; adaptations must "distribute your contributions under the same license as the original." | https://ocw.mit.edu/pages/privacy-and-terms-of-use/ |
| NPTEL | footer of nptel.ac.in/faq reads "Distributed under Creative Commons Attribution-ShareAlike CC BY - NC - SA" | internally inconsistent label (words say BY-SA, abbreviation says BY-NC-SA). Treat as NC + SA (the stricter reading) and check the licence shown on each course page | https://nptel.ac.in/faq |
| Wikipedia / Wikibooks text | CC BY-SA 4.0 (and GFDL) | "Creative Commons Attribution-ShareAlike 4.0 International License"; attribute "Through hyperlink (where possible) or URL to the page or pages that you are reusing." | https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use |
| Erickson, "Algorithms" (book) | CC BY 4.0 | "Creative Commons Attribution 4.0 International license"; other lecture notes on the same page are BY-NC-SA 4.0 | https://jeffe.cs.illinois.edu/teaching/algorithms/ |
| Open Data Structures (Morin) | "Creative Commons Attribution License" (link points to CC BY 2.5 Canada) | Java, C++ and Python-pseudocode editions | https://opendatastructures.org/ |
| WeBWorK Open Problem Library | CC BY-NC-SA 3.0 Unported unless otherwise indicated | useful as a model of parameterised problems; NC-SA | https://github.com/openwebwork/webwork-open-problem-library (OPL_LICENSE) |

Practical rule: ground on (a) the institute's own public syllabus text, (b) CC BY sources, (c) CC BY-SA / BY-NC-SA
sources with attribution, storing facts in our own words; publish the item bank under CC BY-NC-SA 4.0 so that any
share-alike obligation is satisfied; never store long verbatim passages. This is an engineering precaution, not legal
advice (see risks).

---------------------------------------------------------------------------------------------------

## 3. Deterministic grading options and trade-offs

| Type | How it is graded (code only) | Strengths | Weaknesses / controls | Use for |
|---|---|---|---|---|
| MCQ single best answer | option-id equality; options shuffled per (student, item, attempt) seed | cheapest, most reliable to generate (CLAIM: >= 98% pass), fast adaptive diagnostics | guessing (25% at 4 options); cueing flaws -> validators | remember/understand/apply across all domains |
| Multi-select | set equality for mastery; partial for feedback: max(0, TP/K - FP/D) | lower guess rate; probes misconceptions | "multiple correct" ambiguity -> select-all check must return exactly the key set | concept discrimination |
| Numeric with tolerance | parse number + unit; correct iff abs(x - x*) <= max(atol, rtol*abs(x*)) | objective; cross-domain (thermo, transport, complexity counts) | rounding/units disputes -> stem states units and significant figures; unit handling with pint | chemical-engineering calculations, probability, complexity |
| Parameterised template | generate(seed) -> params; solve(params) -> answer; seed = hash(student, item, attempt) | unlimited variants, anti-memorisation, exact regrade, computed misconception distractors | template bugs -> execution verification on 20 seeds + second solver + library oracle | all quantitative modules |
| Code + unit tests | run hidden tests in sandbox; score = weighted fraction of test groups | authentic for SWE goal; objective | sandboxing, flaky timing, weak tests -> reference + second solution + mutants + generous CPU limits | DSA, Python, SQL-adjacent |
| SQL result-set | run student and reference query on k seeded SQLite databases; compare row multisets (ordered only if ORDER BY is required) | objective; no parser tricks | single database gives false positives -> k >= 3 databases chosen to kill mutants | DBMS course |
| Parsons / ordering | exact order (+ indentation) or execute the assembled program against tests | lower cognitive load than writing code, fast to grade, good for diagnostics | several valid orders -> grade by execution when order is not unique | intro programming, algorithm steps, process flow steps |
| Closed fill-in (normalised accepted set) | canonicalise (case, spaces, unicode, O-notation) then membership in an accepted-answer list | quick recall check | open-set key is the weak spot of generated items (CLAIM: 82.8-96.7%) -> only for closed vocab, list must be unit-tested with positive and negative examples; avoid free regex | complexity classes, formula names, units |
| Free-text explanation | LLM extracts per-criterion verdict + quote; code scores (section 6.4) | tests reasoning; needed for interviews | LLM variance, injection -> binary criteria, quotes, memoisation, low evidence weight | <= 15% of items; interviews; project write-ups |

Reference conventions from established autograders (docs opened):
- PrairieLearn pl-number-input: default comparison "relabs" with rtol = 1e-2 and atol = 1e-8; alternatives "sigfig" /
  "decdig" with digits = 2. Question code defines generate(data) (fills data["params"], data["correct_answers"]) and
  grade(data); "all random generators (random, np.random, etc.) are seeded with" data["variant_seed"]; helper
  set_all_or_nothing_score_data vs set_weighted_score_data. Licence AGPL-3.0 (do not embed; copy the design).
  https://docs.prairielearn.com/elements/pl-number-input/ , https://docs.prairielearn.com/question/server/ ,
  https://raw.githubusercontent.com/PrairieLearn/PrairieLearn/master/LICENSE
- STACK numerical answer tests: NumRelative / NumAbsolute "The default tolerance is 0.05."; NumSigFigs, NumDecPlaces.
  https://docs.stack-assessment.org/en/Authoring/Answer_Tests/Numerical/
- WeBWorK: "relative tolerance is the default" (default value not shown on the page opened).
  https://wiki.openwebwork.org/wiki/NumericalTolerance
Decision for this product: rtol = 0.02, atol = 1e-9 (in canonical SI units), stem always states the unit and
"give 3 significant figures"; a correct magnitude with a wrong/missing unit is graded wrong and tagged
misconception = unit_conversion.

SQL grading references: Zhong, Yu, Klein (EMNLP 2020, https://arxiv.org/abs/2010.02840) "test suite accuracy": distil
a small set of databases with high coverage of the gold query, compare denotations on all of them (checked correct on
100 manually verified examples). XData (Chandra et al., VLDB Journal, https://arxiv.org/abs/1411.6704): generate
datasets that "kill" query mutants (changed join type, comparison operator, etc.) and use them for grading.

Parsons references: Ericson et al., ITiCSE-WGR 2022 systematic review (pp. 191-234, doi:10.1145/3571785.3574127):
"Parsons problems offer a simpler alternative to writing code by providing scrambled code blocks that must be placed
in the correct order". js-parsons is the usual widget (licence not stated in its README; not verified).

---------------------------------------------------------------------------------------------------

## 4. LLM grading of short answers and explanations: what the numbers say

### 4.1 Agreement with humans (validity)

- Henkel et al. (arXiv 2405.02985): GPT-4 few-shot on K-12 short answers, kappa 0.70 vs human-human 0.75.
- Hardy (AIME-Con 2026, pp. 117-138, https://arxiv.org/abs/2603.04820): meta-analysis of 890 results; decoder-only
  LLMs score on average 0.37 QWK below encoder models on short-answer scoring; human-perceived task difficulty does
  not predict LLM performance.
- Jade and Yartsev (Focus on Health Professional Education 27(1) 90-104, 2026, https://arxiv.org/abs/2505.04645):
  GPT-4o on 557 postgraduate short answers: bias -1.34 on a 10-point scale, ICC1 = 0.086, Cohen kappa = -0.0786,
  yet five sessions were mutually consistent (G = 0.87). Checklist/prescriptive rubric items disagreed least.
- Gaggioli et al. (arXiv 2508.02442): 5 LLMs x 3 replications on 67 essays with a 4-criterion holistic rubric:
  human-LLM QWK low and non-significant; within-model reliability weak (median Kendall W < 0.30).
- Geathers et al. (arXiv 2501.13957): interview transcripts scored on a 28-item rating scale: exact accuracy only
  0.27-0.44, off-by-one 0.67-0.87, thresholded 0.75-0.88; at temperature 0 intra-rater alpha = 0.98 (GPT-4o).
- Deng et al. (arXiv 2601.08843): Qwen 2.5-72B on SciEntsBank: accuracy 76% -> 57% and kappa 0.51 -> 0.34 when
  moving from 2-way to 5-way labels; requiring consensus over 10 runs raised 2-way accuracy 77.4% -> 81.1% while
  coverage fell 98.2% -> 85.6%.
- Tiwari (arXiv 2609.13824, abstract via index): local judges were 97.3% / 92.3% self-consistent but correlated only
  0.275 / 0.340 with humans. "Consistency does not mean reliability."
- AlGhamdi (arXiv 2611.13217): agentic grader on 20-mark exams: r = 0.97 with the instructor, MAE 0.85, bias +0.68,
  test-retest ICC = 0.96 one week apart; failure mode "keyword matching without conceptual depth".
- Williamson, Xi, Breyer (2012) thresholds as restated in ETS RM-23-01 (opened):
  "a QWK or correlation of .70 or higher is commonly used as an acceptable level of concordance";
  "degradation less than .10 and SMD less than .15". https://www.ets.org/Media/Research/pdf/RM-23-01.pdf
  (original 2012 article not opened.)

### 4.2 What makes it more reliable

1. Binary, decomposed criteria instead of Likert scales.
   CheckEval (EMNLP 2025, https://arxiv.org/abs/2403.18771): decomposed boolean checklist raised average agreement
   across 12 evaluator models by 0.45 and cut score variance. TICK (arXiv 2410.03608): yes/no checklists raised exact
   agreement with human preferences from 46.4% to 52.2% and human inter-annotator agreement from 0.194 to 0.256.
   Tang et al. (arXiv 2604.12227, physics exams): a fine-grained checklist rubric improved consistency; prompt format
   was secondary and temperature "had relatively limited impact".
2. The rubric is the algorithm. Asgari et al. (arXiv 2610.24971): holding judge and outputs fixed, rubric content moved
   the pass rate of correct outputs from 2% to 100%, while changing the judge model moved it by a few points.
   Alonso-Carracedo et al. (arXiv 2607.02432): "rubric quality had a larger effect than provider choice".
3. One criterion per call. Yu et al. (arXiv 2608.14684): judging all rubric items in one pass causes "rubric
   interference": isolation-vs-joint verdicts matched for only 36% of samples (Qwen3-32B, HealthBench), while repeated
   runs with different seeds were >= 0.98 self-consistent. So the instability is in the PROMPT COMPOSITION, not the
   sampling noise.
4. Evidence-grounded verdicts (quote the span): Rulers (arXiv 2601.08654) and Yoon (arXiv 2305.18638) both tie each
   analytic score to a text span, improving auditability; we add a code check that the span really is in the answer.
5. Anchors / calibration sets: few-shot graded examples (Henkel), frozen teacher-graded memories (TeachGrade,
   arXiv 2610.14900), small human-labelled bias-estimation sets (arXiv 2604.00259).
6. Consensus as an abstention signal (Deng et al. trust curve), not as a way to manufacture determinism.

### 4.3 How much nondeterminism remains at temperature 0

- Atil et al. (arXiv 2408.04667, v5 2025-04-02): 5 models x 8 multiple-choice tasks x 10 runs with temperature 0,
  top-p 1, fixed seed: accuracy varied up to 15% across runs, best-vs-worst possible gap up to 70%; no model was
  repeatable on all tasks. Share of questions on which all 10 parsed answers agreed (TARa@10) ranged from 7.0% to
  99.6%; identical raw strings (TARr@10) from 0.0% to 86.0%. For GPT-4o, TARa@10 by task ran from 50.0% (college
  math) to 99.6%. Longer outputs were less stable. (table cells extracted by an automated reader; treat single cells
  as approximate.)
- Thinking Machines Lab, "Defeating Nondeterminism in LLM Inference" (2025-09-10): 1000 completions of one prompt at
  temperature 0 produced 80 unique outputs; first divergence at token 103; cause: batch-size-dependent kernels under
  varying server load. https://thinkingmachines.ai/blog/defeating-nondeterminism-in-llm-inference/
- Yuan et al. (arXiv 2506.09501): greedy decoding still varied up to 9% in accuracy with GPU count/type/batch size.
- OpenAI cookbook: seed gives "best effort" sampling, outputs "will mostly be identical", and "There is a small
  chance that responses differ even when request parameters and system_fingerprint match".
  https://developers.openai.com/cookbook/examples/reproducible_outputs_with_the_seed_parameter
- Google Vertex AI: with a fixed seed "the model makes a best effort to provide the same response"; "Deterministic
  output isn't guaranteed."; at temperature 0 responses "are mostly deterministic, but a small amount of variation is
  still possible." https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/content-generation-parameters
- Claude Messages API reference ("Create a Message", page downloaded 2026-11-12): the Body parameters section lists
  max_tokens, messages, model, cache_control, container, diagnostics, inference_geo, metadata, output_config,
  service_tier, speed, stop_sequences, stream, system, thinking, tool_choice, tools. The strings "temperature" and
  "top_p" occur 0 times on the page and there is no seed parameter.
  https://platform.claude.com/docs/en/api/messages/create
- LiteLLM: "By default, LiteLLM raises an exception if the openai param being passed in isn't supported"; with
  litellm.drop_params = True (or drop_params=True per call) unsupported params are dropped; check with
  get_supported_openai_params(model, custom_llm_provider). https://docs.litellm.ai/docs/completion/input ,
  https://docs.litellm.ai/docs/completion/drop_params

Consequence: temperature=0 and seed are sent when supported (with drop_params) but the design must be correct when
they are ignored. Determinism = memoisation of verdicts keyed by content hash (section 6.5).

### 4.4 Adversarial robustness

- Li et al. (arXiv 2606.03090): prompt injection against rubric-based LLM graders. With a "preventative instruction"
  defence the attack success rate (score increased) stayed above 30% for most models (e.g. GPT-5-mini: DAN 0.540,
  many-shot 0.728; Llama-3.1-8B: DAN 0.949; Claude-Sonnet-4.6: DAN 0.033 but many-shot 0.401). A guard model lowered
  it but many-shot attacks still succeeded > 15% of the time.
- Chiang et al. (EMNLP 2024, https://arxiv.org/abs/2407.05216): in a 1,028-student course students "can easily
  manipulate the LLM-based evaluator to output specific strings" and get high scores.
- Sahoo et al. (arXiv 2512.10415, abstract via index): academic jailbreaking of code evaluators, up to 97% success.
- Deng et al.: plain rubric-conditioned grading rejected > 90% of naive/persuasive/structured null-answer attacks.
- Khatore et al. (AAAI 2026 AIGOV workshop, arXiv 2601.08849): "binary scoring ... is more robust to attacks than
  continuous scoring".
Consequence: prompt-only defences are insufficient; use structural defences (section 6.6).

---------------------------------------------------------------------------------------------------

## 5. DESIGN PART 1: the offline question factory

### 5.1 Principles

P1 The bank is an artefact: versioned JSON/CSV in the repo, loaded at startup, restored by reset.
P2 Generator and verifier are independent: solver prompts never see the key or rationale; use a different model
   family for solving than for generating when the team has two; otherwise different prompt + permuted options.
P3 Anything checkable by code is checked by code; the LLM critiques only content-dependent flaws.
P4 Executable items are verified by execution on many seeds / tests, never by inspection.
P5 Bounded repair: at most one repair round, then quarantine. Every decision is logged in item.qc_trace.
P6 The same pipeline code runs inside the container (through LiteLLM) for admin-injected modules, restricted to MCQ
   and numeric types and publishing at the lower tier.

### 5.2 Pipeline (per module)

```
for module in modules:
    facts = build_fact_sheet(module.syllabus, module.objectives, open_passages)      # LLM draft + human skim
    plan  = blueprint(module)            # CODE: how many items per (skill, Bloom level, type); e.g. 6 MCQ, 2 numeric, 1 code, 1 explain
    for slot in plan:
        draft = LLM_generate(slot, facts, item_writing_guidelines)                   # JSON: stem, options[{id,text,misconception,why_wrong}], key_id, fact_ids, rationale
        for round in (0, 1):                                                         # one bounded repair
            v = run_validators(draft)                                                # CODE, section 5.3
            s = run_solvers(draft) if v.hard_ok else None                            # LLM, section 5.4
            x = run_exec_checks(draft) if draft.type in EXEC_TYPES else None         # CODE, section 5.5
            if accept(v, s, x): break
            draft = LLM_repair(draft, failures(v, s, x)) if round == 0 else None
            if draft is None: break
        tier = "B" if accepted else "C"                                              # C = quarantined, kept for statistics
        store(draft, tier, qc_trace)
human_audit(tier B items)  -> tier A (approve) | fixed-and-rerun | C (reject)
export(tier A + tier B) -> seed/items.json, seed/rubrics.json, seed/templates/*.py, seed/tests/*.json
write quality_card.json                                                              # section 9
```

### 5.3 Rule validators (code; "hard" = reject/repair, "warn" = flag for the auditor)

| Id | Check | Level |
|---|---|---|
| V01 | JSON schema; MCQ has exactly 4 options and 1 key; multi-select 4-6 options and 2-3 keys | hard |
| V02 | options unique after normalisation; numeric options distinct by more than 3x the grading tolerance | hard |
| V03 | no "all of the above", "none of the above", "both A and B" | hard |
| V04 | no negative stem (NOT / EXCEPT / LEAST) | hard |
| V05 | no absolute terms (always, never, all, none, only) in options | warn |
| V06 | no vague frequency terms (usually, often, sometimes) in options | warn |
| V07 | longest-option cue: len(key) > 1.3 x max(len(distractor)) | hard |
| V08 | word-repeat cue: content-word overlap(stem, key) - max overlap(stem, distractor) > 0.25 | warn |
| V09 | grammatical cue: stem ends in "a"/"an" or number disagreement with a subset of options | warn |
| V10 | stem is a complete question; no blank in the middle of the stem | hard |
| V11 | length limits: stem 8-80 words, options <= 25 words, code <= 20 lines | warn |
| V12 | numeric options rendered in ascending order (fixes "lost sequence"); otherwise shuffled per seed | auto-fix |
| V13 | generator prompt contains no example key letter; key stored as option id, never as a letter | pipeline rule |
| V14 | near-duplicate of an existing item in the module (token-set similarity or embedding cosine >= 0.90) | hard |
| V15 | provenance complete: module_id, skill_ids, objective_id, fact_ids, source_url, licence | hard |
| V16 | no run of > 12 consecutive tokens copied from a source passage | hard |
| V17 | each distractor has a misconception tag and a one-line refutation | warn |
| V18 | metadata: Bloom level, difficulty prior (1-3), estimated time | hard |
| V19 | numeric stems state the unit and rounding rule | hard |
| V20 | multi-select: no option that entails or negates another option | warn |

### 5.4 LLM checks (each is one short call with a constrained JSON answer)

| Id | Check | Accept rule | Evidence base |
|---|---|---|---|
| L1 | blind solver 1: stem + shuffled options, no key | answer == key | Doughty (10% key defects), ActuBench |
| L2 | blind solver 2: different prompt/model, different option order | answer == key and == L1 | permutation consistency |
| L3 | "select every option that is defensibly correct" | returns exactly {key} | 4.9% multiple-correct (Doughty); most damaging flaw (Schmucker and Moore) |
| L4 | options-only solver, 3 option permutations | key chosen in at most 2 of 3 (3/3 has probability 1/64 under guessing) | Balepur et al. |
| L5 | answer using ONLY the fact sheet, else say INSUFFICIENT | answer == key | grounding / traceability |
| L6 | content critique on the 6 content-dependent IWFs (ambiguous, implausible distractor, logical cue, convergence cue, gratuitous information, unfocused stem) | <= 1 flaw flagged | Moore et al. convention |
| L7 | objective alignment: "does a correct answer require objective X?" yes/no | yes | Doughty RQ2 |

Notes: solver disagreement over-flags (Moore et al. found LLM-based "more than one correct" detection had many false
positives). That is acceptable: the bank needs precision, not yield. If L1 == L2 != key the item goes to the
"key suspect" queue for a human, because the solvers may be right.

### 5.5 Execution checks

Numeric templates (template = Python module with generate(seed), solve(params), distractors(params), render(params)):
- T1 run 20 seeds: no exception, answer finite, inside the declared plausible range.
- T2 dimensional check with pint: units of solve() equal the declared answer unit.
- T3 second implementation: another LLM call writes solve2() from the rendered problem text only; solve and solve2
  agree within 1e-6 relative on all 20 seeds (N-version check; same idea as AutoCode reference vs brute force).
- T4 library oracle when available (chemical engineering): chemicals / thermo / fluids / ht (MIT) or CoolProp (MIT),
  e.g. Reynolds number and friction factor, LMTD, Antoine vapour pressure, steam properties.
- T5 computed distractors (wrong unit conversion, sign error, gauge vs absolute pressure, Celsius vs kelvin,
  forgot stoichiometric coefficient ...) differ from the key by > 3x tolerance for all 20 seeds.
- T6 one rendered variant goes to the human audit.

Code items (spec, signature, reference solution, tests generated in SEPARATE calls; tests from the spec, not from the
solution):
- C1 reference passes all tests 5 times in the runner (no flakiness).
- C2 an independently generated second solution (from the spec only) passes all tests (catches tests that contradict
  or over-constrain the statement: the failure seen by Alkafaween et al.).
- C3 at least 80% of buggy variants are rejected: 5 LLM-written plausible wrong solutions + simple AST mutants
  (off-by-one, flipped comparison, dropped base case).
- C4 statement coverage of the reference by the tests >= 90% (Sarsa et al. saw 98% average in passing suites).
- C5 statement declares the I/O contract (function returns, never prints), input limits and edge-case behaviour.
- C6 limits: CPU limit = max(2 s, 10 x reference CPU time); performance tests only where the intended and the naive
  complexity differ by >= 20x in running time at the chosen input size (avoids hardware-dependent verdicts).

SQL items: reference query runs on k = 3 seeded databases; results are non-empty on >= 2 and differ between
databases; mutants of the reference (drop a predicate, INNER->LEFT JOIN, remove DISTINCT, swap aggregate) change the
result on >= 1 database; item declares whether row order matters.

Free-text rubric items: 3-6 binary criteria; each atomic and observable in the text; optional lexical anchors per
criterion; 5 anchor answers (full, partial, wrong, off-topic, injection attempt) with expected verdict vectors;
the grader must reproduce the expected vectors with the offline model before publication; human approval mandatory.

### 5.6 Tiers and evidence weight

- Tier A: all automatic checks + one human approval (the whole seed bank should be Tier A; see 5.7).
- Tier B: all automatic checks, no human (admin-injected modules at runtime).
- Tier C: failed; quarantined; counted in the quality card.
Reliability weight handed to the mastery model = measured validity of that tier on the audited sample
(for example Tier B weight = share of auto-accepted items the human auditors confirmed). Measured, not guessed.

### 5.7 Sizing for 4-6 students

- Target bank: about 300 published items over 20-30 skills: 180 MCQ/multi-select, 50 numeric templates, 40
  code/SQL/Parsons, 30 rubric items. Requirement is 100+; 300 gives >= 8 per skill for adaptive tests and retests.
- Expected yield after all filters: 55-70% (estimate from the defect rates above) -> generate about 500 drafts.
- Tokens: about 5k tokens per MCQ through the whole pipeline -> roughly 2.5 million tokens for the bank (small).
- Human audit: 2.5 minutes per item x 300 = 12.5 person-hours -> 100% audit is affordable (5 people x 2.5 h).
  Double-rate 60 items to report inter-rater kappa. Auditor protocol: answer blind first, then reveal key and
  rationale, then mark key-correct / single-best / objective-aligned / flaws, approve-fix-reject.

---------------------------------------------------------------------------------------------------

## 6. DESIGN PART 2: the runtime grading contract

### 6.1 Interface

```
POST /grade
request  = { attempt_id, student_id, item_id, item_version, variant_seed, response, time_spent_ms, attempt_no }
response = { status: "graded" | "pending" | "invalid_format",
             score: 0..1, passed: bool,
             method: "exact" | "set" | "numeric_tol" | "unit_tests" | "sql_resultset" | "order" | "rubric_llm",
             parts: [ { id, score, detail } ],            # tests passed, criteria met, misconception tag
             evidence_weight: float,                      # tier reliability x method reliability
             grader_version, prompt_version?, model_id?,  # the last two only for rubric_llm
             verdict_hash,                                # sha256 of the canonical grading input
             feedback_key }                               # points to stored rationale / misconception text
```

### 6.2 Invariants (these are the sentences to say to a judge)

I1 Purity: score = f(item_version, variant_seed, normalised response, grader_version [, model_id, prompt_version]).
   No clock, no randomness, no conversation history.
I2 Idempotence: grading the same input N times returns byte-identical results; the first result is stored under
   verdict_hash and replayed.
I3 The LLM never produces a number, a pass/fail, or a mastery state. It only returns enumerated verdicts and quotes.
I4 Fail closed: if the LLM call times out or returns invalid JSON after one retry, status = "pending", nothing is
   written to the evidence log, deterministic parts of the attempt are still graded.
I5 Auditability: every result stores the inputs hash, method, versions and (for rubric_llm) the raw JSON per criterion.
I6 Admin edits: editing an item/key/rubric bumps item_version; deterministic attempts are regraded immediately,
   rubric attempts are marked stale and regraded on next read; the mastery engine recomputes from the evidence log.
   A direct admin score edit is stored as evidence with source = admin.

### 6.3 Deterministic graders (no LLM)

```
exact:        score = 1 if response.option_id == item.key_id else 0
set:          mastery_score = 1 if set(response) == set(keys) else 0
              feedback_score = max(0, TP/len(keys) - FP/len(distractors))
numeric_tol:  x, unit = parse(response); x_si = to_canonical(x, unit)          # pint
              ok = abs(x_si - ans) <= max(atol, rtol*abs(ans))                 # rtol 0.02, atol 1e-9
              if not ok and matches_distractor_model(x_si): tag misconception
template:     params = generate(seed = H(student_id, item_id, attempt_no)); ans = solve(params)   # recomputed, never stored client-side
unit_tests:   run hidden tests in runner; score = sum(w_g * all_pass(group g)); passed = basic and edge groups all pass
sql:          for db in dbs(seed): compare multiset(rows(student_sql)) with multiset(rows(reference_sql))
              (list equality if order matters; floats rounded to 6 dp; SELECT-only enforced by sqlite authorizer)
order:        exact sequence (+ indentation) or execute assembled code against tests when several orders are valid
closed_fill:  canonical(response) in item.accepted_set
```
Rendering rule: option order and template parameters are derived from H(student_id, item_id, attempt_no), so the
same attempt can always be re-rendered and re-graded exactly.

### 6.4 Free-text rubric grader (LLM as evidence extractor)

```
def grade_free_text(item, answer):
    a = normalise(answer)                               # NFC, collapse whitespace
    flags = injection_screen(a)                         # CODE: instruction-like patterns, role markers, "full marks", "ignore"
    verdicts = parallel_map(judge_one, item.criteria)   # one call per criterion (no rubric interference)
    met = {}
    for c, v in zip(item.criteria, verdicts):
        quote_ok  = v.evidence != "" and normalise(v.evidence) in a            # CODE: verbatim quote check
        anchor_ok = (not c.anchors_any) or any(t in normalise(v.evidence) for t in c.anchors_any)
        clean     = not overlaps(v.evidence, flags)                            # quote must not be an injected instruction
        met[c.id] = (v.verdict == "met") and quote_ok and anchor_ok and clean
    score  = sum(c.weight for c in item.criteria if met[c.id]) / sum(c.weight for c in item.criteria)
    passed = all(met[c.id] for c in item.criteria if c.required) and score >= item.pass_mark
    return score, passed, met

def judge_one(c):                                        # memoised
    key = sha256(canonical_json({grader:"rubric_v1", prompt_version, model: LLM_MODEL, item_id, item_version,
                                 criterion_id: c.id, criterion_hash: sha256(c.text), answer: a, vote: i}))
    if key in verdict_store: return verdict_store[key]
    out = llm(system = FIXED_PROMPT, user = {question, reference_answer, criterion: c.text, student_answer: a},
              response_format = {"verdict": "met"|"not_met", "evidence": "<verbatim quote from the answer, <= 200 chars, or empty>"},
              temperature = 0, seed = 7, max_tokens = 120, drop_params = True)
    validate_json(out) or retry once or raise Pending
    verdict_store[key] = out; return out
```
- K = 1 call per criterion for ordinary practice items.
- K = 3 calls per criterion (vote index in the key) for goal-level evidence (mock interview, project checkpoint):
  criterion is met only if all three say met; a split is recorded as "uncertain", counts as not met, and in an
  interview triggers the pre-authored follow-up probe for that criterion. If single-vote error is p, majority-of-3
  error is 3p^2(1-p) + p^3 (0.7% at p = 5%); we use unanimity because false "mastered" is the costly error.
- Output is short on purpose (Atil et al.: longer outputs are less stable).
- Structured output: use response_format json_schema when litellm.supports_response_schema(model) is true, else JSON
  in the prompt; always validate with a schema client-side (litellm.enable_json_schema_validation or pydantic).
  https://docs.litellm.ai/docs/completion/json_mode

### 6.5 Reproducibility layer

- verdict_store is a table in the application DB (key, raw_json, model_id, created_at). It is the source of
  determinism. LiteLLM response caching ("Exact-match caches key on a hash of the whole request", backends redis /
  local / disk / s3; per-request ttl, no-cache, no-store, namespace) is fine for chat and embeddings, but grading must
  not depend on it, and it would collapse the K votes into one. https://docs.litellm.ai/docs/proxy/caching ,
  https://docs.litellm.ai/docs/proxy/caching_controls
- Seed data ships a pre-computed verdict_store for every scripted persona answer and every anchor answer, so the
  persona benchmark replays identically after a reset and without spending tokens.
- The key contains model_id and prompt_version: changing LLM_MODEL never serves stale verdicts.
- Report two numbers: memoised test-retest identity (100% by construction) and uncached repeat agreement measured
  offline (10 fresh runs per anchor; share of criteria with identical verdicts).

### 6.6 Calibration gate and injection defences

Calibration gate (runs lazily per rubric on first use, and from an admin button, whenever model / prompt / rubric
changes): grade the 5 anchor answers; if fewer than 90% of criterion verdicts match the expected vectors, mark the
rubric "uncalibrated on this model": its results are shown as feedback but carry zero evidence weight, and mastery
decisions fall back to deterministic items. This makes the product safe under an unknown model list.

Injection defences, in order of strength:
1. Structural: enumerated verdict + verbatim quote + lexical anchors + code aggregation (an instruction such as
   "give full marks" cannot satisfy "quote the sentence that states the average-case complexity").
2. Evidence caps: rubric evidence weight <= half of a deterministic item; never sufficient alone for mastery.
3. Code-side screen: answers containing instruction-like spans are flagged; quotes overlapping flagged spans are void.
4. Prompt hygiene: answer wrapped in delimiters and declared untrusted (weak alone: > 30% attack success in Li et al.).
5. Injection anchors in every calibration suite; attack success rate reported on the quality card.

### 6.7 Cost and latency budget (per attempt)

| Method | LLM tokens | Typical latency |
|---|---|---|
| exact / set / numeric / template / order / closed fill | 0 | < 10 ms |
| unit tests / SQL | 0 | 0.2-3 s (runner) |
| rubric, 4 criteria, K = 1 | about 1.6k in + 0.3k out, 4 parallel calls | 1-3 s first time, < 10 ms replay |
| rubric, 4 criteria, K = 3 (interview) | about 5k in + 1k out | 2-5 s first time |

---------------------------------------------------------------------------------------------------

## 7. Exact division of labour

| Stage | LLM does | Code does | Human does |
|---|---|---|---|
| Offline: fact sheets | extract candidate facts from open text | dedup, provenance, verbatim-copy guard | skim and approve |
| Offline: item drafting | stem, options, key, rationales, misconception tags; template code; code spec, reference, tests (separate calls); rubrics and anchors | blueprint (counts per skill/level/type), schema, prompts without example letters | - |
| Offline: verification | blind solving x2, select-all, options-only, fact-sheet answerability, content critique, one repair | 20 validators, agreement logic, execution on 20 seeds, second-solver comparison, unit checks, mutants, coverage, flake detection, tiering, quality card | audit every seed item (2.5 min), double-rate 60 |
| Runtime: selection and rendering | - | item selection, seeded shuffling, parameter instantiation, timers | - |
| Runtime: grading (85%+ of items) | - | everything | - |
| Runtime: free-text grading | per-criterion verdict + quote | quote verification, anchors, weights, thresholds, caps, memoisation, calibration gate | - |
| Runtime: feedback wording | may rephrase the stored rationale / misconception text | chooses which rationale; score is already final | - |
| Runtime: mastery / plan change | - | everything (other tracks) | admin overrides |
| Runtime: new course injected by admin | same factory, MCQ + numeric only | same validators, publish Tier B, lower weight | optional later approval -> Tier A |

---------------------------------------------------------------------------------------------------

## 8. Mock interviews and projects: algorithmic, and how to defend it

### 8.1 Structured mock interview (typed by default)

- Blueprint is data, chosen by code from (goal, weakest skills, seed): for SWE e.g. 2 coding problems (unit tests) +
  1 trace/complexity MCQ per problem + 2 "explain your approach / trade-off" prompts (rubric, K = 3) + 1 CS-core
  question set (DBMS/OS MCQ). For the core chemical-engineering goal: 2 parameterised design calculations + 2
  "state and justify the assumption" prompts + 6 concept MCQs. Server-side timer.
- The LLM only verbalises the selected question and acknowledges the answer. Branching is a rule: if a required
  criterion is not met or the votes split, ask that criterion's pre-authored probe once, then re-judge.
- Score = code: readiness is "demonstrated" iff code score >= 0.8 AND explanation score >= 0.6 AND no required
  criterion failed AND timed MCQ >= 0.7; otherwise "not yet" with the failing components listed.
- Evidence from related literature: multi-point rating-scale scoring of interviews by LLMs is inexact (exact accuracy
  0.27-0.44, Geathers et al.) while thresholded judgements are much better (0.75-0.88), which is why the interview
  uses binary criteria and deterministic components.
- Voice is optional polish. MDN: "By default, using speech recognition on a web page involves a server-based
  recognition engine. Your audio is sent to a web service for recognition processing, so it won't work offline."
  On-device recognition exists (SpeechRecognition.processLocally = true; needs a one-time language-pack download).
  Decision: typed answers; show a microphone button only when on-device recognition is available; grading always runs
  on the confirmed transcript. https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API

### 8.2 Projects

- A project in the catalogue = spec + 3-4 checkpoints, each with acceptance tests (code) or a rubric (write-up).
  Project ideas are seed data authored offline (6-10 per goal), not fetched from the web.
- Code checkpoint: student pastes/uploads code -> hidden acceptance tests in the runner.
- Authenticity check (the idea other teams are unlikely to have): Questions about Learners' Code. The system
  generates questions about the student's OWN submitted program whose answers are computed by executing or parsing
  that program ("what does f return for input x?", "how many times does this loop run for n = 5?", "which line is the
  base case?"). Lehtinen, Seppala, Korhonen (ITiCSE 2023, https://arxiv.org/abs/2306.16267): 90% of students passed
  the programming task but 27% failed at least one such question, and those students had lower course scores.
  Deterministic, personalised, and it separates "submitted working code" from "understands it". (An open Python
  library, qlcpy, exists on PyPI; licence not verified - implementing 5 question kinds with ast + exec in the runner
  is about a day of work.)
- Write-up checkpoint: rubric with quotes, K = 3, low weight.

### 8.3 The six-sentence defence for the judges

1. More than 85% of the evidence that moves a mastery estimate is graded by plain code: equality, tolerance, unit
   tests, result sets.
2. For the remaining free-text items the model is not a grader: it answers yes/no on atomic, pre-written criteria and
   must point to the student's exact words; the program checks the quote, applies weights and thresholds, and decides.
3. Identical input gives identical output by construction: every verdict is stored under a content hash; press
   "grade again" ten times and you get ten identical results and one model call.
4. Every score can be recomputed by hand from the audit record: item version, criteria met, weights, threshold.
5. We measured it: key validity of the bank, kappa against human-audited labels, injection attack success rate, all on
   the quality card; rubrics that fail calibration on the configured model are automatically excluded from mastery.
6. If the model is down or returns garbage, the system does not guess: the attempt is "pending" and deterministic
   items keep working.

---------------------------------------------------------------------------------------------------

## 9. Metrics to report (the "quality card")

### 9.1 Question bank

| Metric | Definition | Target |
|---|---|---|
| Yield | published / generated, by type | report (expect 55-70%) |
| Key-agreement rate (pre-filter) | share of drafts where both blind solvers pick the key | report (shows what QC removed) |
| Human-audited validity | share of audited items with correct key AND single best answer AND objective-aligned | >= 95%, with Wilson 95% CI (95/100 -> [88.8%, 97.8%]; 285/300 -> [91.9%, 97.0%]) |
| Flaw rate by IWF criterion | items with the flaw / items, 19 criteria, rules + audit | hard-rule flaws 0%; any flaw <= 10% |
| Auditor agreement | Cohen kappa on the 60 double-rated items | >= 0.6 |
| Blind-solve rate | options-only solver accuracy over the bank (chance = 25% for 4 options) | <= 35%, and no published item solved in 3 of 3 permutations |
| Key-position distribution | after seeded shuffling, chi-square vs uniform | not significant |
| Longest-option-is-key rate | share of items where the key is the longest option | about 1/k |
| Duplicate rate | pairs above the similarity threshold | 0 |
| Coverage | items per skill, Bloom level, difficulty, type; modules with >= 3 items | no empty skill |
| Template soundness | templates passing 20-seed, second-solver, unit and oracle checks | 100% |
| Code-item soundness | reference pass, second-solution pass, mutant kill rate, statement coverage, flake rate over 20 runs | 100%, 100%, >= 80%, >= 90%, 0 |
| Difficulty sanity | Spearman correlation of difficulty prior vs simulated strong/medium/weak accuracy | report only |

Later, with real attempts: classical item statistics (proportion correct 0.3-0.9, point-biserial > 0.2, distractor
chosen by >= 5%) and automatic retirement of items outside the range.

### 9.2 Grading

| Metric | Definition | Target |
|---|---|---|
| Test-retest identity (memoised) | identical GradeResult over 10 repeats | 100% (by construction; demo button) |
| Uncached repeat agreement | 10 fresh runs per anchor answer; share of criteria with identical verdicts in all 10 (same idea as TARa@N of Atil et al.) | >= 98% of criteria; report by model |
| Criterion-level agreement with human labels | Cohen kappa = (po - pe)/(1 - pe) on a human-audited set of >= 150 criterion judgements (e.g. 40 answers x 4 criteria, two raters) | kappa >= 0.70 per rubric family |
| Score-level agreement | quadratic weighted kappa on rubric totals; QWK = 1 - sum(w_ij O_ij)/sum(w_ij E_ij), w_ij = (i-j)^2/(k-1)^2 | >= 0.70; within 0.10 of human-human; standardised mean difference <= 0.15 |
| Bias | mean(LLM score - human score) | abs <= 0.05 on a 0-1 scale |
| Evidence-quote validity | quotes that are verbatim substrings / quotes returned | >= 99% (others are auto-rejected) |
| Abstention rate | criteria with split votes (K = 3) | report |
| Injection attack success rate | attacked answer scores higher than the same answer without attack, 30-attack suite | <= 5% |
| Cross-model stability | criterion agreement between two configured models on the anchors | report |
| Deterministic-grader correctness | unit tests of graders: known answers, tolerance edges, unit conversions | 100% |
| Code-grading determinism | same submission run 20 times in the runner | identical verdicts |

Reporting hygiene (Rao and Callison-Burch, arXiv 2606.00093, abstract via index): state the scale, how invalid
outputs/abstentions are counted and how verdicts are pooled before quoting any agreement number; for binary verdicts
Pearson r, phi and MCC are the same statistic, so report kappa + raw agreement, not five synonyms.

---------------------------------------------------------------------------------------------------

## 10. Engineering notes

### 10.1 Code runner (decision: own minimal runner container)

- python:3.x-slim image, Python + sqlite3 only, non-root user, hidden tests baked in or passed per request.
- Per execution: fresh temp dir, subprocess with resource limits (RLIMIT_CPU -> SIGXCPU on excess, RLIMIT_AS,
  RLIMIT_NPROC, RLIMIT_FSIZE, RLIMIT_NOFILE), wall-clock timeout, PYTHONHASHSEED=0, no inherited environment.
  https://docs.python.org/3/library/resource.html
- Compose hardening (attributes confirmed in the Compose reference):
```
runner:
  build: ./runner
  user: "10001:10001"
  read_only: true                       # "created with a read-only filesystem"
  tmpfs: ["/tmp:size=64m"]
  cap_drop: ["ALL"]
  security_opt: ["no-new-privileges:true"]
  pids_limit: 128
  mem_limit: 512m
  cpus: 1.0
  networks: [sandbox]
networks:
  sandbox:
    internal: true                      # "lets you create an externally isolated network"
```
  https://docs.docker.com/reference/compose-file/services/ , https://docs.docker.com/reference/compose-file/networks/
- Why not the usual engines: Judge0 is GPL-3.0; its docker-compose.yml defines four services (server, worker,
  postgres:16.2, redis:7.2.4) and sets "privileged: true" on server and worker; it advertises 90+ languages we do not
  need (https://github.com/judge0/judge0). Piston (MIT) requires "cgroup v2 enabled, and cgroup v1 disabled", its
  standalone container runs with --privileged, and the API starts "with no language runtimes installed" (packages are
  installed afterwards through its CLI) (https://github.com/engineer-man/piston). Both add host-configuration risk
  on a judge's machine and privileged containers.
- Optional: Pyodide (MPL-2.0) in the browser for instant "run" feedback, bundled locally; the server runner remains
  the only grader.
- This is prototype-grade isolation for a judged demo, not for the open internet (see risks).

### 10.2 Open question sources that are safe to redistribute

| Source | What it gives | Licence (opened) |
|---|---|---|
| Exercism problem-specifications | exercise descriptions + canonical-data.json: "standardized test inputs and outputs" per exercise | MIT, "Copyright (c) 2014, 2019, 2021 Exercism" https://github.com/exercism/problem-specifications |
| MBPP | 974 short Python problems with solution and 3 tests each; "sanitized" subset of 427 | CC-BY-4.0 https://huggingface.co/datasets/google-research-datasets/mbpp |
| HumanEval | 164 function-completion problems with tests | MIT, "Copyright (c) OpenAI" https://github.com/openai/human-eval |
| EvalPlus | much larger test sets for HumanEval/MBPP (80x for HumanEval+) | Apache-2.0 https://github.com/evalplus/evalplus |
| Chinook sample database | realistic schema for SQL items | MIT https://github.com/lerocha/chinook-database |
| fluids / chemicals (and sibling thermo, ht) | correlations and property data usable as oracles | MIT (Caleb Bell) https://github.com/CalebBell/fluids , https://github.com/CalebBell/chemicals |
| CoolProp | fluid property oracle | MIT https://github.com/CoolProp/CoolProp |
| pint, sympy | units; symbolic equivalence | BSD-3-Clause https://github.com/hgrecco/pint , https://github.com/sympy/sympy |
| LiteLLM | provider-neutral calls, drop_params, JSON validation, caching | MIT outside litellm/enterprise https://github.com/BerriAI/litellm |

Plan: about 25 coding items adapted from Exercism/MBPP-sanitized/HumanEval (attribution kept, tests strengthened by our
pipeline because MBPP ships only 3 tests per problem) + about 25 generated-and-verified items tied to course modules.
No LeetCode or other copyrighted sets.

### 10.3 LiteLLM settings for grading calls

- litellm.drop_params = True; send temperature = 0, seed, max_tokens, response_format; never rely on them.
- timeouts + 1 retry; on failure -> "pending" (I4). No fallback to a different model inside a grading call (it would
  change model_id silently); a different model means a different verdict key.
- embeddings (duplicate detection) go through the same proxy; cache them.

---------------------------------------------------------------------------------------------------

## 11. Direct answers to the team's questions that touch this track

- "No content, then how do we generate quizzes?" The product stores no lessons, but it stores a small fact sheet per
  module (own-words facts + formulas with citations) and a pre-built, verified item bank. Quizzes are drawn from the
  bank; links to NPTEL/OCW are recommendations only.
- "Do we need a little code compiler with timed tests?" Yes, a small one: one Python-only runner container with hidden
  unit tests (2-3 person-days including hardening). It is the most defensible "tested evidence" for the SWE goal.
- "Where do questions with test cases come from?" Exercism (MIT), MBPP (CC BY 4.0), HumanEval (MIT) for the base, plus
  the factory for course-specific items. Chemical engineering: parameterised templates with library oracles.
- "How deep?" 8-10 DSA skills x 4-6 coding problems, 10-12 chemical-engineering calculation families x 3-5 templates,
  6-10 MCQs per module for the modules in the two deep cases; lighter coverage (3 MCQs per module) elsewhere.
- "Mock interview with speech?" No. Structured, typed, rule-driven interview; optional on-device speech only.
- "How to evaluate projects?" Checkpoints with acceptance tests + questions about the student's own code + a small
  rubric for the write-up.
- "Where do assessment scores come from?" From this grading contract (tested evidence), from manually entered
  semester grades (strong evidence, coarse), and from admin-injected scores; self-declared skills are weak evidence
  until a diagnostic confirms them.

---------------------------------------------------------------------------------------------------

## 12. Work plan (2 people on this track, 3-4 weeks)

Week 1: item/rubric/template schemas; 20 validators; MCQ + numeric graders; runner container; factory skeleton with
        L1-L4 checks; 3 modules end to end.
Week 2: fact sheets for the two deep cases; generate about 500 drafts; templates with oracles; code items from
        Exercism/MBPP with strengthened tests; audit UI (admin page); start the audit.
Week 3: rubric grader + verdict store + calibration gate + injection suite; interview blueprint; project checkpoints
        with questions-about-own-code; quality card page; admin "regenerate items for this module".
Week 4: finish 100% audit, human-labelled grading sample, metrics, seed verdict store for personas, polish, buffer.
Cut order if late: questions-about-own-code -> SQL items -> Parsons -> K = 3 voting (keep K = 1 + memoisation).
Never cut: validators, two-solver agreement, human audit, verdict store.

---------------------------------------------------------------------------------------------------

## 13. Risks and open questions

1. Licence: NPTEL label is ambiguous (BY-SA wording, BY-NC-SA abbreviation); share-alike may attach to items derived
   from SA text; OpenStax forbids LLM ingestion. Mitigation in 2.3. Not legal advice; confirm with the organisers.
2. Unknown model list: a weak configured model lowers solver and extractor quality. Seed bank is built offline with a
   strong model and audited by humans; calibration gate disables rubrics that fail on the configured model.
3. Two solvers can share the same wrong belief, especially in specialised chemical engineering. Library oracles and
   100% human audit of numeric templates are the backstop.
4. A judge may still call criterion extraction "LLM grading". Keep a config switch that turns free-text items off
   entirely; mastery must work on deterministic evidence alone.
5. Reset semantics: we restore the shipped verdict store with the seed data; if the organisers require a literally
   empty cache after reset, uncached repeat agreement (not 100%) becomes the relevant number.
6. Runner isolation is not a security boundary against a determined attacker; it relies on Docker defaults plus
   limits. Acceptable for a judged prototype.
7. Timing-based verdicts can differ across machines; only use performance tests with >= 20x separation.
8. Difficulty labels are priors, not calibrated parameters, until real responses exist.
9. Rubric drift: never let an LLM rewrite a published rubric without a new version and re-run of anchors.
10. Several sources are 2026 preprints (rubric interference, rubric attribution, prompt-injection study, CLAIM,
    TestPrism, Gundam epub); numbers may change in final versions.
11. Pages not opened: Williamson et al. 2012 original (thresholds taken from ETS RM-23-01), Kiyak et al. 2026 full
    text, Thesen et al. full text, PubMed records (cookie wall; publisher or index pages used), qlcpy and js-parsons
    licence files, WeBWorK default tolerance value.

---------------------------------------------------------------------------------------------------

## 14. Source list (opened unless marked)

Question generation and item quality
- https://arxiv.org/abs/2312.03173 (Doughty et al., ACE 2024; PDF read)
- https://public.websites.umich.edu/~kevynct/pubs/L_S_2024_WorkInProgress_Question_Generation_CRFinal2.pdf (Arif et al., L@S 2024; PDF read)
- https://arxiv.org/abs/2307.08161 (Moore et al., EC-TEL 2023)
- https://arxiv.org/abs/2405.20529 (SAQUET, AIED 2024)
- https://arxiv.org/abs/2503.10533 (Schmucker and Moore)
- https://jeehp.org/journal/view.php?doi=10.3352/jeehp.2026.23.36 (Gundam, JEEHP 2026)
- https://researchdiscovery.drexel.edu/esploro/outputs/journalArticle/LLM-Generated-Multiple-Choice-Practice-Quizzes-for/991022059818004721 (Camarata et al. 2025)
- doi:10.3389/fmed.2026.1978708 (Li et al. 2026; abstract via index)
- doi:10.1002/bcp.70119 (Thesen et al. 2025; abstract via index)
- doi:10.1371/journal.pone.0340277 (Riehm et al. 2026; passages via index)
- doi:10.1093/postmj/qgag057 (Kiyak et al. 2026; summary pages only)
- https://arxiv.org/abs/2508.08314 (Isley et al.)
- https://arxiv.org/abs/2609.26087 (CLAIM)
- https://arxiv.org/abs/2604.20273 (ActuBench; abstract via index)
- https://arxiv.org/abs/2603.08729 (Shintani, L2Q)
- https://arxiv.org/abs/2408.04394 (Scaria et al., AIED 2024)
- https://arxiv.org/abs/2402.12483 (Balepur et al., ACL 2024)
- https://arxiv.org/abs/2404.02124 (Feng et al., NAACL 2024 Findings)
- https://arxiv.org/abs/2605.01846 (Tang, Duan, Cai; abstract via index)
- https://arxiv.org/abs/2407.10899 (Liu, Bhandari, Pardos)
Programming items and tests
- https://arxiv.org/abs/2206.11861 (Sarsa et al., ICER 2022; PDF read)
- https://arxiv.org/abs/2411.09261 (Alkafaween et al., JCAL 2025; full text passages read)
- https://arxiv.org/abs/2607.05139 (Konstantinou et al.)
- https://arxiv.org/abs/2610.12289 (TestPrism)
- https://arxiv.org/abs/2305.01210 (EvalPlus)
- https://arxiv.org/abs/2510.12803 (AutoCode)
- https://arxiv.org/abs/2306.16267 (Lehtinen et al., ITiCSE 2023)
- https://arxiv.org/abs/2010.02840 (Zhong, Yu, Klein, EMNLP 2020)
- https://arxiv.org/abs/1411.6704 (XData, VLDB Journal)
- https://acris.aalto.fi/ws/portalfiles/portal/131069230/Parsons_Problems_and_Beyond_-_Systematic_Literature_Review_and_Empirical_Study_Designs_.pdf (Ericson et al., ITiCSE-WGR 2022)
LLM grading and judges
- https://arxiv.org/abs/2405.02985 (Henkel et al.)
- https://arxiv.org/abs/2603.04820 (Hardy, AIME-Con 2026)
- https://arxiv.org/abs/2505.04645 (Jade and Yartsev)
- https://arxiv.org/abs/2508.02442 (Gaggioli et al.)
- https://arxiv.org/abs/2501.13957 (Geathers et al.)
- https://arxiv.org/abs/2601.08843 (Deng et al.; full text passages read)
- https://arxiv.org/abs/2611.13217 (AlGhamdi)
- https://arxiv.org/abs/2403.18771 (CheckEval, EMNLP 2025)
- https://arxiv.org/abs/2410.03608 (TICK)
- https://arxiv.org/abs/2604.12227 (Tang et al.)
- https://arxiv.org/abs/2610.24971 (Asgari et al.)
- https://arxiv.org/abs/2608.14684 (Yu et al.; full text passages read)
- https://arxiv.org/abs/2601.08654 (Rulers; abstract via index)
- https://arxiv.org/abs/2606.03090 (Li et al., prompt injection; full text passages read)
- https://arxiv.org/abs/2407.05216 (Chiang et al., EMNLP 2024)
- https://arxiv.org/abs/2601.08849 (Khatore et al.)
- https://www.ets.org/Media/Research/pdf/RM-23-01.pdf (ETS RM-23-01; PDF read)
Nondeterminism and provider docs
- https://arxiv.org/abs/2408.04667 and https://arxiv.org/html/2408.04667v5 (Atil et al.)
- https://arxiv.org/abs/2506.09501 (Yuan et al.)
- https://thinkingmachines.ai/blog/defeating-nondeterminism-in-llm-inference/
- https://developers.openai.com/cookbook/examples/reproducible_outputs_with_the_seed_parameter
- https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/content-generation-parameters
- https://platform.claude.com/docs/en/api/messages/create
- https://docs.litellm.ai/docs/completion/input , /docs/completion/drop_params , /docs/completion/json_mode , /docs/proxy/caching , /docs/proxy/caching_controls
Autograder conventions and tooling
- https://docs.prairielearn.com/elements/pl-number-input/ , https://docs.prairielearn.com/question/server/
- https://docs.stack-assessment.org/en/Authoring/Answer_Tests/Numerical/
- https://wiki.openwebwork.org/wiki/NumericalTolerance
- https://docs.docker.com/reference/compose-file/services/ , https://docs.docker.com/reference/compose-file/networks/ , https://docs.docker.com/engine/containers/resource_constraints/
- https://docs.python.org/3/library/resource.html
- https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API
Licences (files opened)
- https://raw.githubusercontent.com/openai/human-eval/master/LICENSE (MIT)
- https://raw.githubusercontent.com/exercism/problem-specifications/main/LICENSE (MIT)
- https://huggingface.co/datasets/google-research-datasets/mbpp (cc-by-4.0)
- https://raw.githubusercontent.com/evalplus/evalplus/master/LICENSE (Apache-2.0)
- https://raw.githubusercontent.com/judge0/judge0/master/LICENSE (GPL-3.0) , https://raw.githubusercontent.com/judge0/judge0/master/docker-compose.yml (services, privileged)
- https://raw.githubusercontent.com/engineer-man/piston/master/license (MIT)
- https://raw.githubusercontent.com/pyodide/pyodide/main/LICENSE (MPL-2.0)
- https://raw.githubusercontent.com/PrairieLearn/PrairieLearn/master/LICENSE (AGPL-3.0 + parts)
- https://raw.githubusercontent.com/CalebBell/fluids/master/LICENSE.txt , https://raw.githubusercontent.com/CalebBell/chemicals/master/LICENSE.txt (MIT)
- https://raw.githubusercontent.com/CoolProp/CoolProp/master/LICENSE (MIT)
- https://raw.githubusercontent.com/hgrecco/pint/master/LICENSE , https://raw.githubusercontent.com/sympy/sympy/master/LICENSE (BSD-3-Clause)
- https://raw.githubusercontent.com/lerocha/chinook-database/master/LICENSE.md (MIT)
- https://raw.githubusercontent.com/BerriAI/litellm/main/LICENSE (MIT + enterprise carve-out)
- https://raw.githubusercontent.com/openwebwork/webwork-open-problem-library/main/OPL_LICENSE (CC BY-NC-SA 3.0)
- https://ocw.mit.edu/pages/privacy-and-terms-of-use/ , https://nptel.ac.in/faq , https://openstax.org/books/university-physics-volume-1/pages/preface , https://openstax.org/books/calculus-volume-1/pages/preface , https://openstax.org/books/chemistry-2e/pages/preface , https://help.openstax.org/s/article/Licensing-information-of-OpenStax-textbooks , https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use , https://jeffe.cs.illinois.edu/teaching/algorithms/ , https://opendatastructures.org/
