# Student model: knowledge tracing and reliability-weighted mastery estimation

Research notes, written 2026-11-12. Track: student model. Everything marked "opened" was read from the
primary page or PDF during this session; "search only" means the claim comes from a search-result
summary and should be re-checked before it is quoted in the report.

Files that go with these notes (same folder):

- `code/mastery.py` - reference implementation, 266 lines, stdlib only (also pasted in Appendix A)
- `code/test_mastery.py` - 13 property/unit tests, all passing (Appendix B)
- `code/sim.py`, `code/sim2.py`, `code/sim3.py` - the simulations quoted below; `code/sim_out.txt` etc. hold the raw output

---

## 0. The decision

**Build an evidence ledger plus a reliability-weighted Beta model.** Every observation about a student
(self-declared level, course grade, quiz item, timed item, coding item, project rubric, mock interview,
module completion) is one immutable row in a ledger. Mastery of a topic or skill is a pure, deterministic
function of (ledger, KB graph, config, injected clock). Each row adds weighted success and failure
pseudo-counts to a Beta distribution. The weights carry source reliability, item difficulty, attempts,
hints, response time, age, and whether the student has studied the topic since.

Two posteriors are kept per node:

- **belief** = all evidence -> `estimate` with an 80% band. Used for planning and for choosing what to test.
- **tested** = assessed evidence only -> `proven` (a lower confidence bound). Used for every mastery claim.

A grade or a self-rating can move the estimate. It can never move `proven`. That is how "completed the
course" stays separate from "demonstrated the proficiency".

MASTERED means: tested mass >= 3 item-equivalents, proven >= 0.70, and (for a skill) at least half of its
topics tested.

