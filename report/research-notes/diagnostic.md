# Track: Short adaptive diagnostic assessment and cold-start item calibration

Research date: 2026-11-12. All URLs below were opened on that date unless marked "(not opened)".
Numbers labelled "our simulation" come from a prototype written for this track (pure numpy,
deterministic, seeds fixed); they are synthetic evidence, not literature.

Prototype and raw outputs:
- ../reference/diagnostic/diag_sim.py (engine + student generator + experiments)
- ../reference/diagnostic/extra.py (credibility / IDK-profile / persona experiments)
- ../reference/diagnostic/fixed_opt.py (data-optimised static-form baseline)
- ../reference/diagnostic/out_2000.txt, extra_2000.txt, fixed_opt_2000.txt (results, 2000 simulated students each)
  (out_2000.txt was produced by the earlier snapshot diag_sim_v1.py in the same folder; the engine is
  identical - the row "adaptive_hi0.85" there and "base_hi0.85" in extra_2000.txt agree to every digit.
  Reproduce with: python3 diag_sim.py 2000 ; python3 extra.py 2000 ; python3 fixed_opt.py 2000)

---------------------------------------------------------------------------------------------------

## 0. Decision summary (read this first)

ONE algorithm: a **Bayesian knowledge-state diagnostic over the prerequisite DAG** (Knowledge Space
Theory / BLIM response model, with a conjunctive Bayesian-network prior over skills), computed
exactly by enumerating prerequisite-consistent states per skill cluster.

- State: binary mastery per skill (about 25), joint posterior over states that respect the DAG.
- Priors: grades and self-ratings enter as capped likelihood ratios (evidence-log entries with a
  source), not as facts.
- Item selection: the item with the largest expected reduction of goal-weighted marginal entropy
  (one-step lookahead, closed form), randomesque top-3 with a seeded PRNG.
- Response model: three outcomes (correct / wrong / "I don't know") with slip and guess taken from
  a small lookup table (item format x difficulty tier). No per-item continuous difficulty at cold start.
- Stop: min 6 items; stop when every goal-relevant skill is classified (p >= 0.85 or p <= 0.20), or no
  item is worth >= 0.03 bits, or 14 items, or 13 minutes (hard 15).
- Output: per-skill probability + label (Proficient-verified / Presumed / Uncertain / Not yet) +
  evidence trail + the "frontier" (skills whose prerequisites are mastered but which are not).
- Zero LLM calls at runtime. A pure function of (KB version, evidence log, seed) -> identical on re-run.

Why this and not IRT-CAT: with about 25 skills and 10-15 items there is less than one item per
skill; the only way to place a student is to exploit structure (prerequisites) and priors. IRT-CAT
needs calibrated item parameters (hundreds of real responses per item) that do not exist, and it
returns an ability number per domain, not the per-skill mastery map the planner needs.

Headline numbers from our simulation (2000 synthetic students x 25 skills, mis-specified on purpose):
mean 9.5 items / 9.8 minutes (P95 13.9 min); skill-level accuracy 0.939 (prior only 0.861); AUROC
0.967; "Proficient" labels correct 92%; false-mastery 1.5% of skill decisions; 4.8% of skills left
"uncertain"; 10 adaptive items match a 19-20 item optimised fixed form; priors are worth about 8 items.

---------------------------------------------------------------------------------------------------

## 1. What ALEKS / Knowledge Space Theory actually does (and how many questions it asks)

Primary source: Cosyn, Uzun, Doble, Matayoshi (2021), "A practical perspective on knowledge space
theory: ALEKS and its data", Journal of Mathematical Psychology 101:102512 (preprint PDF read in full
for sections 1-2). https://www.mheducation.com/content/dam/mhe/research/prek-12/essa-tier-4/aleks-practical-perspective-knowledge-space-theory.pdf

Facts taken from the paper (quotes are verbatim):
- Scale: a typical course has "about 300 to 600 items" (item = problem type). For College Placement
  (314 items) the number of feasible knowledge states is "about 10^23", versus 2^314 subsets.
- Why the cap: 10^23 is about 2^77, so "an algorithm that could eliminate half of the remaining
  states after each question would still require 77 questions in the worst case ... It is not
  practical ... Based on the feedback from students and instructors over the years, the number of
  questions in an initial assessment has been capped at 30." One of these is a random "extra problem"
  used only for validation, "So there are actually up to 29 questions".
- Procedure: a probability distribution over knowledge states; each question is "an item that roughly
  splits the distribution into two equal parts" (likelihood close to 0.5 = half-split rule); after
  each response the state probabilities are updated; the initial distribution "is not uniform but is
  instead informed by past assessment data from the course".
- Scaling trick: too many states to enumerate, so "the set of items in the course is partitioned into
  several subsets, and the assessment is run in parallel, simultaneously on these subsets", each with
  its own enumerable sub-structure, with information carried across subsets.
- Classification and stopping: an item is "in-state" if its likelihood is above 80%, "out-of-state"
  below 20%, otherwise "uncertain". "Most often, however, the assessment ends because it reached the
  maximum number of questions." Uncertain items are excluded from the state and then fast-tracked
  in learning mode (target score 3 instead of 5).
- "I don't know": a button was added because the update after a wrong answer "cannot be very
  aggressive given that there is a non-negligible chance for a careless error"; selecting it "results
  in a substantial increase in the probabilities of the states not containing the item, thereby
  decreasing the total number of questions required". Footnote 3: "the update parameters in ALEKS are
  about 35 for a correct answer, 5 for an incorrect answer, and 50 for 'I don't know'".
  Our derivation: under the Bayesian reading of the multiplicative rule ((1-beta)/eta = 35,
  (1-eta)/beta = 5) these imply lucky-guess eta about 0.023 and careless-error beta about 0.195.
  (The linking formula is from Falmagne and Doignon 2011, Remark 13.4.5, which we did not open.)
- Format: "ALEKS items typically have open-ended answers ... the system avoids multiple choice
  formats ... the lucky guess probability may be assumed to be very small."
- Accuracy (Table 2, 3.1 million initial assessments; prediction vs the extra problem):
  AUROC 0.875 / 0.863 / 0.889, point-biserial 0.634 / 0.602 / 0.671, accuracy 0.801 / 0.808 / 0.814
  (Sixth-Grade Math / College Algebra / College Placement).
- Calibration (Table 3): items classified in-state are answered correctly 79.4% / 74.0% / 83.8% of the
  time; out-of-state 11.0% / 11.0% / 10.2%; 17.0% / 10.7% / 16.8% of items remain uncertain (correct
  rate 0.43-0.45).
- Convergence: "the values converge early in the assessment, with the changes being minimal after
  question 10" (Figure 1).