- Runner-up: **Elo / 1PL with an uncertainty term** (K = a/(1+bn), or Glicko-style rating deviation). It lost
  because it needs a population to calibrate item difficulty (Pelanek 2016: "the system needs at least 100
  students to get good estimates of item difficulty"), its state depends on the order of updates, its
  uncertainty is heuristic, and grades and self-ratings do not fit the "match against an item" metaphor.
- Third: **BKT**. Binary knowledge state, four parameters per skill that cannot be fitted without logs, and
  the 0.95 rule declares mastery too early when knowledge comes in degrees (Pelanek 2018; our simulation B).
- Rejected outright: deep KT (DKT, SAKT, AKT), DAS3H/KTM/Best-LR, HLR, FSRS as the core model. All of them
  are fitted to interaction logs that this product does not have.

---

## 1. What the product needs, and what that forces

| Requirement from the brief | Consequence for the model |
|---|---|
| Cold start, no historical response logs | No fitted parameters. Hand-set, interpretable defaults anchored in literature, plus a sensitivity table. |
| 5-30 observations per skill per student | Uncertainty must be explicit. Simple models only. |
| Deterministic, "grading the same thing ten times must not give ten different results" | Pure function, no sampling, no LLM, sorted summation, injected clock. |
| Admin edit must be reflected from the next question | No stored mastery state. Recompute from the ledger. Voiding an event equals deleting it. |
| Evidence of different reliability, source recorded per item | Source weight and evidence tier on every ledger row. |
| "Completed" versus "demonstrated" | Two posteriors; only assessed evidence feeds the mastery claim. |
| Attempts, time spent, hints, topics repeatedly missed | Deterministic per-event scoring; rapid-guess gate; repeated-miss flag. |
| Multi-semester plans | Time decay; STALE status; re-verification date is computable. |
| Explain why | Every number decomposes into ledger rows times weights. |

---

## 2. Candidate models compared

| Model | Needs logs to fit? | Graded / mixed-source evidence | Uncertainty | Forgetting | Explainable | Verdict here |
|---|---|---|---|---|---|---|
| BKT (Corbett and Anderson) | Yes, 4 params per skill | Only via per-source guess/slip | P(known) mixes level and certainty | No (base) | Medium | No |
| Individualised BKT (Yudelson 2013) | Yes, plus per-student params | Same | Same | No | Medium | No |
| BKT with forgetting (Khajah 2016 "BKT+") | Yes, MCMC | Same | Same | Yes | Medium | No |
| PFA (Pavlik 2009) | Yes, beta/gamma/rho per skill | Counts of successes and failures | None | No | High | Idea reused (counts) |
| R-PFA (Galyardt and Goldin 2015) | Yes | Recency-weighted proportion | None | Implicit | High | Idea reused (decay) |
| Elo, K = a/(1+bn) (Pelanek 2016) | Item difficulty needs >= 100 students | Awkward for grades | Heuristic | Via K | High | Runner-up |
| Multivariate Elo | Needs skill correlations from data | Awkward | Heuristic | Via K | Medium | No |
| IRT 1PL/2PL with EAP | Item calibration needs hundreds of responses | Possible with graded models | Proper posterior | No | Medium | Borrowed: Rasch link for difficulty |
| DAS3H / KTM / Best-LR | Yes, large | Feature engineering | None | DAS3H yes | Medium | No |
| DKT / SAKT / AKT | Yes, thousands of learners | No | None | Implicit | Low | No |
| Half-life regression | Yes, 12.9 M traces in the paper | No | None | Yes, exponential | Medium | Borrowed: p = 2^(-dt/h) |
| FSRS-6 | 21 params fitted on flashcard logs | No | None | Yes, power curve | Medium | No (flashcards, not skills) |
| LLM as knowledge tracer | No | Yes | None | No | Low, not deterministic | No (violates determinism rule) |
| **Evidence-weighted Beta (ours)** | **No** | **Native** | **Beta posterior** | **Yes** | **High** | **Yes** |

Facts behind the table, all opened unless marked:

- **Gervet, Koedinger, Schneider, Mitchell (2020), JEDM 12(3):31-54.** Nine datasets. "Logistic regression -
  with the right set of features - leads on datasets of moderate size or containing a very large number of
  interactions per student, whereas Deep Knowledge Tracing leads on datasets of large size or where precise
  temporal information matters most. Markov process methods, like Bayesian Knowledge Tracing, lag behind
  other approaches." LR led on 4 of 9 datasets, DKT on 5. Section 6.1 is titled "DKT overfits small datasets
  but LR underfits large datasets": "Logistic regression dominates on the smallest datasets (algebra05,
  bridge06, and assistments09)". Even so, the nine datasets range from 182 to 29,018 learners and from about
  189,000 to 6 million interactions, so "small" there is still far more than this product will ever log.
  https://jedm.educationaldatamining.org/index.php/JEDM/article/view/451
- **Wilson, Karklin, Han, Ekanadham (2016), EDM, arXiv:1604.02336.** "IRT-based methods consistently matched
  or outperformed DKT across all data sets at the finest level of content granularity that was tractable."
  https://arxiv.org/abs/1604.02336
- **Khajah, Lindsey, Mozer (2016), EDM, arXiv:1604.02416.** BKT extended with forgetting, abilities and skill
  discovery performs about as well as DKT; "shallow models like BKT can perform just as well and offer us
  greater interpretability and explanatory power." https://arxiv.org/abs/1604.02416
- **Liu et al. (2022), pyKT, arXiv:2206.11460.** Under a standardised protocol "the improvement of many DLKT
  approaches is minimal compared to the very first DLKT model proposed by Piech et al."
- **Schmucker, Wang, Hu, Mitchell (2022), arXiv:2109.01753.** Feature-rich logistic regression reaches mean
  AUC 0.808 against 0.767 for the previous best LR, "also outperforming state-of-the-art deep neural net
  approaches" on four very large datasets.
- **Bhattacharjee and Wayllace (2025), arXiv:2505.21517.** DKT, DKVMN and SAKT trained on past students and
  tested on entirely new students: "all models initially struggle under cold start conditions".
- **Lee and Park (2026), arXiv:2610.11135 (preprint, October 2026, not peer reviewed).** With few logged
  learners, an off-the-shelf LLM beat "the best of 28 deep KT models trained on 8 learners" (AUC .706 vs
  .689); "supervised KT catches up between 64 and 128 learners". Useful as a data-size yardstick. Not usable
  as our model because the organisers demand deterministic, algorithmic mastery.
- **Pelanek (2016), Computers and Education 98:169-179.** Elo "provides comparable performance to more
  complex models"; recommended start is U(n) = a/(1+bn) with a = 1, b = 0.05; "just 10 answers per student
  are sufficient to produce reasonable skill estimates (correlation 0.8 with the ground truth)" once item
  difficulties are known; but "the system needs at least 100 students to get good estimates of item
  difficulty", and "More complex domains, involving for example prerequisite relations among skills, require
  more involved student modeling approaches". https://www.fi.muni.cz/~xpelanek/publications/CAE-elo.pdf
- **Pavlik, Cen, Koedinger (2009), AIED.** PFA: m = sum over KCs of (beta_j + gamma_j s_ij + rho_j f_ij).
  "While the differences are not large, the PFA model has better LL, BIC, r and A'" than knowledge tracing.
  https://files.eric.ed.gov/fulltext/ED506305.pdf
- **Choffin, Popineau, Bourda, Vie (2019), EDM, arXiv:1905.06873.** DAS3H adds per-skill learning and
  forgetting curves to additive factor models and beats DASH, IRT and PFA on three datasets.
- **Piech et al. (2015) DKT, arXiv:1506.05908; Pandey and Karypis (2019) SAKT, arXiv:1907.06837** (AUC +4.43%
  on average); **Ghosh, Heffernan, Lan (2020) AKT, arXiv:2007.12324** (up to +6% AUC); **Vie and Kashima
  (2019) KTM, arXiv:1811.03388.** Abstracts opened through the paper index.
- **Settles and Meeder (2016), ACL, pp. 1848-1858.** p = 2^(-delta/h); fitted on "12.9 million student-word
  lesson and practice session traces"; "reducing error by 45%+ compared to several baselines"; "improve
  Duolingo daily student engagement by 12% in an operational user study". https://aclanthology.org/P16-1174.pdf
- **FSRS.** Official wiki (last edited 28 July 2026) describes FSRS-6 with 21 parameters and forgetting curve
  R(t,S) = (1 + factor t/S)^(-w20), factor = 0.9^(-1/w20) - 1; FSRS-4.5 used DECAY = -0.5, FACTOR = 19/81.
  A third-party page from October 2026 says an FSRS-7 with 34 parameters exists in the benchmark but has not
  shipped in Anki; not confirmed on the official wiki. FSRS descends from Ye, Su, Cao (KDD 2022), fitted on
  220 million review logs (search only).
  https://github.com/open-spaced-repetition/awesome-fsrs/wiki/The-Algorithm
- **Duolingo Birdbrain** (Bicknell, Brust, Settles, IEEE Spectrum, 5 Feb 2023): logistic regression inspired
  by IRT, one stochastic-gradient step per exercise, described as a generalisation of Elo; V2 is an LSTM.
  Scale: over 50 million learners and about a billion exercises a day. https://spectrum.ieee.org/duolingo

**What this adds up to.** Every model that beats simple baselines does so with hundreds to tens of
thousands of logged learners. With zero logs, deep and logistic KT models cannot be trained, Elo cannot
calibrate item difficulty, and BKT parameters would be guesses. The only defensible core is a transparent
model whose few parameters have plain meanings and literature-anchored defaults, with a calibration path
for later.

---

## 3. Reliability-weighted evidence fusion

### 3.1 Options

| Option | Idea | Why not / why |
|---|---|---|
| **Beta pseudo-counts by source (chosen)** | Each source adds w x s successes and w x (1-s) failures | Conjugate, closed form, order-free, explainable, unit-testable |
| Per-source BKT emissions | Each source has its own guess and slip | Still binary state; still uncalibratable |
| Evidence-centred design with a Bayes net | Explicit evidence model per task type | Right vocabulary, too heavy to parameterise in 3 weeks |
| Dempster-Shafer combination | Belief masses with explicit ignorance | Conflict handling is counter-intuitive; no natural handling of repeated graded evidence |
| Stacked logistic regression over sources | Learn the weights | Needs outcome data we do not have |

### 3.2 Why pseudo-counts are principled, not a hack

- **Tempered likelihood / power prior.** Raising a Bernoulli likelihood to a power w in [0,1] and multiplying
  by a Beta(a0, b0) prior gives Beta(a0 + w s, b0 + w (1 - s)). This is the power prior of Ibrahim and Chen
  (2000, Statistical Science 15(1):46-60), where a0 "weights the historical data relative to the likelihood
  of the current study" and "allows the investigator to control the influence of the historical data"
  (opened). Our source weight plays exactly that role.
- **Subjective logic.** Josang maps evidence counts to belief, disbelief and uncertainty:
  b = r/(W + r + s), u = W/(W + r + s), with "The non-informative prior weight W will normally be set to
  W = 2" (opened: "Fission of Opinions in Subjective Logic", 2009). Cumulative fusion is adding counts. So
  our prior strength W = 2 and our `confidence = n/(n + 2)` are the standard subjective-logic readout, and we
  get an explicit "how much we do not know" number without Dempster's rule.
- **Evidence-centred design.** Mislevy, Almond, Lukas (ETS RR-03-16, 2003; CSE Report 632, 2004): assessments
  are evidentiary arguments; "probability-based reasoning ... accumulates evidence across task performances"
  (abstract opened). In ECD terms each ledger row is an observable produced by evidence rules (our
  deterministic scoring) and linked to proficiency by a measurement model (our weight, difficulty and node
  mapping).

### 3.3 How reliable is each source? (numbers)

| Source | Finding | Reference |
|---|---|---|
| Self-evaluation of ability | Mean correlation with objective performance M = .29 (SD = .11) across 22 meta-analyses; range .09 to .63. Higher for specific, familiar, objective tasks. | Zell and Krizan (2014), Perspectives on Psychological Science 9(2):111-125. Opened (abstract). |
| Self-evaluation of ability | Mean r = .29, SD = .25, 55 studies | Mabe and West (1982), J. Applied Psychology 67(3):280-296. Search only. |
| Self-assessed knowledge | Corrected correlation with cognitive learning rho = .34 (k = 137, N = 16,951); with motivation .59, with reactions .51. Self-assessment tracks how people feel about a course more than what they learned. | Sitzmann, Ely, Brown, Bauer (2010), AMLE 9(2):169-191. Opened (table). |
| Student self-marks vs teacher marks | Closer for advanced courses, science subjects and well designed studies. Mean r = .39 reported by later sources. | Falchikov and Boud (1989), RER 59(4):395-430. Abstract opened; the .39 is search only. |
| Self-reported grades | N = 60,926; "self-reported grades are less construct valid than many scholars believe"; accuracy depends on actual performance and ability. Secondary sources give r about .82. | Kuncel, Crede, Thomas (2005), RER 75(1):63-82. Abstract opened; r is search only. |
| Course grades vs tested achievement | "teacher-assigned grades typically correlate about .5 with standardized measures of achievement. In other words, 25 percent of the variation in grades ... is attributable to a trait comparable to the trait measured by standardized tests" | Brookhart et al. (2016), RER 86(4):803-848. Opened. |
| Prior grades vs later grades | High-school GPA r+ = .40; SAT .29; performance self-efficacy (a specific expected grade) r+ = .59, "the largest effect observed"; academic self-efficacy .31. | Richardson, Abraham, Bond (2012), Psychological Bulletin 138(2):353-387. Opened. |
| Grades vs job performance | Observed r = .16, corrected "to the .30s" | Roth, BeVier, Switzer, Schippmann (1996), JAP 81(5):548-556. Search only. |
| Structured interview vs job performance | Revised operational validity .42, top-ranked; most estimates fall .10-.20 below Schmidt and Hunter (1998) | Sackett, Zhang, Berry, Lievens (2022), JAP 107:2040-2068. The .42 row opened; other rows not extracted. |

Reading: a generic self-rating is weak (r about .3). A grade is moderate (r about .5) and measures effort,
attendance and exam technique as well as skill. No single goal-level predictor exceeds about .4-.5, so
goal readiness should need two different kinds of tested evidence.

### 3.4 Turning validity into a weight

Take one medium quiz item as the unit and assume its reliability is rho1 (the usual range for a single
achievement item is about .10-.20). By Spearman-Brown, a source with validity r carries the information of

    n_eq = r^2 (1 - rho1) / (rho1 (1 - r^2))    unit items.

| rho1 | r = .29 (self) | r = .34 | r = .39 | r = .50 (grade) | r = .60 |
|---|---|---|---|---|---|
| 0.10 | 0.83 | 1.18 | 1.61 | 3.00 | 5.06 |
| 0.15 | 0.52 | 0.74 | 1.02 | 1.89 | 3.19 |
| 0.20 | 0.37 | 0.52 | 0.72 | 1.33 | 2.25 |

Chosen defaults: **self-declared 0.5, course grade 2.0** (the rho1 = .15 row). The ratio grade : self = 3.6
does not depend on rho1. The item-reliability value is our assumption; the derivation is ours, not taken
from a paper. Weights for project rubric (3.0) and mock interview (3.0) are engineering judgement: one
rubric-scored artefact is treated like three independently scored items and capped at 6 per node.

### 3.5 Product consequences

1. Ask **specific can-do questions** ("Can you write BFS from memory in 15 minutes?"), not "rate your DSA
   1-5". Zell and Krizan: accuracy is higher for specific, familiar tasks; Richardson: a specific expected
   grade correlates .59 with the outcome.
2. Manually entered grades are fine as moderate evidence; tag them `self_reported` so an admin-verified
   grade can replace them.
3. Show the three views side by side (you said / grades say / tests say). Al-Shanfari et al. (2020, UMUAI
   30:159-194, opened): when students see their confidence next to the system's model "their knowledge
   monitoring and performance improves, particularly for low-achieving students".
4. Goal-level readiness needs at least two assessed source types, one of them timed.
5. Do not place a student on one short test alone. Scott-Clayton, Crosta, Belfield (NBER Working Paper
   18457, 2012; EEPA 36(3), 2014; abstract opened): under test-only placement "roughly one in four
   test-takers in math and one in three test-takers in English are severely mis-assigned"; using transcript
   information "either instead of or in addition to test scores" could significantly reduce assignment
   errors. This is the direct evidence for fusing grades with a diagnostic instead of trusting either.
   https://www.nber.org/papers/w18457

---

## 4. Mastery thresholds in practice and what is wrong with them

| System | Rule | Source |
|---|---|---|
| BKT in Cognitive Tutors | Mastery when P(known) >= 0.95 | Corbett and Anderson (1994/95), UMUAI 4(4):253-278. Original not opened (paywall); the rule is quoted in Pelanek (2018) and Zhang et al. (2025), both opened. |
| ASSISTments skill builders | N consecutive correct, usually 3 | Kelly et al. (2015), opened |
| Khan Academy | Attempted: under 70% on an exercise. Familiar: 70-99%. Proficient: 100%, or Familiar plus correct on a mixed-skill assessment. Mastered: Proficient plus correct on a mixed-skill assessment. A missed question moves a skill down one level. | Help Center article "How do Khan Academy's Mastery levels work?", opened. (The 50/80/100 "mastery points" come from a 2018 post and are no longer shown.) |
| ALEKS | Adaptive knowledge check of "approximately 20-30 questions" (newer material says at most 25); progress knowledge checks after 20 topics learned and 5 hours; topics not retained go back into the learning path | McGraw Hill support article, opened |
| Math Academy | Mastery of prerequisites before advancing; spaced reviews; quiz difficulty tuned so "the student is expected to score about 80% on average"; a lesson is halted after too many errors; remedial reviews target key prerequisites | mathacademy.com/how-our-ai-works, opened |
| Exponential moving average | theta_k = alpha theta_(k-1) + (1 - alpha) c_k, mastery when theta >= T | Pelanek and Rihak (2018), opened |

Criticisms, with evidence:

- **The threshold matters more than the model.** Pelanek and Rihak (2018, New Review of Hypermedia and
  Multimedia 24(3):133-159; UMAP 2017 version pp. 156-163): "the choice of data sources used for mastery
  decision and the setting of thresholds are more important than the choice of a learner modeling
  technique"; "even in the best case scenario, where data perfectly correspond to model assumptions, BKT
  does not bring significant improvement over the basic mastery decision criterion"; "the decision whether
  to use response times is more consequential than the decision whether to use a learner model".
  https://www.fi.muni.cz/~xpelanek/publications/nrhm-mastery.pdf
- **One number hides two things.** Pelanek (2018, AIED): commonly used criteria "combine two different
  aspects ... the degree of achieved knowledge and the uncertainty of the estimate". With graded knowledge,
  "BKT model ... nearly always declares mastery too early". His proposal: two thresholds, declare mastery
  when P(theta >= T_m) >= T_u. And: "Even using statistics like 'average performance' and 'number of
  attempts' may be in some cases sufficient." Our `proven >= T_m` with a one-sided bound at T_u is exactly
  this criterion. https://www.fi.muni.cz/~xpelanek/publications/mastery-modeling.pdf
- **BKT is not more accurate than counting.** Kelly, Wang, Thompson, Heffernan (2015, EDM): "While KT
  appears to provide a more stringent threshold for detecting mastery, N-CCR is more accurate."
- **Wheel-spinning.** Beck and Gong (2013, AIED, LNCS 7926:431-440) defined it as 10 or more opportunities
  without mastery (three correct in a row) and found "approximately 38% of students did not master a given
  skill after 10 practice opportunities" (as quoted in Kai et al. 2018, JEDM, opened; original behind a
  paywall). With a stricter definition Kai et al. find 9.1% of student-problem-set pairs.
- **Over-practice.** Cen, Koedinger, Junker (2007, AIED): the optimised group learned as much in less time
  (search only; the often-quoted 12% saving was not confirmed).
- **Higher is not free.** Zhang et al. (2025, EDM short paper, opened): "while the widely adopted threshold
  of 0.95 remains relevant, higher thresholds, such as 0.98, yield additional benefits" for the next lesson.
  Matayoshi et al. (2025, JEDM 17(1):308-336, randomised experiment in ALEKS, abstract opened): students
  under the higher threshold "are less likely to forget the learned knowledge, over time this difference
  decreases".

Design consequences:

1. Use Pelanek's two-threshold rule: level T_m = 0.70, certainty T_u = 0.80 (0.90 for goal-level claims).
2. Separate two decisions with different error costs: a fast **advance** rule (tested estimate >= 0.70 with
   tested mass >= 3) for "stop practising this now", and the strict **MASTERED** rule for "never assign
   again" and for goal readiness.
3. Add an explicit stop rule for struggling: `repeated_miss` (failures on at least 2 different days within
   60 days, tested estimate under 0.5) sends the student back to prerequisites or to a different resource
   instead of more of the same.

---

## 5. Response time, attempts, hints, gaming

- **Rapid guessing.** Response-time effort (Wise and Kong 2005, Applied Measurement in Education
  18(2):163-183) is the proportion of effortful responses. The normative threshold NT10 is "10% of the
  average time spent on an item by all students", with a maximum of 10 seconds; RTE below 0.90 is treated as
  meaningful disengagement (Svetina Valdivia et al. 2023, Frontiers in Education 8:1127644, opened). The
  effort-moderated model (Wise and DeMars 2006, J. Educational Measurement 43(1):19-38) treats rapid guesses
  as carrying no information about ability (search only). **Rule adopted:** an item answered faster than
  min(10 s, 10% of its authored expected time) adds nothing in either direction and is counted in an
  engagement metric. We have no population timing data, so `expected_rt` is authored per item.
- **Gaming the system.** Baker, Corbett, Koedinger, Wagner (2004, CHI, pp. 383-390, opened): gaming is
  "systematically misusing the software's feedback or help instead of actively thinking about the material";
  24% of students gamed at least once; the 8 high-gaming students scored 44% on the post-test against 78%
  for students who never gamed. **Rule adopted:** hints and repeated attempts reduce credit; a revealed
  solution scores 0.
- **Partial credit.** Ostrow, Donnelly, Adjei, Heffernan (2015, Learning at Scale, pp. 11-20, opened) bin
  each problem into 1.0 / 0.8 / 0.7 / 0.3 / 0 from attempts and hints; "an efficiently tabled model
  considering partial credit and problem difficulty performs about as well as KT" (RMSE 0.4241 vs 0.4240).
  For multiple choice "the algorithm reverts to binary correctness because ... guessing can be far more
  prevalent": anything but a correct first attempt scores 0. **Rule adopted:** the same bins.
- **Slow but correct.** Math Academy: "if a student submits a correct answer but takes an excessively long
  time relative to the expected time ... the weight of that evidence is diminished". **Rule adopted:** in
  untimed mode, a correct answer slower than 3x the expected time counts half. In timed mode the limit
  already does the job.
- **Time on modules** belongs to the pace model (planner track), not to mastery.

---

## 6. Prerequisite-aware propagation

- Knowledge space theory (ALEKS) infers a whole knowledge state from 20-30 answers because answers on one
  topic constrain others (official article opened; Cosyn et al. 2021 not opened).
- Math Academy's diagnostic: "Each correct answer provides positive evidence that the student knows the
  topic, its prerequisites, and other related topics - while each incorrect answer provides negative
  evidence that the student does not know the topic, its 'postrequisites', or other related topics."
  Borderline placements are "conditionally completed" and the system starts "falling backwards" if the
  student struggles. Their spaced repetition lets repetitions on advanced topics "trickle down" to
  encompassed topics at a discount (FIRe). Opened.
- Kaser, Klingler, Schwing, Gross (2014, ITS; journal version IEEE TLT 2017): dynamic Bayesian networks with
  prerequisite edges beat BKT on five datasets; "even simple skill hierarchies lead to significant
  improvements in prediction accuracy of up to 10% over BKT". Opened (2014 paper). Pelanek (2018) notes such
  networks are "difficult to apply in a practical implementation".

**Rule adopted (asymmetric, one hop, discounted):** for an edge pre -> post, tested success on post adds
0.5 x that success mass to pre; tested failure on pre adds 0.5 x that failure mass to post. The result is
stored in its own tier `inferred`, capped at 2.0, feeds the estimate only, and can never prove anything.
The other two directions (success on a prerequisite, failure on an advanced topic) say little and are not
propagated. Gating ("do not start B until A is at least proficient") is a planner rule, not a mastery rule.

---

## 7. Forgetting

- Custers (2010), Advances in Health Sciences Education 15(1):109-128 (abstract opened): "approximately
  two-third to three-fourth of knowledge will be retained after one year", falling "to slightly below fifty
  percent in the next year".
- Arthur, Bennett, Stanush, McNelly (1998), Human Performance 11(1):57-101 (opened): 189 data points from 53
  articles; skill loss from d = -0.01 immediately to d = -1.4 after more than 365 days of non-use;
  "Physical, natural, and speed-based tasks were less susceptible to skill loss than cognitive, artificial,
  and accuracy-based tasks"; "The single most important determinant of both skill and knowledge retention
  appears to be the amount or degree of overlearning".
- HLR and FSRS model flashcard memory with half-lives of days; their fitted parameters do not transfer to
  course-level skills. We borrow only the shape p = 2^(-dt/h).

**Rule adopted:** every ledger row loses half its weight every h days (items 120, self-claims 180, grades,
projects and interviews 365). As evidence ages the estimate drifts back toward the neutral prior and the
band widens. The honest reading is "we no longer know", not "you forgot". With the defaults, a typical
mastered profile keeps 76% of its estimate after one year and 53% after two (simulation D), which matches
Custers. MASTERED lapses to STALE after roughly 2.5 to 12 months depending on how much evidence there was
(simulation I), in line with Arthur's overlearning result. A STALE skill gets a 3-item refresher check,
not a re-teach.

---

## 8. Open learner model: how to show it

- Bull and Kay (2016), IJAIED 26:293-331 (opened). Purposes of opening the model: "Improving the accuracy of
  the model; Supporting metacognitive processes of planning, monitoring and reflection; Facilitating
  collaboration or competition; Facilitating navigation; Respecting the learner's right to access and
  control their personal data, and their trust in the learner model; Using the learner model as an
  assessment of the learner." Persuadable models: learners "are required to demonstrate their new level of
  knowledge by, for example, answering a small number of questions ... the system has control in this case;
  it will not update the model unless it is successfully 'persuaded'".
- Long and Aleven (2017), UMUAI 27:55-88 (abstract opened): two classroom experiments, 302 students; an OLM
  with self-assessment improved learning outcomes in the first; in the second it helped when combined with
  shared control over problem selection.
- Al-Shanfari et al. (2020), above: show the student's own confidence next to the system's view.
- Gervet et al. (2020) warn that badly calibrated models are a problem for "adaptive policies and open
  learner models", so calibration belongs in the benchmark.

UI rules that follow:

1. One row per skill: a bar for `estimate`, a whisker for the 80% band, a tick for `proven`, a status chip,
   "last tested N days ago", and for MASTERED skills "proof valid until <date>".
2. Words first, numbers second, rounded to 0.05. Untested nodes say "Not tested yet", never a number.
3. An alignment strip: You said / Grades say / Tests say. A gap of 0.25 or more opens the mismatch talk.
4. "Why?" opens the ledger rows behind the number with their current weights.
5. "I know this" never edits the model. It starts a 3-5 item check (persuadable, not editable). Plan
   preferences are editable; mastery is not. Admins add or void evidence; they do not type mastery values.

---

## 9. The recommended model in full

### 9.1 Ledger row

    id, student_id, ts (day number), source, node (topic or skill id), score 0..1,
    difficulty easy|medium|hard, n_options (0 = open response), attempts, hints, bottom_out,
    rt, expected_rt (seconds), timed, coverage 0..1, void, ref (item id / course code / rubric id)

Rows are never deleted or edited in place; a correction voids the old row and appends a new one.

### 9.2 Per-row equations (row e, evaluated on day t)

    score s_e:
      MCQ item            1 if correct on the first attempt with no hint, else 0
      open-response item  score x credit, credit = 1.0 (1 attempt, no hint) | 0.8 (2 attempts, no hint)
                          | 0.7 (<= 3 attempts and <= 1 hint) | 0.3 (<= 4 attempts) | 0 otherwise;
                          0 if the solution was revealed
      grade / rubric / self-rating   table lookup or fraction of rubric points

    effort gate   g_e = 0 if rt < min(10 s, 0.10 x expected_rt), else 1        (items only)
    difficulty    delta = -1 (easy), 0 (medium), +1 (hard) logits
                  w_pos = exp(+delta/2) x (1 - 1/k for a k-option MCQ) x (0.5 if untimed, correct, rt > 3 x expected)
                  w_neg = exp(-delta/2)
    age           age_e = 2^(-(t - ts_e) / h_source)
    studied since learn_e = 0.5^min(2, number of module_completion rows on the node after ts_e)   (tested rows only)
    base          = w_source x coverage_e x age_e x learn_e x g_e
    success mass  a_e = base x w_pos x s_e
    failure mass  b_e = base x w_neg x (1 - s_e)

Why exp(+-delta/2): under the Rasch model the odds of success on an item of difficulty delta are
odds(m) x e^(-delta), where m is the success probability on a medium item. With w_pos / w_neg = e^delta the
long-run ratio of success mass to failure mass equals odds(m) for any mix of difficulties, so alpha/(alpha+beta)
converges to m. Derivation is ours; simulation A confirms it to within 0.01.

### 9.3 Aggregation

    per (node, source):  A = sum a_e, B = sum b_e; if A + B > cap_source, scale both by cap/(A + B)
    per (node, tier):    S_tier, F_tier         tiers: claimed, completed, assessed (+ inferred)
    skill pooling:       skill sums = rows on the skill itself + each topic's sums scaled by min(1, 4.0 / topic mass)
    prerequisites:       for edge pre -> post:  inferred S_pre  += 0.5 x S_post(assessed)
                                                 inferred F_post += 0.5 x F_pre(assessed);  cap 2.0 per node
    belief posterior:    alpha = a0 + sum of S over all tiers,  beta = b0 + sum of F     (a0, b0) = (0.6, 1.4)
    tested posterior:    alpha_T = a0 + S_assessed,  beta_T = b0 + F_assessed
    topic belief prior:  (2 mu, 2 (1 - mu)),  mu = belief mean of the parent skill without this topic

### 9.4 Readout per node

    estimate        = alpha / (alpha + beta)
    low, high       = Wilson bounds of the belief posterior at z = 1.2816        (80% band)
    confidence      = n / (n + 2),  n = evidence mass without the prior          (1 - subjective-logic uncertainty)
    tested_estimate = alpha_T / (alpha_T + beta_T);   tested_mass = S_assessed + F_assessed
    proven          = Wilson lower bound of the tested posterior at z = 0.8416   (one-sided 80%)
    proven_strict   = same at z = 1.2816                                         (one-sided 90%)

    Wilson lower bound, n = alpha + beta, p = alpha / n:
      (p + z^2/(2n) - z sqrt(p(1-p)/n + z^2/(4n^2))) / (1 + z^2/n)

    demonstrated = tested_mass >= 3 and proven >= 0.70 (and coverage >= 0.5 for a skill)
    advance_ok   = tested_mass >= 3 and tested_estimate >= 0.70
    flags        = claim_vs_tested, grade_vs_tested (gap >= 0.25), repeated_miss, narrow_coverage
    goal readiness = sum_k v_k min(1, proven_strict_k / target_k) / sum_k v_k, plus the list of gating skills