- IDK behaviour (Fig. 3): IDK rates are near zero for items inside the state ("students appear to
  recognize when they do in fact know how to solve an item") and rise to about 0.6 (placement test)
  or about 0.8 (learning course) for items far outside it. So IDK use depends on stakes.

Current product (flagged as changed recently): McGraw Hill flyer "ALEKS Innovations: Shorter, Smarter
Knowledge Checks" (PDF created 2021-11-19): "the Initial Knowledge Check now has a maximum of 25
questions instead of 30"; "Students using the new, shorter Knowledge Checks in ALEKS are learning 9%
more on average" (vendor claim). https://www.mheducation.com/content/dam/mhe/highered/documents/aleks/innovation-shorter-smarter-knowledge-checks.pdf
Support page: a Knowledge Check asks "approximately 20-30 questions"; students "can select I Don't
Know"; they are not told whether answers are correct. https://www.mheducation.com/support/aleks-support-center/knowledge/what-is-a-knowledge-check.html

Shortening by a learned stopping rule: Matayoshi, Cosyn, Uzun (2021), IJAIED 31(2):304-336, "Are We
There Yet? ...": with data from more than 1.4 million assessments, an RNN-based stopping algorithm
"can reduce the average assessment length by over 26%, while a high degree of accuracy is
maintained". https://jmatayoshi.github.io/publications/IJAIED2021_assessment_stopping_preprint.pdf

Reliability benchmark: Doble, Matayoshi, Cosyn, Uzun, Karami (2019), IJAIED 29:258-282, simulation
seeded by 742,851 real ALEKS PPL assessments: Pearson r = .958 between assessed and re-simulated
percentage scores; conditional SEM 3.3 to 9.1 percentage points by score band (overall about 4.94
points); the procedure "stops when either (i) 29 questions have been asked, or (ii) there is no longer
any useful question to be asked". They note there is no standard reliability method for adaptive
assessments in the AIED/ITS literature. https://jmatayoshi.github.io/publications/IJAIED2019_KST_reliability_preprint.pdf

Algorithms: Eppstein (2008), "Learning Sequences", arXiv:0803.4030: ALEKS algorithms for "generating
all states that are possible according to a description of a learning space in terms of a partial
order, and using Bayesian statistics to determine the most likely state". https://arxiv.org/abs/0803.4030

Priors in KST: Heller and Repitsch (2012), Methodology 8(1):12-22: simulations show "both efficiency
and accuracy of the assessment exhibit considerable sensitivity to the choice of parameters and prior
information as captured by the initial likelihood of the knowledge states"; they propose an extension
to cope with incorrect priors. https://psycnet.apa.org/record/2012-06139-002

University-scale KST tutor: de Chiusole, Stefanutti, Anselmi, Robusto (2020), "Stat-Knowlab", IJAIED
30:668-700 (abstract only; full text paywalled): assessment + learning modules for a university basic
statistics course. https://link.springer.com/article/10.1007/s40593-020-00223-1

Implication for us: 25 skills is a tiny structure by ALEKS standards. Our 4 clusters have
29 x 11 x 10 x 7 = 22,330 prerequisite-consistent states (2^14.4), so everything ALEKS approximates
we can compute exactly. But the information budget is the same: a noise-free binary search would
still need about 15 questions with no prior, and real items deliver 0.2-0.5 bits each (section 4.3),
so a 10-15 item test can only work with priors and must be allowed to leave some skills "uncertain".

---------------------------------------------------------------------------------------------------

## 2. Alternatives considered

### 2.1 Unidimensional IRT-CAT
- Needs calibrated item parameters. Sample-size guidance (Linacre 1994, Rasch Measurement
  Transactions 7:4 p.328): item difficulty stable within +-1 logit (95%) needs 16-36 examinees ("30
  ... minimum for dichotomies"), +-0.5 logit needs 64-144 ("100"), high stakes 250+.
  https://www.rasch.org/rmt/rmt74m.htm
- Returns one theta per test. Mapping theta to 25 skill masteries needs a second model.
- Efficiency evidence is real (section 5) but assumes a calibrated bank.

### 2.2 Multidimensional CAT (MCAT / MIRT)
- Segall (1996), Psychometrika 61(2):331-354: simulated MAT "can provide equal or higher
  reliabilities with about one-third fewer items than are required by one-dimensional adaptive
  testing". https://www.cambridge.org/core/journals/psychometrika/article/abs/multidimensional-adaptive-testing/AFEDC8D8B16C4DD8D83978B4B0922EDF
- The gain comes from the correlation between dimensions (the same idea as our DAG propagation), but
  MIRT calibration needs far more data than unidimensional IRT, and 25 dimensions with 12 items is
  not identifiable without a strong prior covariance. Not viable at cold start.

### 2.3 Cognitive-diagnosis CAT (CD-CAT, DINA) and poset classification
- Cheng (2009), Psychometrika 74(4):619-632: item selection for latent-class CAT via Kullback-Leibler
  and Shannon entropy heuristics. https://www.cambridge.org/core/journals/psychometrika/article/abs/when-cognitive-diagnosis-meets-computerized-adaptive-testing-cdcat/66C88AF5AA20B6C05B85B05AD32BA179
- Tatsuoka and Ferguson (2003), JRSS-B 65(1):143-157, "Sequential classification on partially ordered
  sets": conditions under which the posterior of the true state converges to 1 and optimal rates for
  experiment-selection rules on finite posets (preprint page opened; journal details from index).
  https://www.math.ucla.edu/~tom/papers/SeqClass.html
- How many items unstructured attributes need: Guo and Zheng (2019), Frontiers in Psychology 10:1122,
  DINA, 300-item bank, stop when the largest posterior state probability >= 0.8: 4 attributes -> mean
  5.5 items (pattern accuracy 0.869); 6 -> 10.6 (0.856); 8 -> 24.1 (0.845). With a 1000-item bank and
  the two-criterion rule (0.8 / 0.1): 8 attributes -> 13.0 items (0.829), 10 -> 21.3 (0.849).
  https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2019.01122/full
  Reading: 1.5 to 3 items per independent binary attribute for about 85% pattern accuracy. 25
  independent skills would need 40-75 items. Structure and priors are mandatory, not optional.
- Lee and Gu (2023), arXiv:2301.03665, "Latent Conjunctive Bayesian Network": unifies attribute
  hierarchies (hard prerequisite constraints) with a Bayesian network; "identifiable, interpretable,
  and parsimonious". This is the statistical model family our prior belongs to.
  https://arxiv.org/abs/2301.03665

### 2.4 Bayesian-network adaptive testing
- Almond and Mislevy: graphical models for CAT (AISTATS 1997 version opened; the 1999 journal version
  is Applied Psychological Measurement 23(3):223-237, not opened). https://proceedings.mlr.press/r1/almond97b.html
- Vomlel (2004), Kybernetika 40(3):333-348, "Building adaptive tests using Bayesian networks" (scan
  read): test strategies minimise the expected Shannon entropy of the skill distribution at the end
  of the test; "The student model encode dependence between skills. Therefore adaptive tests can be
  substantially shortened while the test precision is kept." https://www.kybernetika.cz/content/2004/3/333/paper.pdf
- Plajner and Vomlel (2020), arXiv:2009.06981 (abstract): BN models with monotonicity constraints on
  the Czech National Mathematics Exam, "we can shorten the test while keeping its reliability".
- Desmarais and Pu (2005), IJAIED 15(4):291-323, POKS (item-to-item partial-order structures,
  no hidden nodes) vs 2PL IRT on a 34-item Unix test and a 160-item French test: comparable
  master/non-master classification, POKS better at predicting individual item outcomes
  (bibliographic record opened; abstract content from search snippet only - publisher page blocked).
  https://publications.polymtl.ca/71501/
- Bachrach, Graepel, Minka, Guiver (2012), arXiv:1206.6386 (abstract): greedy minimisation of expected
  model entropy "requires fewer questions to obtain the same accuracy as a static test".
- A general BN library (pgmpy, MIT) would work but adds latency and a dependency for no gain at 25
  binary nodes; exact enumeration is the special case and is about 150 lines of numpy.

### 2.5 Elo / rating systems
- Pelanek (2016), Computers and Education 98:169-179 (accepted manuscript read):
  P(correct) = 1/k + (1 - 1/k) / (1 + exp(-(theta - d))) for k-option MCQ;
  theta += K (correct - P), d += K (P - correct); uncertainty function U(n) = a / (1 + b n) with
  a = 1, b = 0.05 as a starting point. Findings: Elo "gives nearly the same estimates as joint maximum
  likelihood" for Rasch; proportion-correct fails under adaptive item selection; "the system needs at
  least 100 students to get good estimates of item difficulty"; with good difficulties "just 10
  answers per student are sufficient to produce reasonable skill estimates (correlation 0.8 with the
  ground truth)"; Elo "is suitable mainly for adaptive practice or low stakes testing" and "More
  complex domains, involving for example prerequisite relations among skills, require more involved
  student modeling approaches". https://www.fi.muni.cz/~xpelanek/publications/CAE-elo.pdf
- So Elo is the right tool for online difficulty tracking in the practice loop once there is traffic,
  not for a 12-item placement over 25 prerequisite-linked skills with no data.

### 2.6 Neural CAT (BOBCAT, NCAT, etc. as packaged in EduCAT)
- Needs response logs to train and PyTorch in the image. Not compatible with cold start, the 5 GB
  image, or "consistent and largely deterministic".

---------------------------------------------------------------------------------------------------

## 3. Design building blocks from the CAT literature

### 3.1 Item selection
- KST: half-split (item marginal closest to 0.5). CD-CAT: Shannon entropy / posterior-weighted KL.
  BN-CAT: expected entropy.
- Useful identity (our derivation): for a single-skill item j on skill s, the response R_j is
  independent of the rest of the state given M_s, hence I(K; R_j) = I(M_s; R_j). The information an
  item gives about the WHOLE state is bounded by 1 bit and depends only on p_s and the item's
  slip/guess. Structure helps only through which skill you ask and how the answer moves the other
  marginals. We therefore score items by the expected reduction of the sum of goal-weighted MARGINAL
  entropies, which rewards hub skills whose answer resolves ancestors and descendants.
- Information per time unit: Fan, Wang, Chang, Douglas (2012), JEBS 37(5):655-670 select by Fisher
  information divided by expected response time (record via RePEc, not opened in full).
  Our simulation: selecting by bits per minute saved 1.6 minutes (9.8 -> 8.2) at -0.7 points of
  accuracy and +1.6 items. Kept as an optional switch, not the default.

### 3.2 Stopping rules
- Babcock and Weiss (2012), Journal of Computerized Adaptive Testing 1(1) (journal page opened;
  abstract paraphrased by the fetch tool): standard-error termination works well if the SE level is
  low enough; change-in-theta performs comparably; "Fixed-length CATs performed either slightly worse
  or comparable to their variable-length termination counterparts"; earlier claims of bias in
  variable-length CATs were artifacts. https://www.jcatpub.net/index.php/jcat/article/view/16
- CD-CAT: Tatsuoka rule (largest posterior state probability >= 0.80) and the two-criterion rule of
  Hsu, Wang, Chen (2013), Applied Psychological Measurement 37(7):563-582 (largest >= P1 and second
  largest <= 0.10); numbers in section 2.3. https://repository.eduhk.hk/en/publications/variable-length-computerized-adaptive-testing-based-on-cognitive--5/
- ALEKS: per-item 0.8 / 0.2 classification + cap; usually ends at the cap.
- Miscalibration interacts with stopping: Sun, Liu, Xin, Song (2020), Frontiers in Psychology
  11:575141 (abstract): with item calibration error in variable-length CD-CAT "the average test
  lengths is shorter, and the test efficiency is overestimated" (the test stops early because it is
  over-confident). Frans, Braeken, Veldkamp, Paap (2022), Applied Psychological Measurement 47(1):
  the risk of a precise but biased prior "can be mitigated by setting a minimum number of items".
  https://pmc.ncbi.nlm.nih.gov/articles/PMC9679926/
  => we use a minimum length (6), marginal 0.85 / 0.20 thresholds, and a cap.

### 3.3 Content balancing and exposure control
- Georgiadou, Triantafillou, Economides (2007), JTLA 5(8) (PDF read): randomesque (Kingsbury and Zara
  1989) "repeatedly selects the same number of the most informative items (e.g. 2, 3, 4, ..., 10) from
  which one is randomly selected"; 5-4-3-2-1 (McBride and Martin 1983) randomises only the first
  items; Sympson-Hetter needs exposure parameters "determined over a series of iterative simulations".
  https://ejournals.bc.edu/index.php/jtla/article/view/1647
- For a bank of about 100 items and a demo-scale population, randomesque top-3 with a seeded PRNG is
  enough; Sympson-Hetter is overkill. Our simulation: top-3 randomesque costs nothing measurable
  (accuracy 0.938 vs 0.938 for strict top-1).
- Content balancing: goal weights w_s inside the gain, max 2 items per skill, max half of the items
  from one cluster while another goal-relevant cluster still has unresolved skills.

---------------------------------------------------------------------------------------------------

## 4. Cold-start item calibration: what the evidence supports

### 4.1 How accurate are difficulty judgements without response data?

| Source | Setting | Result |
|---|---|---|
| Kolesnikova, Fedyanin, Hofman, Brinkhuis, Bolsinova (2026), arXiv:2605.18562 | 3 LLMs (GPT-4o, DeepSeek Chat, Qwen 3), 6 primary-math domains, 60 items each, Math Garden empirical difficulty | Mean Spearman by configuration: absolute/hard/zero-shot .486; absolute/hard/few-shot .580; absolute/soft/zero-shot .625; absolute/soft/few-shot .672; pairwise/hard/zero-shot .730; pairwise/soft/zero-shot .732. By domain: subtraction .771 ... text problems .501. "Pairwise comparison consistently outperformed absolute judgement". Their review of HUMAN experts: pooled judges r about .72-.83 in the best studies, individuals .40-.85, other studies below .50, standard-setting studies .04-.54. |
| Li, Chen, Xiao, Chen, Jiao, Zhou (2025/2026), arXiv:2512.18880 (ACL 2026 camera-ready) | 21 LLMs, direct difficulty estimates vs field-test difficulty | Spearman averaged over models: USMLE .13, Cambridge reading .30, SAT reading .29, SAT math .41, overall .28; best model average .44 (GPT-4.1). "Overall alignment remains weak"; models converge to a "machine consensus"; low-proficiency personas widen the spread but "systematic underestimation persists". |
| Yaneva et al. (2024), BEA 2024 shared task, ACL Anthology 2024.bea-1.39 | 667 retired USMLE MCQs, 17 teams | Best RMSE 0.299 vs dummy-regressor 0.311 ("even the best solution outperformed the baseline by only a small margin"). Earlier Ha et al. 2019 on 12,038 items: 0.225 vs 0.237. |
| Xiong, Walker, Jiang (2026), arXiv:2610.38402 | USMLE and PANCE, open-weight LLMs as judges and examinees | Pairwise judgement is the most consistent signal; best Spearman .447 (USMLE; BEA-2024 best was .25) and .494 (PANCE); simulated-examinee signals add little. |
| Razavi and Powers (2025, v2 2026), arXiv:2504.08804 | 5170 K-5 math/reading items | Direct LLM rating: moderate to strong correlation, worse in early grades; LLM-extracted features + tree models (needs labelled data): up to r = .87. |
| Brant, Kuhn, Pang (2026), arXiv:2602.06631 | 10 LLMs vs official IRT parameters of 1031 ENEM items | "the best models achieve moderate rank correlation, they systematically underestimate difficulty"; LLMs "function best as calibrated screeners rather than authoritative oracles". |
| Acquaye, Huang, Carpuat, Rudinger (2026), arXiv:2601.09953 | Open-source LLMs role-playing a classroom, NAEP math MCQs, IRT fit on simulated responses | "LLMs are poor direct judges of problem difficulty"; simulation gives r up to .75 / .76 / .82 (grades 4 / 8 / 12); weaker models (Gemma) predict better than stronger ones. |
| Liu, Bhandari, Pardos (2024), arXiv:2407.10899 | 6 LLMs as respondents, college algebra | Item parameters from LLM respondents correlate > 0.8 with human-calibrated ones (GPT-3.5); no single LLM mimics the human ability distribution; augmenting human data lifts Spearman .89 -> .93. |
| Kibble and Johnson (2011), Adv Physiol Educ 35:396-401 (abstract via repository, not opened in full) | Faculty labelled items easy/moderate/hard before exams | rho = -0.19 between intended difficulty and scores; faculty correct 48% of the time; cognitive level vs score rho = 0.09 (n.s.). |
| Hamamoto Filho et al. (2020), Sao Paulo Med J 138(1):33-39 | 119 progress-test items, expert panel | 54% match between expected and real difficulty class; Bloom level vs difficulty rho = 0.172 (P = 0.06, n.s.); Bloom level vs discrimination rho = 0.25 (P = 0.006). |

URLs: https://arxiv.org/abs/2605.18562 ; https://arxiv.org/abs/2512.18880 ; https://aclanthology.org/2024.bea-1.39/ ;
https://arxiv.org/abs/2610.38402 ; https://arxiv.org/abs/2504.08804 ; https://arxiv.org/abs/2602.06631 ;
https://arxiv.org/abs/2601.09953 ; https://arxiv.org/abs/2407.10899 ; https://pmc.ncbi.nlm.nih.gov/articles/PMC9673841/

Reading of the evidence:
1. Zero-shot LLM difficulty is a RANKING signal of moderate strength (Spearman roughly 0.3-0.7, best
   about 0.73 with pairwise comparison in an easy domain, 0.13-0.45 on professional-exam items).
   Human experts are in the same band. Neither supports a calibrated logit scale.
2. Pairwise comparison beats absolute rating by about 0.12-0.15 Spearman; soft token probabilities
   help absolute ratings but need logprobs, which not every LiteLLM-routed model exposes.
3. LLMs underestimate difficulty systematically (the "easy trap"; La Hadi et al. 2026,
   arXiv:2607.26067 report Spearman 0.52-0.70 but large misses on misconception-driven items).
4. LLM-simulated students can reach r about 0.75-0.82 but need many calls per item, are model
   specific, and work better with weaker models: an offline nice-to-have, not a dependency.

### 4.2 Bloom level as a difficulty prior
- Weak and inconsistent: rho 0.09 (Kibble and Johnson), rho 0.172 n.s. (Hamamoto Filho et al.);
  Testa, Toscano, Rosato (2018), Frontiers in Psychology 9:1585: in 164 statistics items Knowledge
  items had facility 57.1 vs 46.8 for Application, no relation with discrimination (p = 0.891), and
  the Bloom effect vanished once other item features were controlled.
  https://www.frontiersin.org/articles/10.3389/fpsyg.2018.01585/full
- Decision: store Bloom level as "what the item can certify" (a Remember item cannot certify
  Apply-level proficiency), not as its difficulty.

### 4.3 What an item is worth (our computation from the response model, p = 0.5)

| Item type (slip, guess) | bits | LR correct | LR wrong | LR IDK | p after correct | p after wrong |
|---|---|---|---|---|---|---|
| True/false, tier M (0.20, 0.50), no IDK | 0.073 | 1.6 | 0.40 | - | 0.62 | 0.29 |
| 4-option MCQ, tier M (0.20, 0.25), no IDK | 0.232 | 3.2 | 0.27 | - | 0.76 | 0.21 |
| 4-option MCQ, tier M, with IDK button | 0.298 | 4.4 | 0.37 | 0.10 | 0.82 | 0.27 |
| MCQ tier E (0.10, 0.40), with IDK | 0.286 | 3.1 | 0.23 | 0.10 | 0.76 | 0.19 |
| MCQ tier H (0.35, 0.20), with IDK | 0.234 | 4.5 | 0.61 | 0.10 | 0.82 | 0.38 |
| Constructed response tier M (0.20, 0.05), with IDK | 0.492 | 22 | 0.29 | 0.10 | 0.96 | 0.23 |
| Constructed response tier H (0.35, 0.03), with IDK | 0.393 | 30 | 0.50 | 0.10 | 0.97 | 0.33 |

Consequences: never use true/false; one correct MCQ cannot certify a skill from a neutral prior
(0.82 < 0.85) but one auto-graded constructed response can; the IDK button adds about 28% information
to an MCQ. Per minute, MCQ+IDK (about 45 s) and CR (about 80 s) are roughly equal, so a mixed bank is fine.

### 4.4 Why tiers and not per-item continuous parameters at cold start
- Selection capitalises on noise: with noisy per-item estimates the selector keeps choosing the
  items whose discrimination was over-estimated (Sun et al. 2020 above; Xiao, Domingue, Ram, Frank
  2026, Educational and Psychological Measurement, title: "Recovering Accuracy From Miscalibrated Item
  Banks: Scoring Error Is Fixable, Selection Error Is Not" - only the truncated abstract was
  retrievable). A 3-tier x 2-format lookup has nothing to capitalise on.
- For a single response per item, uncertainty about slip/guess integrates out to their prior means
  (the likelihood is linear in them), so conservative tier means are the Bayes-correct choice.
- Our simulation: mislabelling 45% of items by one tier costs 0.5 points of accuracy (0.938 -> 0.933).

### 4.5 Recommended cold-start recipe (offline, at authoring time; nothing here runs at demo time)
1. Format gives guess: 4-option MCQ 0.25 (5-option 0.20), auto-graded constructed response 0.05.
2. Tier (E / M / H relative to "can solve a standard course-exam problem on this skill") gives slip
   and a guess adjustment (table in section 6.3).
3. Assign tiers by LLM PAIRWISE comparison inside each skill: write 3 anchor items per skill by hand
   (one per tier); for every new item ask "which is harder for a typical second-year student, A or
   B?" against each anchor, temperature 0, both orders, 3 prompts; majority vote places the item.
   Store tier, tier_source = "llm_pairwise_v1", and the votes. Authors spot-check 20%.
4. Shift one tier up when in doubt for H vs M (LLMs underestimate difficulty).
5. Key check: the item must be answered correctly by the LLM solver with the stored key, and each
   distractor must be rejected with a reason; otherwise drop the item (a wrong key behaves like
   slip = 1 and poisons the posterior).
6. Online: Beta-Binomial shrinkage per item. slip_j = (20 * slip_tier + wrong answers by students whose
   final p on the skill >= 0.9) / (20 + n such students); guess_j analogously from students with
   p <= 0.1. Switch on only when n >= 30 (Linacre: +-1 logit). Run it in the persona simulation to
   show it converge; at demo scale the real effect is nil.
   Runner-up: Elo with U(n) = 1 / (1 + 0.05 n) (Pelanek) - use it in the practice engine if that
   engine keeps a scalar difficulty; it needs about 100 students per item.

---------------------------------------------------------------------------------------------------

## 5. How much shorter are adaptive tests than fixed tests?

| Source | Finding |
|---|---|
| Weiss (1982), Applied Psychological Measurement 6:473-492, doi 10.1177/014662168200600408 | Live-testing data "showed adaptive tests requiring half the number of items as that of conventional tests to achieve equal levels of reliability, and almost one-third the number to achieve equal levels of validity". https://conservancy.umn.edu/items/a3dbe49a-446e-4557-9f5a-1c8c7c8d171e |
| Kreiter, Ferguson, Gruppen (1999), Academic Medicine 74(10) (PubMed abstract) | "average test length could be shortened by almost half with measurement precision approximately equal to that of the full 200-item paper-and-pencil test". |
| Ma et al. (2025), Behavior Research Methods, ROAR-CAT (randomised, 485 students) | "to achieve reliability of 0.9, CAT improved test efficiency by 40%: 75 CAT items produced the same standard error of measurement as 125 items in a random order". |
| Segall (1996) | Multidimensional vs unidimensional CAT: about one-third fewer items. |
| Spoto et al. (2018), Frontiers in Psychology 9:1101 (abstract) | KST-style adaptive questionnaire: "reducing the number of items asked by 40%". |
| Matayoshi et al. (2021) | Learned stopping rule on top of ALEKS: -26% questions. |
| Frans et al. (2022) | Empirical prior vs standard normal prior: shorter CAT in 68% of cases, median -20%; longer in 3%. |
| Lin, Brown, Williams (2023), Educ Psychol Meas (abstract) - caveat | "at shorter test lengths CAT had no notable advantage compared with optimal static tests". |
| Our simulation (section 7) | 6 adaptive items = 10 static; 8 = 14; 10 = 19-20 (accuracy); by Brier score 10 adaptive = about 15 static. So 35-50% fewer items. |

Honest framing for the report: about half, when the bank is adequate; less for very short tests
against a well-designed static form; in our setting most of the gain is ROUTING (which skills to
ask about), not difficulty tuning.

---------------------------------------------------------------------------------------------------

## 6. THE RECOMMENDED ALGORITHM

### 6.1 Model
Skills S (about 25). Prerequisite edges u -> v with strength w_uv in (0, 1] (default 0.9; 1.0 only for
definitional prerequisites). Knowledge state m in {0,1}^S.

Prior (conjunctive Bayesian network):
  P(m_v = 1 | parents) = pi_v * prod over parents u with m_u = 0 of (1 - w_uv)
  pi_v = 0.50 if a course covering v was completed, 0.12 if not yet taken, 0.30 if unknown.

Evidence factors (each is one row in the evidence log with source, timestamp, skill):
  grade g in a course covering v:      odds(m_v) *= LR_grade(g) ^ (share * decay)
  self-rating r (1-5, "compared with your classmates"): odds(m_v) *= LR_self(r) ^ cred
  assessed response on item j of skill v: multiply by P(outcome | m_v)

Response model, outcomes (correct, wrong, idk):
  P(. | mastered)     = [ (1-u1)(1-slip_j), (1-u1) slip_j,      u1 ]
  P(. | not mastered) = [ (1-u0) guess_j,   (1-u0)(1-guess_j),  u0 ]

Posterior: log P(m | evidence) = log prior(m) + sum of the factors above. It is a product, so it is
order independent and can be rebuilt from the log at any time (admin edit, reset, new KB version).

### 6.2 Pseudocode

```
PRECOMPUTE(KB)                                   # at startup and after any admin edit of skills/edges
  components = connected components of the skill graph (cross-cluster edges may be dropped)
  for each component C:
     enumerate m in {0,1}^C in topological order, pruning
        - any state violating a hard edge (w = 1)
        - any state with more than 2 violated soft edges
     B_C[state, skill] = m_skill
     F_C[state, v]     = prod_{u in pa(v), m_u = 0} (1 - w_uv)
     if n_states(C) > 200,000: lower the violation cap to 1, then 0; then split C at its weakest edges

POSTERIOR(student)                               # pure function of KB + evidence log
  for each component C:
     logP = sum_v [ B*log(pi_v F_v) + (1-B)*log(1 - pi_v F_v) ]
          + B @ ( grade_logLR + cred * self_logLR )
          + sum over logged responses (j, r): B_s*log P(r|mastered) + (1-B_s)*log P(r|not mastered)
     P = exp(logP - max) / sum
     p[C]   = P @ B                              # marginals
     co     = B.T @ (P[:,None] * B)              # P(M_t = 1, M_s = 1)
     c1[t,s] = co[t,s] / p[s]                    # P(M_t = 1 | M_s = 1)
     c0[t,s] = (p[t] - co[t,s]) / (1 - p[s])     # P(M_t = 1 | M_s = 0)

GAIN(item j on skill s)                          # expected weighted marginal-entropy reduction, bits
  for r in (correct, wrong, idk):
     Pr[r] = p[s]*L1[j][r] + (1 - p[s])*L0[j][r]
     q[r]  = p[s]*L1[j][r] / Pr[r]
  gain = sum over skills t in the component of
            w[t] * ( h(p[t]) - sum_r Pr[r] * h( c1[t,s]*q[r] + c0[t,s]*(1 - q[r]) ) )

DIAGNOSTIC(student, goal weights w, seed)
  n = 0; cred = 1.0; profile = "std"; t0 = now
  loop:
     POSTERIOR(student)
     eligible = items not seen by this student in 90 days, skill used < 2 times in this session,
                cluster quota not exceeded
     g = GAIN over eligible items
     if n >= N_MAX or elapsed >= T_SOFT:                                   stop("budget")
     if n >= N_MIN and no skill with w >= 0.5 has LO < p < HI:             stop("classified")
     if n >= N_MIN and max(g) < EPS:                                       stop("no informative item")
     cand = the TOPK items by g (ties by item id) with g >= TOL * max(g)
     j = cand[ PRNG(hash(student_id, session_no, n, seed)) mod len(cand) ]
     r = ask(j)             # correct / wrong / "I don't know"; time-out = idk
     append (j, r, seconds) to the evidence log
     if self_rating(skill of j) >= 4 and r != correct: cred = cred / 2      # claim contradicted
     if wrong answers >= 2 and idk answers == 0: profile = "guesser"        # (u1, u0) = (0.01, 0.05)
     n += 1
  return for every skill: p, label, evidence list; frontier; unresolved skills; stop reason
```

Labels:
- Proficient (verified): p >= HI and at least one assessed response on the skill or a correct response
  on a descendant.
- Presumed proficient (unverified): p >= HI from grades/self-report only. Not re-taught, but a 2-item
  checkpoint is scheduled. (With the default tables only a single-skill course with grade 10 plus a
  self-rating of 5 reaches this.)
- Not yet: p <= LO.
- Uncertain: otherwise -> "verify first" checkpoint in week 1 (ALEKS-style fast track).
- Frontier (KST outer fringe): not-yet/uncertain skills whose prerequisites are all proficient =
  what the plan should start with.

### 6.3 Default parameters

| Parameter | Default | Basis |
|---|---|---|
| N_MIN / N_MAX | 6 / 14 | Frans 2022 (minimum length protects against bad priors); ALEKS converges by about Q10; our curve flattens after 10-12 |
| T_SOFT / hard time | 13 min / 15 min | brief; in simulation mean 9.8 min, P95 13.9 |
| HI / LO | 0.85 / 0.20 | ALEKS uses 0.8 / 0.2; 0.85 makes one MCQ insufficient and cut false mastery 2.3% -> 2.0% |
| EPS | 0.03 bits | about one tenth of an MCQ's information |
| TOPK / TOL | 3 / 0.90 | randomesque, Kingsbury and Zara via Georgiadou 2007 |
| max items per skill / cluster share | 2 / 50% | content balance |
| u1, u0 (IDK given mastered / not) | 0.03, 0.30 -> LR 0.10 | ALEKS: IDK about 2-3% inside the state, 20-80% outside; ALEKS IDK update is 10x the wrong-answer update |
| "guesser" profile | 0.01, 0.05 | switch after 2 wrong and 0 IDK |
| slip by tier E / M / H | 0.10 / 0.20 / 0.35 | ALEKS implied careless error about 0.195; in-state correct rate 0.74-0.84 |
| guess, 4-option MCQ, E / M / H | 0.40 / 0.25 / 0.20 | 1/k plus partial knowledge on easy items |
| guess, constructed response, E / M / H | 0.15 / 0.05 / 0.03 | ALEKS implied lucky guess about 0.023 |
| pi (course done / not taken / unknown) | 0.50 / 0.12 / 0.30 | neutral; to be re-fitted on personas |
| Edge strength w | 0.9 (1.0 for definitional) | soft edges cost nothing in accuracy and survive a wrong admin edit |
| Grade LR (10-point scale: 10, 9, 8, 7, 6, 5, 4, F) | 4.0, 3.0, 2.0, 1.3, 0.8, 0.5, 0.33, 0.15 | correlation about 0.5-0.6 -> median-split LR about 2.1-2.4 |
| share exponent when one grade covers several skills | 0.8 | a course grade is diluted evidence for each skill |
| decay of positive grade evidence | exponent 0.5^(years since course / 2) | Custers 2010: two-thirds to three-fourths retained after 1 year, slightly below 50% a year later |
| Self-rating LR (1..5) | 0.4, 0.7, 1.0, 1.25, 1.5 | Zell and Krizan r = .29 -> LR 1.46; Feigenspan rho .40-.54 -> 1.7-2.1; capped low on the upside |
| Self-report credibility | halve after each contradicted high claim | our simulation, overclaimers |
| Online calibration prior strength / activation | 20 pseudo-responses / n >= 30 | Linacre 1994 |

Median-split likelihood ratio implied by a correlation rho (our computation, LR = P/(1-P) with
P = 0.5 + arcsin(rho)/pi): rho .19 -> 1.28; .29 -> 1.46; .40 -> 1.71; .54 -> 2.14; .60 -> 2.39.

### 6.4 Engineering properties
- Size: 4 clusters of 9/6/5/5 skills -> 236/55/32/31 states with soft edges (29/11/10/7 hard).
  0.9 ms per question step in Python/numpy. One joint component over 25 skills with hard in-cluster
  and soft cross-cluster edges: 22,294 states, about 2 ms per step. All-soft joint: 558,720 states,
  177 ms per step, about 220 MB - avoid; keep clusters as components.
- No LLM in the loop: items, keys, tiers and explanations are seed data; grading is key match /
  numeric tolerance / normalised exact match / expected program output. The chat layer only wraps the
  item card and afterwards verbalises the result from the structured output.
- Determinism: same KB version + evidence log + seed -> bitwise-identical item sequence and posterior
  (verified in the prototype).
- Admin edits: change a grade or score -> append/replace the log row -> POSTERIOR; change skills or
  edges -> PRECOMPUTE (milliseconds) -> POSTERIOR. Reset -> truncate the log.
- Multi-skill items (optional): treat "all required skills mastered" as the indicator; the
  likelihood becomes a vector over states; everything else is unchanged.
- Hand-off to knowledge tracing: p_s is the prior for whatever tracer the Adapt loop uses (BKT p(L0),
  or theta = logit(p)); later quiz responses are appended to the same log, with older rows
  down-weighted (exponent 0.5^(age / half-life)) so recent evidence dominates.

---------------------------------------------------------------------------------------------------

## 7. Validation protocol with simulated students, and what our prototype achieved

### 7.1 Protocol
Generator (must be RICHER than the estimator, otherwise the study is circular):
- continuous proficiency per skill = general ability + cluster ability + noise - depth penalty;
- "taught" depends on how far the student is in each cluster; 5-35% self-study outside courses;
- 30% chance that a taught skill has decayed since the course (grades then overstate);
- prerequisites enforced with 8% violations in-cluster and 30% across clusters (the DAG is "wrong");
  the default estimator uses per-cluster components and ignores the cross-cluster edges entirely;
- partial knowledge: near-masters guess +0.15, marginal masters slip +0.12;
- item parameters = tier value + noise (sd 0.07 slip, 0.05 guess), 15% of items mis-tiered;
- IDK propensity per student in {0.1, 0.4, 0.7}; 20% overclaimers (+1.2 on a 5-point self-rating),
  plus a Dunning-Kruger shift (+0.6) for low performers; grades = 7 + 1.3 z + N(0, 1.4) on a 10 scale.
Personas: beginner, intermediate, strong, uneven, overclaimer, guesser (never IDK), cautious IDK user,
under-confident master; plus the edge cases of the brief (backlogs = F grades, near cut-offs).
Baselines: prior only; best static form of equal length (greedy on training students); random items;
adaptive without priors; adaptive without the DAG.
Sample: >= 2000 students per condition (50,000 skill decisions -> +-0.3 points).

Metrics and pass thresholds (targets for the team's own harness):

| Metric | Good | Basis |
|---|---|---|
| Skill-level AUROC (all / initially-uncertain skills) | >= 0.95 / >= 0.90 | ALEKS reports 0.86-0.89 against noisy single responses; ours is against ground truth |
| Accuracy at p >= 0.5 (all / initially-uncertain) | >= 0.92 / >= 0.85 | ALEKS 0.80-0.81; prototype 0.939 / 0.870 |
| Precision of "Proficient" | >= 0.90 | ALEKS in-state correct rate 0.74-0.84 (includes slips) |
| False-mastery rate (share of all skill decisions) | <= 2% | this is the error that makes the plan skip needed content |
| True mastery inside "Not yet" | <= 5% (<= 12% for strong students) | redundant content |
| Skills left uncertain | <= 8% average, <= 16% strong persona | ALEKS 11-17% after 29 questions |
| Expected calibration error | <= 0.03 | |
| Items / minutes | mean <= 10.5 / <= 11; P95 <= 14 / <= 15 | brief |
| Efficiency vs best static form | adaptive 10 items >= static 16 items | Weiss 1982 "half" |
| Value of priors | 6 items with priors >= 12 items without | |
| Test-retest (two seeds, same student) | label agreement >= 0.85; score r >= 0.95 | ALEKS PPL r = .958 |
| Determinism | identical output for identical inputs | hard gate |
| Robustness | accuracy drop <= 1 point for 6 wrong edges of 25, or 45% mis-tiered items | |
| Overclaimers | Proficient precision >= 0.80 | |

### 7.2 Results of the prototype (2000 students x 25 skills unless stated)

Main table (HI = 0.80 except the FINAL row):

| Condition | items | min | AUROC | acc | uncertain | Prof. precision | false mastery | missed mastery | acc on initially-uncertain |
|---|---|---|---|---|---|---|---|---|---|
| No prior, no test | 0 | 0 | .725 | .773 | 16.0% | - | 0% | 14.8% | .563 |
| Prior only (grades + self-ratings + DAG) | 0 | 0 | .919 | .861 | 27.6% | .828 | 1.8% | 1.9% | .631 |
| Adaptive, HI .80 | 9.6 | 9.8 | .968 | .938 | 4.7% | .888 | 2.3% | 2.3% | .870 |
| Adaptive, HI .85 | 10.0 | 10.2 | .969 | .938 | 5.7% | .901 | 2.0% | 2.2% | .871 |
| FINAL: HI .85 + credibility + IDK profile + self LR cap 1.5 + soft edges | 9.5 | 9.8 | .967 | .939 | 4.8% | .922 | 1.5% | 2.9% | .870 |
| Adaptive without priors | 8.6 | 9.2 | .897 | .886 | 4.1% | .907 | 1.3% | 7.7% | .757 |
| Adaptive without DAG propagation | 10.9 | 10.7 | .938 | .908 | 14.8% | .822 | 3.4% | 1.7% | .804 |
| Adaptive, MCQ-only bank | 11.8 | 7.2 | .962 | .926 | 8.5% | .881 | 2.3% | 2.2% | .841 |
| Adaptive, no IDK button | 8.8 | 11.8 | .959 | .922 | 6.7% | .842 | 3.4% | 2.2% | .834 |
| Adaptive, select by bits per minute | 11.2 | 8.2 | .965 | .931 | 6.3% | .874 | 2.5% | 2.2% | .851 |
| Adaptive, strict top-1 | 9.6 | 9.7 | .968 | .938 | 4.7% | .886 | 2.4% | 2.3% | .873 |
| Estimator DAG wrong (3 edges dropped, 3 spurious) | 9.6 | 9.8 | .961 | .935 | 4.9% | .878 | 2.6% | 2.3% | .866 |
| 45% of items mis-tiered | 9.7 | 9.8 | .966 | .933 | 4.7% | .868 | 2.8% | 2.2% | .858 |

Stop reasons (adaptive, HI .80): classified 56%, time 30%, item cap 11%, no informative item 2.5%.
Joint 25-skill posterior with cross-cluster edges (200 students): accuracy .941 vs .936 for the same
students with per-cluster components - a small gain.

Equal-length comparison (accuracy / Brier / uncertain):

| Items | Adaptive | Optimised static form | Random items |
|---|---|---|---|
| 4 | .899 / .0738 / 15.5% | - | - |
| 6 | .914 / .0658 / 11.7% | .902 / .0704 / 19.6% | - |
| 8 | .924 / .0597 / 8.9% | .908 / .0664 / 17.6% | .884 / .0820 / 22.6% |
| 10 | .932 / .0545 / 7.0% | .915 / .0616 / 15.7% | - |
| 12 | .938 / .0510 / 5.6% | .921 / .0579 / 14.7% | .892 / .0768 / 20.4% |
| 14 | .941 / .0481 / 4.7% | .925 / .0557 / 13.3% | - |
| 20 | - | .934 / .0500 / 10.7% | - |

Without priors, 12 items: static .890, adaptive .895, random .830. With priors, 4 adaptive items
already reach .899. So the priors are worth about 8 items here.

Convergence of the variable-length test (items: accuracy / uncertain): 0: .861 / 27.6%; 2: .882 / 20.5%;
4: .899 / 15.5%; 6: .914 / 11.7%; 8: .924 / 8.6%; 10: .932 / 6.4%; 12: .936 / 5.2%; 14: .938 / 4.7%.

Entropy budget: sum of marginal entropies 11.3 bits at the prior -> 6.2 bits after the test; 5.1 bits
removed in 9.6 items (0.53 bits per item). With no prior the same DAG has 17.1 bits (25 without DAG).

Personas (FINAL configuration, 666 students each):

| Persona | items | min | acc | uncertain | Prof. precision | false mastery | note |
|---|---|---|---|---|---|---|---|
| Beginner | 7.4 | 7.0 | .987 | 1.3% | .81 | 0.5% | finishes early |
| Intermediate | 9.9 | 10.3 | .948 | 2.0% | .896 | 1.7% | |
| Strong | 11.8 | 13.1 | .879 | 15.8% | .948 | 2.5% | 12% of "Not yet" are actually mastered; with 18 items / 17 min: acc .897, uncertain 9.3% |
| Overclaimer, no credibility rule | 10.7 | 10.0 | .941 | 6.2% | .708 | 3.1% | ECE .058 |
| Overclaimer, with credibility rule | 8.8 | 8.6 | .960 | 2.5% | .818 | 1.6% | ECE .019 |
| Guesser (never IDK), base | 9.4 | 12.4 | .912 | 10.6% | .823 | 3.7% | |
| Guesser, with IDK-profile switch | 8.9 | 11.8 | .920 | 8.0% | .852 | 2.9% | still the weakest group |
| Under-confident master (IDK on 25% of known items) | 10.3 | 8.3 | .920 | 3.8% | .915 | 1.4% | missed mastery 5.3% (4.0% if LR(IDK) = 0.2) |

Test-retest (1000 students, two seeds): label agreement 0.884; correlation of "skills mastered" 0.952
(0.959 at HI .80); SEM 1.2 skills of 25 (4.8 points; ALEKS PPL reports 4.94).
Determinism: identical JSON output and bitwise-identical posterior for identical seeds.

Reading the results:
1. The DAG is what makes 10 items enough: without propagation 15% of skills stay uncertain.
2. Priors matter more than the test for overall accuracy and are worth about 8 items, but only tested
   evidence fixes the 28% of skills the prior cannot decide (accuracy there .63 -> .87).
3. Adaptive vs static: 35-50% fewer items; the gap closes with length.
4. The method is robust to a moderately wrong DAG and to mis-tiered items; it is NOT robust to
   systematic guessing or overclaiming without the two small adaptation rules.
5. Strong students are the hard case inside 15 minutes: too many skills to verify.

---------------------------------------------------------------------------------------------------

## 8. Priors and "I don't know": evidence and handling

Self-declared skills:
- Zell and Krizan (2014), Perspectives on Psychological Science 9(2):111-125: across 22 meta-analyses
  the mean correlation between ability self-evaluations and objective performance is M = .29
  (SD = .11, range .09 to .63); stronger for domain-specific self-evaluations and objective, familiar,
  low-complexity tasks. https://journals.sagepub.com/doi/10.1177/1745691613518075
- Feigenspan, Kastner, Liebig, Apel, Hanenberg (2012), ICPC 2012, "Measuring Programming Experience"
  (128 students): Spearman with number of correct program-comprehension answers: self-estimated
  programming experience .539 (n = 70), experience compared with classmates .403, object-oriented
  experience .354, years programming .359; number of courses with programming .135 (n.s.), years
  enrolled -.058. Stepwise model (classmates + logic programming) explains 24.1% of variance.
  https://www.se.cs.uni-saarland.de/publications/docs/ICPC2012.pdf
- Design consequences: ask self-ratings per skill group as "compared with your classmates" (the
  best-performing phrasing), map to LR 0.4-1.5, never let them certify, and discount them when the
  student fails what they claimed.

Grades:
- Treat as stronger but decaying evidence. Custers (2010), Adv Health Sci Educ 15(1):109-128:
  "approximately two-third to three-fourth of knowledge will be retained after one year, with a
  further decrease to slightly below fifty percent in the next year".
  https://link.springer.com/article/10.1007/s10459-008-9101-y
- A grade says "completed the course"; only an assessed response (direct or on a descendant) can
  produce the "verified" label.

Do priors shorten tests?
- Frans et al. (2022): yes, median 20% shorter in 68% of cases; a precise biased prior is the risk;
  mitigation = minimum length or a less precise prior.
- Heller and Repitsch (2012): KST assessment efficiency and accuracy are sensitive to prior quality.
- Our simulation: about 8 items' worth.

"I don't know":
- ALEKS evidence above: IDK is a much cleaner signal than a wrong answer and speeds up the test.
- Counter-evidence from penalty-based "don't know" scoring: Cecilio-Fernandes et al. (2017), BMC
  Medical Education 17:192 (298 students): person reliability 0.80 / 0.82 under number-right vs
  0.73 / 0.77 under formula scoring; formula scoring "produced around three times more dysfunctional
  items"; willingness to guess differs between students (risk aversion is construct-irrelevant).
  https://pmc.ncbi.nlm.nih.gov/articles/PMC5679154
- Our handling: IDK is a first-class third outcome with LR 0.10, no score penalty, clear UI copy
  ("guessing makes your plan worse; 'I don't know' is free and saves you time"); students who never
  use it are switched to a guessing profile; a "Not yet" skill can be tested out with 2 correct
  answers later, which bounds the cost for risk-averse students.
- Simulation: removing the IDK button lowers Proficient precision .89 -> .84 and adds 2 minutes.

---------------------------------------------------------------------------------------------------

## 9. Runner-ups and why they lost

1. Per-domain Rasch/Elo CAT (4-5 thetas, maximum-information selection, Elo updates): needs a common
   difficulty scale that cold start cannot supply (LLM/expert judgements only rank at rho 0.3-0.7);
   one theta per domain cannot express uneven profiles or prerequisite logic; outputs a number, not
   the mastery map; Pelanek himself excludes prerequisite-structured domains. Keep Elo for practice.
2. Fixed 12-item form scored by the same Bayesian engine: simplest, and only 1.7 points less accurate
   at 12 items, but leaves 15% of skills uncertain (vs 5.6%), wastes a beginner's time, and gives the
   judges nothing "adaptive" to see. Use it as the fallback mode and as the regression baseline.
3. General Bayesian network via pgmpy: same model, more latency, more surface area.
4. MIRT-MCAT: calibration data requirement; 25 dimensions.
5. Neural CAT (EduCAT family): training data, PyTorch, non-determinism.
6. POKS (item-to-item): needs response data to learn the structure.

---------------------------------------------------------------------------------------------------

## 10. Risks and open questions
- All performance numbers are synthetic. Real students guess, cheat, and tire differently.
- The skill DAG is authored by the team; granularity (25 skills vs 100-300 modules) and edge quality
  drive everything. Robust to a few wrong edges in simulation, untested for systematic errors.
- LLM-generated items with wrong keys or ambiguous stems act like slip = 1; item QA is the real
  bottleneck, not the algorithm.
- Strong students cannot be fully verified in 15 minutes (16% uncertain; 12% of their "Not yet"
  labels are wrong). Offer "5 more questions" or rely on week-1 checkpoints and test-out.
- IDK behaviour varies with stakes (ALEKS 0.6 vs 0.8 ceilings); risk-averse masters are under-placed
  (missed mastery 5% vs 3%).
- Grade scales and grade inflation differ by department; the grade LR table needs a sanity pass
  against the personas.
- Tiny bank (4 items per skill): retakes will repeat items; item exposure matters if judges retake.
- If a judge injects a course with no items, the new skill can only get a prior, never "verified".
- Binary mastery hides levels; "Advanced" is only a flag (a tier-H success).
- Decay exponents for grades were not exercised in the simulation.
- Whether every LiteLLM-routed model exposes logprobs is unknown; the tiering recipe avoids them.

---------------------------------------------------------------------------------------------------

## 11. Tools and licences (licence text opened on 2026-11-12)

| Tool | Use | Licence (operative words) | URL |
|---|---|---|---|
| NumPy | the whole engine | BSD 3-Clause; "Copyright (c) 2005-2026, NumPy Developers. All rights reserved. Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met" | https://raw.githubusercontent.com/numpy/numpy/main/LICENSE.txt |
| NetworkX (optional) | DAG checks, topological order | "NetworkX is distributed with the 3-clause BSD license." | https://raw.githubusercontent.com/networkx/networkx/main/LICENSE.txt |
| catsim (optional, offline) | IRT-CAT baselines | "BSD 3-Clause License / Copyright (c) 2025, Douglas De Rizzo Meneghetti". CHANGED: older releases were LGPL-3.0 per third-party indexes; README now says Python 3.11-3.14 | https://raw.githubusercontent.com/douglasrizzo/catsim/master/LICENSE |
| pgmpy (not needed) | general BN inference | "The MIT License (MIT) / Copyright (c) 2013 - present, pgmpy" | https://raw.githubusercontent.com/pgmpy/pgmpy/dev/LICENSE |
| pyBKT (other track) | knowledge tracing | "MIT License / Copyright (c) 2021 Computational Approaches to Human Learning (CAHL) Research" | https://raw.githubusercontent.com/CAHLR/pyBKT/master/LICENSE |
| py-irt (avoid in image) | offline IRT fitting; pulls Pyro/PyTorch | "MIT License / Copyright (c) 2019 John Lalor ... and Pedro Rodriguez" | https://raw.githubusercontent.com/nd-ball/py-irt/master/LICENSE |
| adaptivetesting (optional, offline) | Bayesian CAT reference implementation (Engicht, Bee, Koch 2026, Behavior Research Methods) | "Mozilla Public License Version 2.0" | https://raw.githubusercontent.com/condecon/adaptivetesting/main/LICENSE |
| EduCAT (avoid) | neural CAT | repository page shows "MIT license" (LICENSE file itself not opened: 404 on main branch) | https://github.com/bigdata-ustc/EduCAT |
| R kst 0.5-6 (2026-10-04), pks 0.8-0 (2026-09-16) (offline only) | KST structures, BLIM fitting | "GPL-2 | GPL-3" (CRAN) - keep out of the shipped image | https://cran.r-project.org/web/packages/kst/index.html ; https://cran.r-project.org/web/packages/pks/index.html |

---------------------------------------------------------------------------------------------------

## 12. Effort (4-6 students)
- Engine (states, posterior, gain, stop, labels) from the prototype: 2 person-days + 1 for tests.
- Evidence log + priors tables + admin hooks: 1.5 days.
- Item tiering pipeline (anchors, pairwise prompts, key check): 2 days + authoring time.
- Diagnostic UI inside chat (item card, IDK, progress, result map with evidence): 2-3 days.
- Simulation harness wired to the team's real skill graph and personas, CI gate: 2 days.

## 13. Sources not opened or only partly verified (lower confidence)
- Almond and Mislevy (1999) journal version; Desmarais and Pu (2005) abstract; Babcock and Weiss
  (2012) numeric SE thresholds; Fan et al. (2012); Wise and Kong (2005) on rapid guessing;
  Mislevy, Sheehan, Wingersky (1993) on collateral information; Kibble and Johnson (2011) full text;
  Xiao et al. (2026) full abstract; Falmagne and Doignon (2011) Remark 13.4.5; Stat-Knowlab full text.