The Wilson bound is a closed-form, slightly conservative stand-in for the exact Beta quantile (for
Beta(7.6, 1.4) the exact 20th percentile is 0.756, Wilson gives 0.718). Swapping in the exact quantile is a
12-line change and saves about one item.

### 9.5 Status and what the planner does with it

| Status | Condition | Action |
|---|---|---|
| UNKNOWN / INFERRED | no direct evidence | 2-3 diagnostic items if the goal needs the node |
| CLAIMED | self-rating only | diagnose first, starting at the claimed level |
| COMPLETED_UNVERIFIED | grade, tested mass < 1 | 3-5 item verification check, no content |
| STRUGGLING | tested estimate < 0.40 | remediate the weakest prerequisite; if `repeated_miss`, change resource and cut load |
| DEVELOPING | 0.40 to 0.70 | resources plus practice at matched difficulty |
| PROFICIENT_UNCONFIRMED | tested estimate >= 0.70, not proven | advance; schedule a mastery check with hard or timed items |
| MASTERED | demonstrated | never assign content; re-verify before expiry only if goal-critical |
| STALE | would be demonstrated without decay | 3-item refresher; pass restores MASTERED quickly |

### 9.6 Default parameters

| Parameter | Default | Basis |
|---|---|---|
| Prior (a0, b0) | (0.6, 1.4): mean 0.30, strength 2 | Subjective-logic W = 2; pessimistic mean so that nothing is assumed known |
| self_declared | w 0.5, cap 0.5, half-life 180 d, tier claimed | r = .29 (Zell and Krizan) through 3.4 |
| course_grade | w 2.0 x coverage, cap 4.0, half-life 365 d, tier completed | r about .5 (Brookhart et al.) through 3.4 |
| quiz_item | w 1.0, half-life 120 d | Unit of evidence |
| timed_item | w 1.25, half-life 120 d | Judgement: timing removes look-up |
| coding_item | w 1.5, half-life 120 d | Judgement: hidden tests make guessing negligible |
| project_rubric, mock_interview | w 3.0, cap 6.0, half-life 365 d | Judgement; see 3.4 |
| module_completion | w 0; halves older tested rows on the node, at most twice | Completion is exposure, not proof |
| Difficulty | easy -1, medium 0, hard +1 logit | Convention; keep quizzes balanced (simulation M/N) |
| MCQ discount | (1 - 1/k) on a correct answer | Guessing; bias quantified in simulation C |
| Rapid guess | rt < min(10 s, 10% of expected) -> ignored | NT10 |
| Slow correct | rt > 3x expected, untimed -> success x 0.5 | Math Academy practice |
| Half-lives | 120 / 180 / 365 d | Calibrated to Custers (simulation D) |
| T_m, T_u | 0.70; 0.80 advisory, 0.90 goal-level | Pelanek two-threshold rule; error rates in simulation B |
| N_min tested mass | 3.0 | No claim from fewer than three item-equivalents |
| Coverage | >= 0.5 of a skill's topics tested | Breadth |
| TOPIC_CAP | 4.0 | One topic cannot stand in for a skill |
| Prerequisite factor, cap | 0.5, 2.0, one hop | Weak, bounded inference |
| Grade map (10-point) | 10: .95, 9: .85, 8: .75, 7: .65, 6: .55, 5: .45, 4: .35, F: .10 | Linear, to be reviewed against the institute's grading |
| Self-level map | none .10, beginner .30, intermediate .50, advanced .70, expert .85 | Judgement |

All of this lives in one seed JSON file so that judges can see it and the admin page can show it.

### 9.7 Worked example (output of `sim.py`, section F, skill "dsa")

| Day and event | estimate [80% band] | confidence | tested mass | proven | status | flags |
|---|---|---|---|---|---|---|
| 0: says "advanced" | 0.38 [0.12, 0.74] | 0.20 | 0 | - | CLAIMED | |
| 0: enters grade 7/10 | 0.50 [0.24, 0.76] | 0.56 | 0 | - | COMPLETED_UNVERIFIED | |
| 1: diagnostic, 2 of 5 MCQ | 0.42 [0.24, 0.62] | 0.78 | 4.5 | 0.19 | STRUGGLING | claim_vs_tested, grade_vs_tested |
| 45: weak mid-sem quiz, 2 of 6 medium | 0.38 [0.24, 0.55] | 0.85 | 9.5 | 0.22 | STRUGGLING | + repeated_miss |
| 45: strong mid-sem quiz, 5 of 6 hard | 0.69 [0.54, 0.81] | 0.88 | 12.3 | 0.59 | DEVELOPING | none |
| 90: strong path + 3 of 3 hard timed coding | 0.79 [0.66, 0.88] | 0.90 | 16.9 | 0.72 | MASTERED | |
| 120: + project rubric 0.8 | 0.78 [0.65, 0.88] | 0.91 | 17.2 | 0.71 | MASTERED | |
| 485: one year later, nothing new | 0.63 [0.38, 0.83] | 0.67 | 3.2 | 0.45 | STALE | |
| 45 (alternative): 6 of 6 MCQ, each in 2 s | 0.42 [0.23, 0.64] | 0.74 | 3.5 | 0.18 | STRUGGLING | unchanged: all six ignored |

The weak and strong mid-semester rows are the "same persona, different quiz" demonstration the judges ask
for: estimate 0.38 against 0.69, STRUGGLING with three flags against DEVELOPING with none.

### 9.8 What the simulations show (all seeded; two runs give identical output hashes)

**A. Difficulty weighting is consistent.** 20,000 items per cell, estimate against true level:

| true | easy only | medium only | hard only | mixed |
|---|---|---|---|---|
| 0.30 | 0.304 | 0.301 | 0.294 | 0.299 |
| 0.50 | 0.499 | 0.499 | 0.503 | 0.501 |
| 0.70 | 0.696 | 0.700 | 0.701 | 0.699 |
| 0.90 | 0.900 | 0.900 | 0.900 | 0.899 |

**B. Decisions within 30 items, stationary learners, 2,000 per row, alternating medium and hard items.**
Share of learners for whom the rule fired, and the median item at which it fired. BKT uses generic
parameters (p0 .3, learn .1, guess .2, slip .1), which is what a team without logs would have to use.

| true level | advance rule | MASTERED (80%) | MASTERED (90%) | BKT >= .95 | 3 in a row | 5 in a row |
|---|---|---|---|---|---|---|
| 0.40 | 0.05 | 0.00 | 0.00 | 0.41 | 0.39 | 0.03 |
| 0.50 | 0.15 | 0.01 | 0.00 | 0.68 | 0.65 | 0.11 |
| 0.60 | 0.36 | 0.06 | 0.01 | 0.89 | 0.87 | 0.30 |
| 0.70 | 0.69 (item 5) | 0.26 | 0.11 | 0.98 | 0.98 | 0.59 |
| 0.80 | 0.95 (item 5) | 0.72 (item 14) | 0.49 | 1.00 | 1.00 | 0.88 |
| 0.90 | 1.00 (item 3) | 0.99 (item 8) | 0.96 (item 13) | 1.00 (item 3) | 1.00 (item 3) | 0.99 |
| 0.95 | 1.00 (item 3) | 1.00 (item 6) | 1.00 (item 10) | 1.00 | 1.00 | 1.00 |

A learner who succeeds 60% of the time is declared a master by BKT-0.95 or three-in-a-row in almost nine
cases out of ten; by our MASTERED rule in 6%. The price is that a true 0.8 learner needs about 14 items
(fewer with hard timed or coding items). The advance rule is as fast as three-in-a-row for strong learners
and fires less than half as often for 0.6 learners.

**B2. A pure guesser on 4-option MCQs** is declared a master within 30 items by BKT-0.95 in 31% of runs, by
three-in-a-row in 29%, by our rule in 0%.

**C. MCQ discount bias** (estimate after 20,000 4-option items): true 0.00 -> 0.20, 0.20 -> 0.33, 0.50 ->
0.55, 0.70 -> 0.73, 0.80 -> 0.82, 0.90 -> 0.90. Inflated at the bottom, negligible near the threshold.

**D. Decay**, profile = grade 9 + 4 of 5 medium quiz + 5 of 5 hard timed, then silence (item half-life 120 d):

| days | 0 | 90 | 180 | 365 | 730 | 1095 |
|---|---|---|---|---|---|---|
| estimate | 0.86 | 0.82 | 0.78 | 0.66 (76%) | 0.45 (53%) | 0.37 |
| proven | 0.78 | 0.71 | 0.61 | 0.40 | 0.16 | 0.12 |
| MASTERED | yes | yes | no | no | no | no |

With a 90-day item half-life the one- and two-year figures are 69% and 49%; with 180 days, 85% and 64%.

**H. Clean successes needed for MASTERED from nothing:** 3 hard coding items, 4 hard timed items, 4 hard
open-response items, 7 medium open-response items, 9 medium 4-option MCQs, 11 easy items. One miss adds 1
to 4 items (8 for easy items).

**I. How long the proof lasts with no new evidence:** 4 hard coding items 76 days; 6 items 146 days; 10
items 235 days; 20 items 355 days.

**J. Calibration of the next-item prediction** (5,000 learners, true level uniform on 0.15-0.95): Brier
0.238 after 3 items, 0.229 after 5, 0.212 after 10, 0.203 after 20 (constant-prediction baseline 0.248);
expected calibration error 0.098, 0.083, 0.040, 0.026.

**K. Diagnostic length.** Mean absolute error of the estimate: 0.27 with no items, 0.17 after 3, 0.14 after
5, 0.12 after 8, 0.10 after 12, 0.08 after 20. Mean width of the 80% band: 0.64, 0.46, 0.40, 0.34, 0.29,
0.23. Three to five items per goal-critical skill is the sweet spot for a first diagnostic.

**M/N. Wrong difficulty tags.** If "hard" items are really only 0.5 logit harder than medium, a hard-only
stream reads 0.79 for a true 0.70; if they are really 2 logits harder it reads 0.46. With a balanced
easy/medium/hard mix the errors cancel (0.71 and 0.66). Keep every quiz balanced and re-tag items whose
success rate disagrees with their tag once data exists.

**O. A learner who really improves** (0.35 for ten items, then 0.85). Tested estimate after each block of
five items: 0.32, 0.33, then 0.51, 0.60, 0.65, 0.69, 0.71, 0.73. With a `module_completion` row between
the failures and the retest: 0.57, 0.66, 0.71, 0.74, 0.76, 0.77. We also tried recency-weighting tested
evidence by position (factor 0.90 to 0.95 per unit of newer mass): it sped this up by only about 0.05 and
cut the share of true 0.9 learners who can prove mastery in 30 items from 99% to 62-93%, so it was dropped.

### 9.9 Unit tests the team should keep (all in `test_mastery.py`)

1. Same ledger in any order -> identical SHA-256 of the output.
2. One more success raises estimate and proven; one more failure lowers both.
3. Any number of claims and grades never produces tested mass, proven or MASTERED.
4. Repeating a self-rating twenty times equals stating it once (cap).
5. Rapid guesses change nothing.
6. A voided row equals a deleted row.
7. MASTERED becomes STALE with time; the estimate never falls below the prior mean.
8. Hard success > easy success; easy failure < hard failure.
9. Prerequisite inference goes only in the two allowed directions and never proves.
10. A skill cannot be MASTERED from one topic; three topics suffice.
11. Mismatch and repeated-miss flags fire on the right ledgers.
12. Module completion alone is UNKNOWN; it halves older test rows and does not make the estimate rosier.
13. Goal readiness is between 0 and 1 and lists the gating skill.

### 9.10 Known limitations

- Defaults are reasoned, not fitted. Ship the sensitivity table and say so.
- Rows are treated as independent. Items from one quiz and a grade from the same course overlap, so the
  band is somewhat too narrow. Caps (per source, per topic) limit the damage.
- The simulator is a Rasch learner, the same family the weights assume, so simulations A-K are favourable
  to us. Simulation M shows what happens when that assumption is wrong.
- An untested topic inherits its parent skill's estimate (0.77 in simulation G after strong work on one
  sibling). The UI must show "Not tested yet", and the planner must go by status, not by that number.
- MCQ-only evidence inflates weak students by up to 0.2. Mix in numeric and code items.
- Half-lives are calibrated on medical-education retention data. Coding fluency may fade faster.
- The grade map ignores relative grading and course difficulty.

---

## 10. How the rest of the system uses the model

- **Planner.** Reads `status`, `advance_ok`, `demonstrated`, `proven_strict`, flags. "Never assign mastered
  content" = skip nodes whose skill is MASTERED unless that topic has its own tested estimate under 0.5.
- **Time budgeting against a deadline.** The number of clean items still needed to reach a target is a
  deterministic function (table H). The planner can therefore say "DSA needs at least 4 more hard coding
  problems; at your pace that is two weeks; your placement test is in five" and stop re-planning for ever.
- **Re-verification.** The lapse date of each MASTERED skill is found by bisection on `now`. Goal-critical
  skills get a refresher check scheduled just before it.
- **Diagnostic.** Next node = highest (goal weight x (1 - confidence)). Difficulty = easy if estimate < 0.4,
  medium if < 0.7, hard otherwise. Stop a skill after 5 items or when the band is narrower than 0.35.
- **Goal change.** Mastery does not change; only the requirement vector does, so readiness is recomputed
  from the same ledger.
- **Interest versus evidence.** `claim_vs_tested` and `grade_vs_tested` are the triggers for the "reassess
  the goal" conversation.
- **Chat explanation.** The LLM receives the readout and the top ledger rows by current mass and only words
  them. It never produces a mastery number. Typical sentence: "Estimated 0.69 (likely between 0.54 and
  0.81), proven 0.59. What moved it: 5 of 6 hard items on 14 Oct. Your grade of 7 counts for little because
  nothing has tested it since."
- **Admin.** Edit or void a row, call `mastery()` again. A reset reloads the seed ledger.
- **LLM use in this track:** mapping free-text self-descriptions to KB skill ids and levels (validated
  against the KB, and worth only 0.5 anyway), and wording explanations. Nothing else.

---

## 11. Benchmark for this track with simulated personas

Simulator per persona: true level per skill; answers from c + (1-c) sigma(logit(m) - delta); study raises the
level; idle time lowers it toward a floor; self-rating = truth + bias + noise tuned to r about .3; grade =
truth at exam time + noise tuned to r about .5; behaviour flags for rapid guessing and hint abuse.

Archetypes (two or three seeds each across the two main cases gives 50-100 personas): steady strong;
steady weak; over-claimer; under-claimer; crammer (high grade, fast decay); backlog (F grade then recovery);
late improver; rapid guesser; hint abuser; narrow specialist (one topic only); near the minor cut-off; goal
switcher; returning after a gap year; high attendance but low quiz scores.

Metrics and pass marks to print in the report:

| Metric | Pass mark |
|---|---|
| Mean absolute error of estimate against truth after the diagnostic | <= 0.15 |
| Expected calibration error of next-item prediction after 10 items | <= 0.05 |
| False MASTERED rate for personas with true level <= 0.6 | <= 0.10 |
| Share of true >= 0.9 personas proven within 15 items | >= 0.90 |
| Rapid guesser ever MASTERED | 0 |
| Over-claimer flagged within one diagnostic | 100% |
| Output hash identical over 10 runs | 100% |
| Admin edit followed by recompute equals fresh replay | 100% |

---

## 12. Risks and open questions

1. Judges may ask "why not BKT?". Answer with Pelanek (2018), Kelly et al. (2015) and table B.
2. Item difficulty tags are authored, not calibrated. Mitigation: balanced quizzes and a re-tagging report.
3. Weights for project and interview evidence have no literature anchor.
4. The 10-second cap in NT10 comes from a 2023 paper citing later Wise papers; the Wise and Ma (2012)
   conference paper itself could not be opened (dead link).
5. Corbett and Anderson (1994) and Beck and Gong (2013) are behind paywalls; their numbers are taken from
   opened papers that quote them.
6. Whether a 120-day half-life suits coding skills is untested.
7. FSRS-7 status is unconfirmed on the official wiki.
8. Deterministic scoring of open-ended answers and project rubrics is another track's problem; this model
   only needs a score in [0, 1] that is itself reproducible.

---

## 13. Source list

Opened in full or in the relevant part:

- https://jedm.educationaldatamining.org/index.php/JEDM/article/view/451 and /download/451/123 (Gervet et al. 2020)
- https://www.fi.muni.cz/~xpelanek/publications/CAE-elo.pdf (Pelanek 2016)
- https://www.fi.muni.cz/~xpelanek/publications/nrhm-mastery.pdf (Pelanek and Rihak 2018)
- https://www.fi.muni.cz/~xpelanek/publications/mastery-modeling.pdf (Pelanek 2018)
- https://arxiv.org/abs/1604.02336 (Wilson et al. 2016); https://arxiv.org/abs/1604.02416 (Khajah et al. 2016)
- https://arxiv.org/abs/1905.06873 (DAS3H); arXiv 1506.05908, 1907.06837, 2007.12324, 1811.03388, 2206.11460, 2109.01753, 2505.21517, 2610.11135 (abstracts)
- https://files.eric.ed.gov/fulltext/ED506305.pdf (PFA)
- https://aclanthology.org/P16-1174.pdf (HLR)
- https://github.com/open-spaced-repetition/awesome-fsrs/wiki/The-Algorithm (FSRS)
- https://spectrum.ieee.org/duolingo (Birdbrain)
- https://www.psychologicalscience.org/journals/perspectives/1745691613518075/ (Zell and Krizan 2014)
- https://www.gwern.net/doc/psychology/cognitive-bias/illusion-of-depth/2010-sitzmann.pdf (Sitzmann et al. 2010)
- https://core.ac.uk/download/161455811.pdf (Brookhart et al. 2016)
- https://discovery.ucl.ac.uk/id/eprint/10183671/1/richardson%20psych%20bull.pdf (Richardson et al. 2012)
- https://dro.deakin.edu.au/articles/journal_contribution/Student_self-assessment_in_higher_education_a_meta-analysis/20911273 (Falchikov and Boud 1989, abstract)
- https://experts.umn.edu/en/publications/the-validity-of-self-reported-grade-point-averages-class-ranks-an/ (Kuncel et al. 2005, abstract)
- https://www.gwern.net/doc/statistics/meta-analysis/2021-sackett.pdf (Sackett et al. 2022, partial)
- https://www.gwern.net/doc/psychology/spaced-repetition/1998-arthur.pdf (Arthur et al. 1998)
- Europe PMC record for PMID 18274876 (Custers 2010, abstract); https://link.springer.com/article/10.1007/s10459-008-9101-y
- https://hci.rwth-aachen.de/materials/conferences/CHI2004/1p383.pdf (Baker et al. 2004)
- https://d-miller.github.io/DRK12/topic1/1320.pdf (Ostrow et al. 2015)
- https://www.frontiersin.org/articles/10.3389/feduc.2023.1127644/full (Svetina Valdivia et al. 2023)
- https://jedm.educationaldatamining.org/index.php/JEDM/article/download/210/88 (Kai et al. 2018)
- https://www.educationaldatamining.org/EDM2015/proceedings/poster630-631.pdf (Kelly et al. 2015)
- https://learninganalytics.upenn.edu/ryanbaker/edm25_short_bkt%20threshold_CR_final.pdf (Zhang et al. 2025)
- https://jedm.educationaldatamining.org/index.php/JEDM/article/view/900 (Matayoshi et al. 2025, abstract)
- https://www.cs.toronto.edu/~aschwing/KaeserEtAl_ITS2014.pdf (Kaser et al. 2014)
- https://link.springer.com/content/pdf/10.1007/s40593-015-0090-8.pdf (Bull and Kay 2016)
- https://link.springer.com/article/10.1007/s11257-016-9186-6 (Long and Aleven 2017, abstract)
- https://research.birmingham.ac.uk/files/95602732/Al_Shanfari_et_al_2020_Visualising_alignment_to_support_students_User_Modeling_and_User_Adapted_Interaction.pdf
- https://projecteuclid.org/journals/statistical-science/volume-15/issue-1/Power-prior-distributions-for-regression-models/10.1214/ss/1009212673.pdf (Ibrahim and Chen 2000)
- https://mn.uio.no/ifi/english/people/aca/josang/publications/jos2009-fusion.pdf (Josang 2009)
- https://cresst.org/publication/a-brief-introduction-to-evidence-centered-design/ (Mislevy et al., abstract)
- https://support.khanacademy.org/hc/en-us/articles/5548760867853 (Khan Academy mastery levels)
- https://www.mheducation.com/prek-12/support/knowledge/what-is-a-knowledge-check.html (ALEKS)
- https://mathacademy.com/how-our-ai-works (Math Academy)
- Licences: https://raw.githubusercontent.com/CAHLR/pyBKT/master/LICENSE (MIT),
  https://raw.githubusercontent.com/open-spaced-repetition/py-fsrs/main/LICENSE (MIT),
  https://raw.githubusercontent.com/pykt-team/pykt-toolkit/main/LICENSE (MIT),
  https://github.com/duolingo/halflife-regression (README: "Copyright (c) 2016 Duolingo, Inc. MIT License."),
  https://github.com/theophilee/learner-performance-prediction (no licence file)

Search-result summaries only (re-check before quoting): Mabe and West (1982); Roth et al. (1996); Yudelson,
Koedinger, Gordon (2013); Galyardt and Goldin (2015); Cen, Koedinger, Junker (2007); Wise and DeMars (2006);
Ye, Su, Cao (2022); Hooshyar et al. (2020); Mabbott and Bull (2006).

Could not be opened: Corbett and Anderson (1994) full text; Beck and Gong (2013) full text; Wise and Ma
(2012) (404); Khan Academy article through one fetch tool (403, succeeded through another).

---

## Appendix A. Reference implementation (`code/mastery.py`, 266 lines, stdlib only)

```python
"""Evidence-ledger mastery model (reference implementation, stdlib only, no randomness, no LLM).

mastery(ledger, now, prereqs, topic_parent) is a PURE FUNCTION of its arguments. There is no
stored mastery state: after any admin edit, call it again and you get exactly what a full replay gives.

Two posteriors per node:
  belief = Beta built from ALL evidence tiers (claimed, completed, inferred, assessed) -> "estimate"
  tested = Beta built from ASSESSED evidence only                                      -> "proven"
"completed" (a grade exists) can raise the estimate but can never raise "proven".
"""
from dataclasses import dataclass
from math import exp, sqrt

# ------------------------------------------------------------------ configuration (seed as JSON)
PRIOR_A, PRIOR_B = 0.6, 1.4           # prior mean 0.30, prior strength W = 2 pseudo-observations
W = PRIOR_A + PRIOR_B
Z_BAND, Z_STRICT = 0.8416, 1.2816     # one-sided 80% (advisory) and 90% (goal-level claims)
T_MASTERY = 0.70                      # required level T_m on the 0..1 scale
N_MIN_TESTED = 3.0                    # minimum decayed tested mass before any claim
COVERAGE_MIN = 0.5                    # a skill needs tested evidence on at least half of its topics
TOPIC_CAP = 4.0                       # max mass one topic may contribute to its parent skill
KAPPA = 2.0                           # strength of the parent-skill prior on a topic
GAMMA, INFER_CAP = 0.5, 2.0           # one-hop prerequisite propagation factor and cap
RAPID_FRAC, RAPID_MAX_S = 0.10, 10.0  # rapid guess: faster than min(10 s, 10% of expected time)
SLOW_FACTOR, SLOW_MULT = 3.0, 0.5     # untimed, correct, slower than 3x expected: success counts half
MISMATCH_GAP = 0.25                   # claim/grade minus tested estimate that must be surfaced
MISS_WINDOW_DAYS, MISS_DAYS = 60, 2   # "repeatedly missed": failures on >= 2 distinct days in 60 days
LEARN_DISCOUNT, LEARN_MAX_EVENTS = 0.5, 2  # tested evidence older than a learning event on the node

# w = weight in "medium quiz item" units; hl = half-life (days); cap = max mass per node per source
SOURCES = {
    "self_declared":  dict(w=0.5,  hl=180, tier="claimed",   cap=0.5),
    "course_grade":   dict(w=2.0,  hl=365, tier="completed", cap=4.0),
    "quiz_item":      dict(w=1.0,  hl=120, tier="assessed",  cap=None),
    "timed_item":     dict(w=1.25, hl=120, tier="assessed",  cap=None),
    "coding_item":    dict(w=1.5,  hl=120, tier="assessed",  cap=None),
    "project_rubric": dict(w=3.0,  hl=365, tier="assessed",  cap=6.0),
    "mock_interview": dict(w=3.0,  hl=365, tier="assessed",  cap=6.0),
    "module_completion": dict(w=0.0, hl=365, tier="exposure", cap=None),   # never evidence of mastery
}
ITEM_SOURCES = ("quiz_item", "timed_item", "coding_item")
DIFFICULTY = {"easy": -1.0, "medium": 0.0, "hard": 1.0}           # logits relative to a medium item
SELF_LEVEL = {"none": 0.10, "beginner": 0.30, "intermediate": 0.50, "advanced": 0.70, "expert": 0.85}
GRADE_10 = {10: 0.95, 9: 0.85, 8: 0.75, 7: 0.65, 6: 0.55, 5: 0.45, 4: 0.35, 0: 0.10}
TIERS = ("claimed", "completed", "inferred", "assessed")


@dataclass(frozen=True)
class Evidence:
    id: str
    ts: float                       # day number (inject the clock; never read wall time in here)
    source: str                     # key of SOURCES
    node: str                       # topic id or skill id
    score: float = 1.0              # 0..1 (items: 1 = finally correct; grades/rubrics: mapped fraction)
    difficulty: str = "medium"
    n_options: int = 0              # > 0 for MCQ, 0 for numeric / short answer / code
    attempts: int = 1
    hints: int = 0
    bottom_out: bool = False        # the solution was revealed
    rt: float = -1.0                # response time in seconds, -1 = unknown
    expected_rt: float = -1.0       # authored expected time in seconds
    timed: bool = False
    coverage: float = 1.0           # share of the node this evidence covers (course -> skill map)
    void: bool = False              # admins void events; nothing is ever deleted


# ------------------------------------------------------------------ per-event scoring
def item_score(e):
    """Deterministic partial credit. MCQ: first attempt only. Open response: ASSISTments-style bins."""
    if e.score <= 0 or e.bottom_out:
        return 0.0
    if e.n_options > 0:
        return 1.0 if (e.attempts == 1 and e.hints == 0) else 0.0
    if e.attempts == 1 and e.hints == 0:
        return e.score
    if e.attempts == 2 and e.hints == 0:
        return 0.8 * e.score
    if e.attempts <= 3 and e.hints <= 1:
        return 0.7 * e.score
    if e.attempts <= 4:
        return 0.3 * e.score
    return 0.0


def is_rapid_guess(e):
    return e.rt >= 0 and e.expected_rt > 0 and e.rt < min(RAPID_MAX_S, RAPID_FRAC * e.expected_rt)


def contribution(e, now, decay=True):
    """(success_mass, failure_mass) that event e adds to its node when evaluated at day `now`."""
    src = SOURCES[e.source]
    if e.void or e.ts > now:
        return 0.0, 0.0
    is_item = e.source in ITEM_SOURCES
    if is_item and is_rapid_guess(e):
        return 0.0, 0.0                                    # non-effortful response: no information
    s = item_score(e) if is_item else min(1.0, max(0.0, e.score))
    delta = DIFFICULTY[e.difficulty] if is_item else 0.0
    w_pos, w_neg = exp(delta / 2.0), exp(-delta / 2.0)     # Rasch-consistent: w_pos / w_neg = e^delta
    if is_item and e.n_options > 1:
        w_pos *= 1.0 - 1.0 / e.n_options                   # a correct MCQ answer may be a lucky guess
    if is_item and not e.timed and s > 0 and 0 < e.expected_rt * SLOW_FACTOR < e.rt:
        w_pos *= SLOW_MULT                                 # correct, but far slower than expected
    age = 0.5 ** ((now - e.ts) / src["hl"]) if decay else 1.0
    base = src["w"] * e.coverage * age
    return base * w_pos * s, base * w_neg * (1.0 - s)


# ------------------------------------------------------------------ aggregation
def _add(d, key, a, b):
    acc = d.setdefault(key, [0.0, 0.0])
    acc[0] += a
    acc[1] += b


def node_masses(ledger, now, decay=True):
    """{node: {tier: [S, F]}} from events attached directly to each node, per-source caps applied.
    Tested evidence recorded BEFORE a later learning event on the same node counts half per event
    (max two): studying makes old test results stale without proving anything by itself."""
    events = sorted(ledger, key=lambda x: (x.ts, x.id))            # fixed order => bit-identical sums
    learned = {}
    for e in events:
        if e.source == "module_completion" and not e.void and e.ts <= now:
            learned.setdefault(e.node, []).append(e.ts)
    per_src = {}
    for e in events:
        a, b = contribution(e, now, decay)
        if SOURCES[e.source]["tier"] == "assessed":
            later = sum(1 for t in learned.get(e.node, ()) if t > e.ts)
            k = LEARN_DISCOUNT ** min(later, LEARN_MAX_EVENTS)
            a, b = a * k, b * k
        _add(per_src, (e.node, e.source), a, b)
    out = {}
    for (node, source), (a, b) in sorted(per_src.items()):
        cap = SOURCES[source]["cap"]
        if cap is not None and a + b > cap:
            a, b = a * cap / (a + b), b * cap / (a + b)
        if a + b > 0:
            _add(out.setdefault(node, {}), SOURCES[source]["tier"], a, b)
    return out


def pool(masses, topic_parent):
    """Skill masses = evidence directly on the skill + each topic's evidence capped at TOPIC_CAP."""
    skills, share = {}, {}
    for node, tiers in sorted(masses.items()):
        skill = topic_parent.get(node, node)
        total = sum(a + b for a, b in tiers.values())
        f = TOPIC_CAP / total if (node in topic_parent and total > TOPIC_CAP) else 1.0
        share[node] = {t: [a * f, b * f] for t, (a, b) in tiers.items()}
        for t, (a, b) in share[node].items():
            _add(skills.setdefault(skill, {}), t, a, b)
    for skill in sorted(set(topic_parent.values())):
        skills.setdefault(skill, {})
    return skills, share


def propagate(nodes, prereqs):
    """One hop over (pre, post) edges, from ASSESSED mass only, result stored in tier 'inferred'.
    Success on post is weak evidence for pre; failure on pre is weak evidence against post."""
    add = {}
    for pre, post in sorted(prereqs):
        s_post = nodes.get(post, {}).get("assessed", [0.0, 0.0])[0]
        f_pre = nodes.get(pre, {}).get("assessed", [0.0, 0.0])[1]
        _add(add, pre, GAMMA * s_post, 0.0)
        _add(add, post, 0.0, GAMMA * f_pre)
    for node, (a, b) in sorted(add.items()):
        if a + b > INFER_CAP:
            a, b = a * INFER_CAP / (a + b), b * INFER_CAP / (a + b)
        if a + b > 0:
            nodes.setdefault(node, {})["inferred"] = [a, b]


def lower_bound(alpha, beta, z):
    """Wilson lower bound with fractional counts; P(level >= bound) is roughly Phi(z)."""
    n = alpha + beta
    p = alpha / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half)


def _sum(tiers, names=TIERS):
    return (sum(tiers.get(t, [0.0, 0.0])[0] for t in names), sum(tiers.get(t, [0.0, 0.0])[1] for t in names))


def readout(tiers, prior=(PRIOR_A, PRIOR_B)):
    """Turn one node's tier masses into the numbers the planner, the chat and the UI use."""
    (s_all, f_all), (s_t, f_t) = _sum(tiers), _sum(tiers, ("assessed",))
    a, b = prior[0] + s_all, prior[1] + f_all                      # belief posterior
    at, bt = PRIOR_A + s_t, PRIOR_B + f_t                          # tested-only posterior
    r = dict(estimate=a / (a + b), low=lower_bound(a, b, Z_STRICT), high=1.0 - lower_bound(b, a, Z_STRICT),  # 80% band
             confidence=(s_all + f_all) / (s_all + f_all + W),     # = 1 - subjective-logic uncertainty
             tested_estimate=at / (at + bt), tested_mass=s_t + f_t,
             proven=lower_bound(at, bt, Z_BAND), proven_strict=lower_bound(at, bt, Z_STRICT), flags=[])
    r["demonstrated"] = r["tested_mass"] >= N_MIN_TESTED and r["proven"] >= T_MASTERY
    r["advance_ok"] = r["tested_mass"] >= N_MIN_TESTED and r["tested_estimate"] >= T_MASTERY
    claimed, completed = _sum(tiers, ("claimed",)), _sum(tiers, ("completed",))
    for name, (s, f) in (("claim_vs_tested", claimed), ("grade_vs_tested", completed)):
        if s + f > 0 and r["tested_mass"] >= N_MIN_TESTED and s / (s + f) - r["tested_estimate"] >= MISMATCH_GAP:
            r["flags"].append(name)
    te = r["tested_estimate"]
    if r["demonstrated"]:
        r["status"] = "MASTERED"
    elif r["tested_mass"] >= 1.0:
        r["status"] = "PROFICIENT_UNCONFIRMED" if te >= T_MASTERY else "DEVELOPING" if te >= 0.40 else "STRUGGLING"
    elif sum(completed) > 0:
        r["status"] = "COMPLETED_UNVERIFIED"
    elif sum(claimed) > 0:
        r["status"] = "CLAIMED"
    else:
        r["status"] = "INFERRED" if sum(_sum(tiers, ("inferred",))) > 0 else "UNKNOWN"
    return r


def _compute(ledger, now, prereqs, topic_parent, decay):
    masses = node_masses(ledger, now, decay)
    skills, share = pool(masses, topic_parent)
    nodes = {t: dict(masses.get(t, {})) for t in topic_parent}
    nodes.update(skills)
    propagate(nodes, prereqs)
    out = {}
    for skill in sorted(skills):
        r = out[skill] = readout(nodes[skill])
        topics = sorted(t for t, k in topic_parent.items() if k == skill)
        seen = [t for t in topics if sum(masses.get(t, {}).get("assessed", [0.0, 0.0])) >= 1.0]
        r["coverage"] = len(seen) / len(topics) if topics else 1.0
        if r["demonstrated"] and r["coverage"] < COVERAGE_MIN:
            r["demonstrated"], r["status"] = False, "PROFICIENT_UNCONFIRMED"
            r["flags"].append("narrow_coverage")
    for topic, skill in sorted(topic_parent.items()):               # topic prior = rest of the skill
        s_all, f_all = _sum(nodes[skill])
        s_own, f_own = _sum(share.get(topic, {}))
        mu = (PRIOR_A + s_all - s_own) / (W + s_all + f_all - s_own - f_own)
        out[topic] = readout(nodes[topic], prior=(KAPPA * mu, KAPPA * (1.0 - mu)))
    return out


def mastery(ledger, now, prereqs=(), topic_parent=None):
    """Full recompute. prereqs: iterable of (pre, post). topic_parent: {topic_id: skill_id}."""
    topic_parent = topic_parent or {}
    out = _compute(ledger, now, prereqs, topic_parent, decay=True)
    undecayed = _compute(ledger, now, prereqs, topic_parent, decay=False)
    miss_days = {}
    for e in ledger:
        if (e.source in ITEM_SOURCES and not e.void and 0 <= now - e.ts <= MISS_WINDOW_DAYS
                and not is_rapid_guess(e) and item_score(e) < 0.5):
            miss_days.setdefault(e.node, set()).add(int(e.ts))
    for node, r in out.items():
        if not r["demonstrated"] and undecayed[node]["demonstrated"]:
            r["status"] = "STALE"                                   # was proven, the proof has aged out
        if len(miss_days.get(node, ())) >= MISS_DAYS and r["tested_mass"] >= N_MIN_TESTED and r["tested_estimate"] < 0.5:
            r["flags"].append("repeated_miss")
    return out


def goal_readiness(readouts, requirements):
    """requirements: {skill: (weight, target_level)} -> (score in 0..1, list of gating skills)."""
    total = sum(w for w, _ in requirements.values())
    score, gaps = 0.0, []
    for skill, (w, target) in sorted(requirements.items()):
        proven = readouts[skill]["proven_strict"] if skill in readouts else 0.0
        score += w * min(1.0, proven / target)
        if proven < target:
            gaps.append((skill, round(proven, 3), target))
    return (score / total if total else 0.0), gaps
```

## Appendix B. Tests (`code/test_mastery.py`, 13 tests, all passing)

```python
"""Property / unit tests for the mastery model. Run: python3 test_mastery.py"""
import hashlib
import json
import random
import mastery as M

E = M.Evidence


def digest(out):
    return hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()


def mk(n_ok, n_bad, node="k", src="quiz_item", ts=0.0, **kw):
    return [E(f"{node}-{src}-{ts}-{i}", ts, src, node, score=1.0 if i < n_ok else 0.0, **kw) for i in range(n_ok + n_bad)]


def test_determinism_and_order_invariance():
    rng = random.Random(0)
    led = mk(6, 3) + mk(2, 1, src="timed_item", ts=3.0) + [E("g", 1.0, "course_grade", "k", score=0.75)]
    ref = digest(M.mastery(led, 10.0))
    for _ in range(10):
        shuffled = led[:]
        rng.shuffle(shuffled)
        assert digest(M.mastery(shuffled, 10.0)) == ref


def test_monotone_in_evidence():
    base = mk(3, 2)
    r0 = M.mastery(base, 0.0)["k"]
    up = M.mastery(base + [E("x", 0.0, "quiz_item", "k", score=1.0)], 0.0)["k"]
    down = M.mastery(base + [E("x", 0.0, "quiz_item", "k", score=0.0)], 0.0)["k"]
    assert up["estimate"] > r0["estimate"] > down["estimate"]
    assert up["proven"] > r0["proven"] > down["proven"]


def test_claims_and_grades_never_prove():
    led = [E("s", 0, "self_declared", "k", score=0.85)] + [E(f"g{i}", 0, "course_grade", "k", score=0.95) for i in range(5)]
    r = M.mastery(led, 0.0)["k"]
    assert r["tested_mass"] == 0 and not r["demonstrated"] and r["status"] == "COMPLETED_UNVERIFIED"
    assert abs(r["proven"] - M.lower_bound(M.PRIOR_A, M.PRIOR_B, M.Z_BAND)) < 1e-12
    assert r["estimate"] < 0.80                                   # grade mass is capped at 4.0


def test_caps():
    one = M.mastery([E("s1", 0, "self_declared", "k", score=0.85)], 0.0)["k"]
    many = M.mastery([E(f"s{i}", 0, "self_declared", "k", score=0.85) for i in range(20)], 0.0)["k"]
    assert abs(one["estimate"] - many["estimate"]) < 1e-12        # repeating a claim adds nothing


def test_rapid_guess_ignored():
    base = mk(2, 2)
    fast = [E(f"r{i}", 0.0, "quiz_item", "k", score=1.0, n_options=4, rt=2.0, expected_rt=60.0) for i in range(8)]
    assert digest(M.mastery(base, 0.0)) == digest(M.mastery(base + fast, 0.0))


def test_void_equals_delete():
    base = mk(4, 1)
    extra = E("bad", 0.0, "quiz_item", "k", score=0.0)
    voided = E("bad", 0.0, "quiz_item", "k", score=0.0, void=True)
    assert digest(M.mastery(base, 0.0)) == digest(M.mastery(base + [voided], 0.0))
    assert digest(M.mastery(base, 0.0)) != digest(M.mastery(base + [extra], 0.0))


def test_decay_and_stale():
    led = mk(0, 0) + [E(f"c{i}", 0.0, "coding_item", "k", score=1.0, difficulty="hard", timed=True) for i in range(5)]
    fresh, later = M.mastery(led, 0.0)["k"], M.mastery(led, 400.0)["k"]
    assert fresh["status"] == "MASTERED" and later["status"] == "STALE"
    assert later["proven"] < fresh["proven"] and later["estimate"] < fresh["estimate"]
    assert later["estimate"] > M.PRIOR_A / M.W                    # decays toward the prior, never below it


def test_difficulty_asymmetry():
    hard_ok = M.mastery([E("a", 0, "quiz_item", "k", score=1.0, difficulty="hard")], 0)["k"]["estimate"]
    easy_ok = M.mastery([E("a", 0, "quiz_item", "k", score=1.0, difficulty="easy")], 0)["k"]["estimate"]
    hard_no = M.mastery([E("a", 0, "quiz_item", "k", score=0.0, difficulty="hard")], 0)["k"]["estimate"]
    easy_no = M.mastery([E("a", 0, "quiz_item", "k", score=0.0, difficulty="easy")], 0)["k"]["estimate"]
    assert hard_ok > easy_ok and easy_no < hard_no


def test_prerequisite_direction():
    parent = {"arrays": "dsa", "trees": "dsa"}
    edges = [("arrays", "trees")]
    ok_post = M.mastery(mk(3, 0, node="trees", src="coding_item"), 0, edges, parent)
    assert ok_post["arrays"]["status"] == "INFERRED" and ok_post["arrays"]["tested_mass"] == 0
    assert not ok_post["arrays"]["demonstrated"]                  # inference never proves anything
    fail_pre = M.mastery(mk(0, 3, node="arrays"), 0, edges, parent)
    none = M.mastery([], 0, edges, parent)
    assert fail_pre["trees"]["estimate"] < none["trees"]["estimate"]
    ok_pre = M.mastery(mk(3, 0, node="arrays"), 0, edges, parent)   # success on pre says nothing direct about post
    assert "inferred" not in str(ok_pre["trees"]["status"]).lower()


def test_skill_needs_breadth():
    parent = {"t1": "s", "t2": "s", "t3": "s", "t4": "s"}
    narrow = M.mastery(mk(12, 0, node="t1", src="coding_item", difficulty="hard"), 0, (), parent)
    assert not narrow["s"]["demonstrated"]
    broad = []
    for t in ("t1", "t2", "t3"):
        broad += mk(3, 0, node=t, src="coding_item", difficulty="hard")
    assert M.mastery(broad, 0, (), parent)["s"]["demonstrated"]


def test_mismatch_flags_and_repeated_miss():
    led = [E("s", 0, "self_declared", "k", score=0.85), E("g", 0, "course_grade", "k", score=0.85)]
    led += mk(1, 2, ts=1.0) + mk(0, 3, ts=9.0)
    r = M.mastery(led, 10.0)["k"]
    assert {"claim_vs_tested", "grade_vs_tested", "repeated_miss"} <= set(r["flags"])


def test_learning_event_discounts_old_tests_but_proves_nothing():
    only_done = M.mastery([E(f"L{i}", float(i), "module_completion", "k") for i in range(5)], 10.0)
    assert only_done.get("k", M.readout({}))["status"] == "UNKNOWN"          # completion alone is not evidence
    old_fail = mk(0, 6, ts=0.0)
    retest = mk(4, 0, ts=20.0)
    plain = M.mastery(old_fail + retest, 20.0)["k"]
    studied = M.mastery(old_fail + [E("L", 10.0, "module_completion", "k")] + retest, 20.0)["k"]
    assert studied["tested_estimate"] > plain["tested_estimate"]            # old failures count half
    before = M.mastery(old_fail, 9.0)["k"]
    after = M.mastery(old_fail + [E("L", 10.0, "module_completion", "k")], 11.0)["k"]
    assert not after["demonstrated"] and after["tested_mass"] < before["tested_mass"]
    assert abs(after["tested_estimate"] - before["tested_estimate"]) < 0.12  # wider, not rosier


def test_goal_readiness():
    led = [E(f"c{i}", 0.0, "coding_item", "dsa", score=1.0, difficulty="hard", timed=True) for i in range(6)]
    out = M.mastery(led, 0.0)
    score, gaps = M.goal_readiness(out, {"dsa": (2.0, 0.70), "os": (1.0, 0.60)})
    assert 0.0 < score < 1.0 and [g[0] for g in gaps] == ["os"]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok ", t.__name__)
    print(f"{len(tests)} tests passed")
```

## Appendix C. Raw simulation output

```text
== A. Rasch-consistency of difficulty weights (20000 items, no decay, open response)
true_m  easy_only  medium_only  hard_only  mixed
 0.20      0.199      0.204      0.190      0.202
 0.30      0.304      0.301      0.294      0.299
 0.50      0.499      0.499      0.503      0.501
 0.60      0.600      0.597      0.600      0.601
 0.70      0.696      0.700      0.701      0.699
 0.80      0.798      0.803      0.806      0.804
 0.90      0.900      0.900      0.900      0.899
== C. 4-option MCQ: asymptotic estimate with the (1 - 1/k) discount (20000 medium items)
true_m=0.001  estimate=0.198
true_m=0.200  estimate=0.334
true_m=0.500  estimate=0.547
true_m=0.700  estimate=0.731
true_m=0.800  estimate=0.817
true_m=0.900  estimate=0.900
== B. Mastery decisions within 30 items (stationary learner, 2000 learners per row)
   P(declared) and median items-to-declare. Mixed difficulty = medium,hard alternating, open response.
true_m | advance rule    | MASTERED z=.84  | MASTERED z=1.28 | BKT>=.95        | 3-in-a-row      | 5-in-a-row
 0.40  |  0.05 med=  5   |  0.00 med=  8   |  0.00 med= 10   |  0.41 med= 15   |  0.39 med= 15   |  0.03 med= 17  
 0.50  |  0.15 med=  5   |  0.01 med=  8   |  0.00 med= 13   |  0.68 med= 13   |  0.65 med= 13   |  0.11 med= 17  
 0.60  |  0.36 med=  5   |  0.06 med= 11   |  0.01 med= 14   |  0.89 med=  9   |  0.87 med= 10   |  0.30 med= 15  
 0.70  |  0.69 med=  5   |  0.26 med= 14   |  0.11 med= 16   |  0.98 med=  7   |  0.98 med=  7   |  0.59 med= 14  
 0.80  |  0.95 med=  5   |  0.72 med= 14   |  0.49 med= 16   |  1.00 med=  5   |  1.00 med=  5   |  0.88 med= 11  
 0.90  |  1.00 med=  3   |  0.99 med=  8   |  0.96 med= 13   |  1.00 med=  3   |  1.00 med=  3   |  0.99 med=  7  
 0.95  |  1.00 med=  3   |  1.00 med=  6   |  1.00 med= 10   |  1.00 med=  3   |  1.00 med=  3   |  1.00 med=  5  
== B2. Chance-level guesser on 4-option MCQs (knows nothing): P(mastery declared within 30 items)
{'ours': 0.0, 'bkt': 0.311, 'n3': 0.289}
== D. Decay: typical mastered profile = grade 9 + 4/5 medium quiz + 5/5 hard timed, then no practice
hl_item=90: 0d est=0.86(100%) proven=0.78 M | 90d est=0.81(94%) proven=0.68 - | 180d est=0.74(86%) proven=0.54 - | 365d est=0.59(69%) proven=0.28 - | 730d est=0.42(49%) proven=0.12 - | 1095d est=0.36(42%) proven=0.11 -
hl_item=120: 0d est=0.86(100%) proven=0.78 M | 90d est=0.82(96%) proven=0.71 M | 180d est=0.78(90%) proven=0.61 - | 365d est=0.66(76%) proven=0.40 - | 730d est=0.45(53%) proven=0.16 - | 1095d est=0.37(43%) proven=0.12 -
hl_item=150: 0d est=0.86(100%) proven=0.78 M | 90d est=0.83(97%) proven=0.72 M | 180d est=0.80(93%) proven=0.65 - | 365d est=0.70(82%) proven=0.48 - | 730d est=0.50(58%) proven=0.21 - | 1095d est=0.38(45%) proven=0.13 -
hl_item=180: 0d est=0.86(100%) proven=0.78 M | 90d est=0.84(97%) proven=0.73 M | 180d est=0.81(94%) proven=0.68 - | 365d est=0.73(85%) proven=0.54 - | 730d est=0.55(64%) proven=0.28 - | 1095d est=0.41(48%) proven=0.16 -
== F. Fusion walk-through for one skill ('dsa'), day numbers are days since profile creation
d0 self-declared 'advanced' only                           est=0.38 [0.12,0.74] conf=0.20 tested_mass=0.0 proven=0.11 status=CLAIMED flags=[]
d0 + course grade 7/10 (entered manually)                  est=0.50 [0.24,0.76] conf=0.56 tested_mass=0.0 proven=0.11 status=COMPLETED_UNVERIFIED flags=[]
d1 + diagnostic 2/5 (4-option MCQ, medium)                 est=0.42 [0.24,0.62] conf=0.78 tested_mass=4.5 proven=0.19 status=STRUGGLING flags=['claim_vs_tested', 'grade_vs_tested']
d45 WEAK mid-sem quiz 2/6 medium                           est=0.38 [0.24,0.55] conf=0.85 tested_mass=9.5 proven=0.22 status=STRUGGLING flags=['claim_vs_tested', 'grade_vs_tested', 'repeated_miss']
d45 STRONG mid-sem quiz 5/6 hard                           est=0.69 [0.54,0.81] conf=0.88 tested_mass=12.3 proven=0.59 status=DEVELOPING flags=[]
d90 strong path + 3/3 hard timed coding problems           est=0.79 [0.66,0.88] conf=0.90 tested_mass=16.9 proven=0.72 status=MASTERED flags=[]
d120 + project rubric 0.8                                  est=0.78 [0.65,0.88] conf=0.91 tested_mass=17.2 proven=0.71 status=MASTERED flags=[]
d485 same ledger one year later, no new evidence           est=0.63 [0.38,0.83] conf=0.67 tested_mass=3.2 proven=0.45 status=STALE flags=[]
d45 alt: 6/6 correct MCQ but each answered in 2 s          est=0.42 [0.23,0.64] conf=0.74 tested_mass=3.5 proven=0.18 status=STRUGGLING flags=['claim_vs_tested', 'grade_vs_tested']
== G. Prerequisite propagation and topic shrinkage
3/3 hard coding on graphs -> dsa     est=0.77 proven=0.60 tested_mass=4.0 status=PROFICIENT_UNCONFIRMED coverage=0.25
3/3 hard coding on graphs -> graphs  est=0.85 proven=0.73 tested_mass=7.4 status=MASTERED
3/3 hard coding on graphs -> trees   est=0.88 proven=0.11 tested_mass=0.0 status=INFERRED
3/3 hard coding on graphs -> arrays  est=0.77 proven=0.11 tested_mass=0.0 status=UNKNOWN
3/3 hard coding on graphs -> dp      est=0.77 proven=0.11 tested_mass=0.0 status=UNKNOWN
0/4 on arrays            -> arrays  est=0.10 status=STRUGGLING
0/4 on arrays            -> trees   est=0.05 status=INFERRED
0/4 on arrays            -> graphs  est=0.10 status=UNKNOWN
== H. Clean successes needed for MASTERED from a cold start (tested-only posterior, z=0.8416, T_m=0.70)
medium quiz item (open response)     all-correct:   7   with one miss: 10
medium quiz item (4-option MCQ)      all-correct:   9   with one miss: 13
hard quiz item (open response)       all-correct:   4   with one miss: 6
hard timed item                      all-correct:   4   with one miss: 5
hard coding item                     all-correct:   3   with one miss: 4
easy quiz item (open response)       all-correct:  11   with one miss: 19
== I. Days until MASTERED lapses with no new evidence (item half-life 120 d)
just mastered: 4 hard coding   lapses after 76 days
6 hard coding                  lapses after 146 days
10 hard coding                 lapses after 235 days
20 hard coding                 lapses after 355 days
== J. Calibration of next-item prediction after n items (5000 learners, true m ~ Uniform(0.15,0.95))
n= 3: Brier=0.2376 (constant 0.55 baseline 0.2482)  ECE=0.098
n= 5: Brier=0.2293 (constant 0.55 baseline 0.2470)  ECE=0.083
n=10: Brier=0.2122 (constant 0.55 baseline 0.2485)  ECE=0.040
n=20: Brier=0.2028 (constant 0.55 baseline 0.2472)  ECE=0.026
== K. Width of the 80% band and |estimate - truth| after n medium/hard items (2000 learners per n)
n= 0: mean band width=0.64  mean abs error=0.273
n= 3: mean band width=0.46  mean abs error=0.170
n= 5: mean band width=0.40  mean abs error=0.142
n= 8: mean band width=0.34  mean abs error=0.120
n=12: mean band width=0.29  mean abs error=0.096
n=20: mean band width=0.23  mean abs error=0.076
== L. Source weights from validity coefficients: n_eq = r^2 (1-rho1) / (rho1 (1-r^2))
rho1=0.10: r=0.29->0.83  r=0.34->1.18  r=0.39->1.61  r=0.50->3.00  r=0.60->5.06
rho1=0.15: r=0.29->0.52  r=0.34->0.74  r=0.39->1.02  r=0.50->1.89  r=0.60->3.19
rho1=0.20: r=0.29->0.37  r=0.34->0.52  r=0.39->0.72  r=0.50->1.33  r=0.60->2.25
== M. Mis-specified difficulty tags: model assumes hard = +1 logit, truth is +0.5 / +1 / +2 (hard-only stream, 20000 items)
true_m  true_gap=0.5  true_gap=1.0  true_gap=2.0
 0.30        0.420        0.302        0.141
 0.50        0.627        0.507        0.264
 0.70        0.792        0.701        0.461
 0.80        0.870        0.797        0.593
 0.90        0.938        0.898        0.767
== N. Same, but a balanced easy/medium/hard mix (errors partly cancel)
 0.30        0.294        0.300        0.337
 0.50        0.500        0.498        0.500
 0.70        0.708        0.699        0.661
 0.80        0.807        0.801        0.753
 0.90        0.903        0.901        0.860
== O. Learner who improves: true m 0.35 for 10 items, then 0.85 (after study). Estimate after each block of 5 items
weekly blocks: 0.32 0.33 0.51 0.60 0.65 0.69 0.71 0.73 (truth: 0.35 0.35 then 0.85)
```
