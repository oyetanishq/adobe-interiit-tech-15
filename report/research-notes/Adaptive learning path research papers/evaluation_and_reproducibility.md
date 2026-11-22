# Evaluation metrics and reproducibility for LLM-generated learning roadmaps

**Scope.** (1) How generated learning paths are evaluated, and (2) how to make LLM output in a structured pipeline reproducible and grounded. Written 2026-11-20.

**Read this first: depth of these notes is lower than planned.** 29 papers were read in full by seven parallel reader passes working from the complete PDF text. Each reader wrote a dense note (roughly 1,300 to 1,900 words per paper) and sent back a short digest. The dense notes were stored in a temporary working directory that became unavailable before they could be copied here, and the reader sessions could not be resumed. This file is therefore built from the digests (key formulas, headline numbers, corrections, verbatim-versus-reconstructed labels), plus passages I read myself. Consequences:
- Per-paper coverage is digest-level. Protocol detail, full result tables and section-by-section validity notes are mostly missing. Where a detail is not stated below, it was not retained; it should not be assumed absent from the paper.
- Section, table and equation references are given only where the digest carried them.
- Four formulas were checked by me directly against the LaTeX in arXiv's HTML rendering: CSEAL E_P, Decorte RP@K, KST-Bench outer fringe / Jaccard / F1, and the ALCE recall condition. All other formulas rest on the reader's own check.
- Re-reading is needed before any formula below is quoted in a final report as exact, except those four.

**Read status of every paper used**

| Paper | Status |
|---|---|
| CSEAL (arXiv:1905.12470); SRC (2306.04234); GEHRL (DOI 10.1145/3583780.3614897); UniER (2605.16750) | FULL TEXT READ (reader pass); digest retained |
| GenMentor (2501.15749); PersonaPath (2609.18861); KST-Bench (2611.13667); MALPP (2601.17346) | FULL TEXT READ (reader pass); digest retained |
| Decorte et al. (2307.10778); Clavié and Soulié (2307.03539); WorkRB (2611.03525); ESCO-PrereqSkill (2507.18479); Reliable-Prereq-LPR (2611.09345) | FULL TEXT READ (reader pass); digest retained |
| ALCE (2305.14627); RAGAS (2309.15217); FActScore (2305.14251) | FULL TEXT READ (reader pass); digest retained |
| Atil et al. (2408.04667); Ouyang et al. (2308.02828); Song et al. (2407.10457); Coqueret et al. (2607.24372) | FULL TEXT READ (reader pass); digest retained |
| Tam et al. (2408.02442); Willard and Louf (2307.09702); G-Eval (2303.16634); Zheng et al. (2306.05685); Tamba (2606.26185) | FULL TEXT READ (reader pass); digest retained |
| Rating Roulette (2510.27106); Reliability without Validity (2606.19544); Yuan et al. (2506.09501); Blackwell et al. (2410.03492) | FULL TEXT READ (reader pass); digest retained |
| AIS (2112.12870); JSONSchemaBench (2501.10868); Raj et al. (2308.09138); SkillSpan (2204.12811); GraphMASAL (2511.11035) | PARTIAL: full text obtained, selected sections read by me |
| Doroudi, Aleven, Brunskill 2019 (IJAIED); Robust Evaluation Matrix 2017; R-VGAE (2004.10610); NLP-CIC at PRELEARN (2011.03760) | ABSTRACT ONLY (Doroudi: publisher site refused automated retrieval) |
| DLPR | NOT READ. Known only second-hand through UniER |

**Corrections to the assignment brief.** DLPR appears to be a KDD 2024 paper ("Item-Difficulty-Aware Learning Path Recommendation: From a Real Walking Perspective"), not AAAI 2024; this comes from an aggregator listing and is unconfirmed. SRC names its metric E_T, not E_p. The RAGAS paper defines three metrics only; context precision and context recall are not in it. Atil et al. never mention system fingerprints and do not report the seed value.

## How do learning-path recommendation papers evaluate paths, and what are the validity criticisms of simulator-based evaluation?

### Takeaway
Classical learning-path papers score a path almost entirely by a normalised simulated learning gain, E_p = (E_end - E_start)/(E_sup - E_start), computed by the same simulator that trained the policy. None of the four papers read validates that number against real learners, and method rankings change when the simulator or protocol changes, so E_p cannot be the headline metric for this system.

### Cited Findings

**CSEAL** (Liu et al.; KDD 2019 per the brief, not confirmed from the PDF; 9 pages, no appendix)
- Metric: E_P = (E_e - E_s)/(E_sup - E_s), where E_s is the score on an exam before the path, E_e the score after, and E_sup the full score; the paper's worked example is E_s = 80, E_e = 90, E_sup = 100. Checked by me against the LaTeX. — [CSEAL](https://arxiv.org/abs/1905.12470)
- All three scores are "obtained by the simulators"; the composition of the exam is not specified, and the reported table is an average with n not stated. — [CSEAL](https://arxiv.org/abs/1905.12470)
- Two simulators: KSS is rule-based, using a three-parameter IRT response model P(theta) = c + (1 - c)/(1 + e^(-Da(theta - b))) with D = 1.7; KES is a DKT model trained on Junyi. — [CSEAL](https://arxiv.org/abs/1905.12470)
- Path length 20: on KSS, CSEAL scores 0.3469 against 0.2728 for the strongest baseline (CN-Random); on KES, 0.4058 against 0.2579 (KNN). — [CSEAL Table 3](https://arxiv.org/abs/1905.12470)
- The same simulator trains the policy and scores it. No seeds or confidence intervals are reported. — [CSEAL](https://arxiv.org/abs/1905.12470)
- The only human check in this group: 6 experts rated 100 cases for logicality on a 1 to 5 scale. No rubric or agreement statistic is given and results appear only as box plots. The authors state that logicality "is not equal to the promotion". — [CSEAL](https://arxiv.org/abs/1905.12470)
- Not measured anywhere in the paper: target-concept coverage, diversity, steps to mastery (length is fixed), variance across seeds, any real-learner outcome. — [CSEAL §5](https://arxiv.org/abs/1905.12470)

**SRC** (Chen et al.; AAAI 2023 per the brief; 9 pages, no appendix)
- Same form under a different name: E_T = (E_e - E_b)/(E_sup - E_b). How targets are aggregated and the value of E_sup are not stated. — [SRC](https://arxiv.org/abs/2306.04234)
- Simulators are DKT and CoKT, each used both as the training reward and as the evaluator. No held-out students, no seeds; a "p<0.001" claim names no test. — [SRC](https://arxiv.org/abs/2306.04234)
- Simulator dependence: on ASSIST09 at length 20, SRC scores 0.5567 under DKT (rule-based baseline 0.4233) but 0.2340 under CoKT (DQN 0.1253). On Junyi under CoKT, E_T is negative even for SRC. — [SRC](https://arxiv.org/abs/2306.04234)
- The "industrial" dataset (159 students; Random -0.82, SRC 0.99 under DKT) is still simulated; online results are described as "being collected". — [SRC](https://arxiv.org/abs/2306.04234)
- Not measured: prerequisite or logical consistency, coverage of targets, diversity, path efficiency, seed variance, human or real-learner judgement. — [SRC Experiment](https://arxiv.org/abs/2306.04234)

**GEHRL** (Li et al.; CIKM 2023, pp. 1318-1327; 10 pages; all formulas reconstructed from prose)
- E_P = (E_end - E_start)/(E_sup - E_start), with E_sup equal to the number of learning goals and a binary test per goal. — [GEHRL](https://doi.org/10.1145/3583780.3614897)
- Simulators are CSEAL's KSS with modified rules and DKT-based KES on Junyi and ASSISTments2015. The reported number is the "converge reward", that is, the training reward itself. Three seeds (1, 5, 10) with no dispersion reported. — [GEHRL](https://doi.org/10.1145/3583780.3614897)
- At 20 steps: KSS 0.8808 against CSEAL 0.6833; KES-Junyi 0.6622 against 0.3942; KES-ASSIST15 0.8826 against RLTutor 0.8713. — [GEHRL](https://doi.org/10.1145/3583780.3614897)
- The authors acknowledge unstable, high-variance DKT rewards. No human validation. — [GEHRL](https://doi.org/10.1145/3583780.3614897)

**UniER** (Cheng et al., 2026; 18 pages with appendices)
- Replaces E_p with Weighted Cognitive Gain: WCG(T | w) = sum over concepts c of w_c * (M_KT^(c)(H followed by Sim(T)) - M_KT^(c)(H)), the weighted change in a knowledge-tracing model's mastery estimate after simulating path T on history H. It is not normalised. — [UniER Eq. 7](https://arxiv.org/abs/2605.16750)
- Two weightings define two tasks: Target Goal Achievement with w_c = 1/|C_target|, and Global Proficiency Promotion with w_c = 1/|C_unmastered|. Both are reported at 10 steps. — [UniER](https://arxiv.org/abs/2605.16750)
- Averages reported: PKSD 0.311, RLTutor 0.259, CSEAL 0.210, GEHRL 0.182, DLPR 0.179, SRC 0.011. SRC, strong in its own paper, is near zero here. — [UniER Table 1](https://arxiv.org/abs/2605.16750)
- The knowledge-tracing model that does the scoring is never named; no seeds, split or n are given. The reader found the Avg column inconsistent with displayed cells (GEHRL computes to 0.090, reported 0.182). — [UniER Table 1](https://arxiv.org/abs/2605.16750)
- The authors call simulator gain a "correlational" proxy and the protocol offline-only, and write that "most datasets are passively collected for Knowledge Tracing (KT), lacking the exploratory, multi-step sequential decisions required to fully validate path-level recommendation quality". — [UniER limitations](https://arxiv.org/abs/2605.16750)
- UniER describes DLPR only architecturally and says nothing about DLPR's own evaluation. — [UniER](https://arxiv.org/abs/2605.16750)

**Doroudi, Aleven and Brunskill 2019** (ABSTRACT ONLY)
- The review of RL for instructional sequencing reports that "over half of the studies found that RL-induced policies significantly outperform baselines", that RL "has been most successful in cases where it has been constrained with ideas and theories from cognitive psychology and the learning sciences", and that it has been useful to run "more robust offline analyses that do not rely heavily on the assumptions of one particular model". — [Doroudi et al. abstract](https://link.springer.com/article/10.1007/s40593-019-00187-x)

### Inferences
- E_p measures what the simulator believes, not what a person learned. With the simulator also serving as the training environment, a policy can score well by exploiting that simulator's quirks.
- The SRC and UniER numbers show rankings are not stable across evaluators. Any simulator-based claim should be reported under at least two independent simulators.
- For this system the E_p form is still useful, but as a real-user metric: normalised gain between a pre-test and a post-test on the target skills. It is not computable offline today without training a knowledge-tracing model on unrelated exercise logs.
- UniER's goal-weighted variant maps well onto a career goal: weight gain by the skills the target role requires rather than by all skills.

### Gaps
- No paper found that validates E_p or WCG against measured human learning gains.
- Doroudi et al. and the Robust Evaluation Matrix paper could not be read in full; the critique above rests on one abstract.
- DLPR was not read. No diversity, coverage or prerequisite-consistency metric appears in any of the four papers read.

## How do LLM-era papers evaluate generated learning paths, curricula or study plans, and what benchmarks exist?

### Takeaway
Four evaluation styles appear: LLM-judge Likert rubrics with weak human validation (GenMentor), rule-and-simulator pass criteria (PersonaPath), comparison with a formally derived reference set (KST-Bench), and rule-based sequence statistics (MALPP). No benchmark for software-engineering career roadmaps was found. The most design-relevant result is from KST-Bench: giving the model the prerequisite relation explicitly lifts exact-set accuracy from about 62% to about 96%.

### Cited Findings

**GenMentor** (Wang et al.; WWW '25 per the PDF header; closest system to ours)
- Skill-gap step: scored by recall = |pred ∩ ref|/|ref| and precision = |pred ∩ ref|/|pred| over required skills (reconstructed; no formula is printed). The matching is done by an LLM, and the reference skill lists are themselves GPT-4o-extracted. — [GenMentor](https://arxiv.org/abs/2501.15749)
- Path quality: GPT-4o assigns 1 to 5 Likert scores for progression and engagement, plus a goal-alignment score. The judge prompts are not in the paper. — [GenMentor](https://arxiv.org/abs/2501.15749)
- Headline with a GPT-4o backbone: recall / precision / alignment 0.67 / 0.63 / 4.28 against 0.48 / 0.39 / 3.51 for a chain-of-thought prompt baseline; path scores 4.56 / 4.71 against 4.38 / 4.63. An ablation beats the full system on precision (0.67 against 0.63). — [GenMentor](https://arxiv.org/abs/2501.15749)
- Judge validation: Pearson r of 0.38 to 0.52 against two Python experts on 20 items. No inter-rater statistic. — [GenMentor](https://arxiv.org/abs/2501.15749)
- Human evidence: pairwise preference counts of 22/30, 17/30 and 24/30 from 5 people; a questionnaire with n = 20 and means of 4.0 to 4.6. — [GenMentor](https://arxiv.org/abs/2501.15749)
- Generation ran at temperature 0.7 with no seeds, and there is no learning-gain measurement. The reader could not reconcile the printed p-values with n = 20. — [GenMentor](https://arxiv.org/abs/2501.15749)
- Data: resumes from Kaggle paired with LinkedIn job postings, the closest existing pairing to our use case. — [GenMentor](https://arxiv.org/abs/2501.15749)

**PersonaPath** (Liu et al., 2026; benchmark)
- 2,000 learner personas over a hierarchical graph of 347 textbooks, 1,751 units and 4,092 concepts across 77 subjects. — [PersonaPath abstract](https://arxiv.org/abs/2609.18861)
- Pass_final = I(Validity) * I(Adaptivity) * I(Efficiency): a path passes only if all three indicators hold. Cognitive gap = (1/n) * sum over steps of |M_t[u] - D(a_t)|, the distance between learner mastery and item difficulty. Both verbatim; the validity and efficiency rules were reconstructed from prose. — [PersonaPath](https://arxiv.org/abs/2609.18861)
- All metrics are rule- or simulator-based with no LLM judge. Temperature 0.1, no seed, single run, no variance reported. — [PersonaPath](https://arxiv.org/abs/2609.18861)
- Best final pass rate is 29.5% (basic education) and 14.6% (higher education), both DeepSeek-V3.1; best adaptivity 44.7%. — [PersonaPath Table 4](https://arxiv.org/abs/2609.18861)
- Benchmark validation: kappa = 0.93 on a subset of unreported size and precision 99.5%; 100 personas rated 4.11 to 4.68 with ICC 0.74 to 0.85. — [PersonaPath](https://arxiv.org/abs/2609.18861)
- Weaknesses found by the reader: explicit prerequisite edges exist only between textbooks (411 edges); thresholds for the cognitive gap, progress continuity and maximum length are promised in an appendix but never given; the prompts tell the model the scoring rule. — [PersonaPath](https://arxiv.org/abs/2609.18861)

**KST-Bench** (Steiner and Hochweber, 2026)
- Reference: from a task catalogue Q and a prerequisite relation, Knowledge Space Theory yields the admissible knowledge states. For a state K the correct next steps are the outer fringe K^O = {q in Q \ K : K ∪ {q} is an admissible state}. Checked by me against the LaTeX. — [KST-Bench Eq. 1](https://arxiv.org/abs/2611.13667)
- Metrics: exact-set accuracy is the share of responses whose recommended set P equals the reference T; F1(P, T) = 2|P ∩ T|/(|P| + |T|); Jaccard J(P, T) = |P ∩ T|/|P ∪ T|. — [KST-Bench Eq. 2-5](https://arxiv.org/abs/2611.13667)
- 2,400 responses from six models over four mathematics domains, four prompt conditions and two catalogue orders. Exact-set accuracy: 61.3% with descriptions only, 62.8% when the model reconstructs prerequisites itself, 96.3% with the prerequisite relation supplied, 98.2% with the full knowledge space. The gain from supplying prerequisites is +33.5 points (interval 22.7 to 44.7). — [KST-Bench](https://arxiv.org/abs/2611.13667)
- Stability: across 1,200 model-condition-state pairs, the two catalogue orders gave identical recommendation sets in 85.25% of pairs, with mean pairwise Jaccard 92.5%. The two orders are seeded permutations of the catalogue, not repeats of an identical prompt. — [KST-Bench](https://arxiv.org/abs/2611.13667)
- Temperature was left at provider defaults; no seed or snapshot ID is given. — [KST-Bench](https://arxiv.org/abs/2611.13667)
- The authors state the scores "do not establish learning benefit or the necessity of using an LLM for selection". — [KST-Bench](https://arxiv.org/abs/2611.13667)

**MALPP** (Xu et al., 2026)
- Knowledge sequence consistency for path j: KSC_j = (1/|P_j|) * sum for i = 1..|P_j|-1 of I(K_{j,i} < K_{j,i+1}), with 0.5 for single-item paths. Cognitive-load mismatch: CLMR = (1/N) * sum of |CL_student - CL_path| / CL_student. — [MALPP](https://arxiv.org/abs/2601.17346)
- MALPP reaches KSC 61.94% and CLMR 32.07%; a single LLM 50.99% and 57.61%; random 48.35% and 53.81%. — [MALPP](https://arxiv.org/abs/2601.17346)
- No statistical tests despite "significantly" in the abstract; the number of paths, temperature, seeds and repeats are not reported. The reader notes that dividing by |P_j| caps KSC below 1 and ties it to path length, and that both metrics mirror instructions in the planner's own prompt. — [MALPP](https://arxiv.org/abs/2601.17346)

**GraphMASAL** (Zeng et al., 2025; PARTIAL, sections read by me)
- Three path metrics: PathSim (Jaccard on standalone concept sets, plus node overlap, edge overlap and normalised Levenshtein distance on sequences), Coverage (proportion of the learner's weak concepts covered) and Total Cost (unique concepts to learn). — [GraphMASAL §4.2.3, Algorithm 3](https://arxiv.org/abs/2511.11035)
- The reference is "not an external gold standard from human experts, but rather the output of our own MSMS planner running with complete metadata access". — [GraphMASAL §4.2.1](https://arxiv.org/abs/2511.11035)
- 15 simulated profiles, every configuration repeated with 5 random seeds, mean with 95% CI. Human check: 50 pairs rated by three physics educators on a 5-point scale, with Pearson correlations reported as moderate to strong. — [GraphMASAL §4.2](https://arxiv.org/abs/2511.11035)

### Inferences
- GenMentor's evaluation is circular at two points: an LLM extracts the reference skills and an LLM matches predictions to them. Its judge agrees only weakly with experts (r of 0.38 to 0.52 on 20 items). Its rubric dimensions are reusable; its evidence standard is not.
- KST-Bench is the strongest template for this system. It needs only a prerequisite DAG, gives a non-LLM reference, and doubles as a stability test by permuting input order.
- Its 62% to 96% jump is direct support for keeping prerequisite structure in the knowledge base and deterministic code, with the LLM confined to labelling.
- Its 85.25% figure shows input ordering alone changes answers in roughly one case in seven. Inputs to our pipeline should be canonically sorted before any LLM call.
- Rule-based metrics that restate the generator's prompt (MALPP, PersonaPath) are easy to game and should not be reported alone.

### Gaps
- No benchmark dataset for learning-path or roadmap generation targeted at software-engineering roles was found.
- No LLM-era paper read measures learning gain with real learners.
- Rubric wording and judge prompts for GenMentor are not published in the paper.

## How should the skill-gap and required-skills step be scored against a taxonomy such as ESCO or O*NET?

### Takeaway
Skill-to-taxonomy matching is evaluated as ranking against ESCO labels with R-Precision@K and MRR. Best 2023 systems reach only about RP@5 of 55 to 61, and 2026 work shows binary gold labels mislead, so the step should be scored with set precision/recall plus RP@K against the occupation's listed skills, and audited with graded relevance.

### Cited Findings

**Decorte et al. 2023**
- RP@K = (1/N) * sum over n of [1/min(K, R_n)] * sum for k = 1..K of Rel(n, k), where N is the number of test sentences, R_n the number of gold labels for sentence n, and Rel(n, k) is 1 if the k-th ranked label is gold. Checked by me against the LaTeX. — [Decorte et al. Eq. 1](https://arxiv.org/abs/2307.10778)
- Computed at sentence level with binary gold labels over ESCO v1.1.0 (13,826 skills). Only MRR and RP@5 are reported; MRR is named without a formula. — [Decorte et al.](https://arxiv.org/abs/2307.10778)
- Best model, MRR / RP@5: TECH 52.85 / 54.62, HOUSE 42.75 / 45.74, TECHWOLF 52.55 / 54.57. Distant-supervision baseline: 32.50 / 32.12, 29.59 / 30.57, 28.44 / 29.27. — [Decorte et al. Table 1](https://arxiv.org/abs/2307.10778)
- Test sets are "hundreds" of sentences from an earlier paper; sizes, annotators and agreement are not given here, TECHWOLF is proprietary, and there are no confidence intervals. — [Decorte et al.](https://arxiv.org/abs/2307.10778)
- By its formula RP@K equals recall@K whenever R_n is at most K, so it does not penalise irrelevant items in the list. — [Decorte et al. Eq. 1](https://arxiv.org/abs/2307.10778)

**Clavié and Soulié 2023**
- Pipeline: GPT-3.5 writes 40 synthetic sentences for each of 13,890 skills; per-label classifiers and embedding similarity propose candidates; an LLM re-ranks to a top 10 from a closed list with a "no label" option. — [Clavié and Soulié](https://arxiv.org/abs/2307.03539)
- Best (GPT-4), MRR / RP@1 / RP@5 / RP@10: House 0.495 / 40.70 / 53.34 / 61.02; Tech 0.537 / 46.52 / 61.50 / 68.94. Prior best RP@10 was 38.69 and 39.19. — [Clavié and Soulié](https://arxiv.org/abs/2307.03539)
- Framing the re-ranking prompt as mock Python clearly helps GPT-3.5 (RP@10 38.68 to 51.44 and 43.24 to 59.75) and is mixed for GPT-4. — [Clavié and Soulié](https://arxiv.org/abs/2307.03539)
- Not reported: test-set sizes, agreement, temperature, seeds, run-to-run variance, cost. — [Clavié and Soulié](https://arxiv.org/abs/2307.03539)

**WorkRB 2026** (Veys, Gasco, Decorte)
- Replaces binary gold with graded relevance from a cascade of four yes/no gates: wrong domain gives 0; activity not mentioned gives 1; wrong granularity gives 2; then 3 or 4 depending on whether the candidate could replace a gold label. — [WorkRB](https://arxiv.org/abs/2611.03525)
- Scored by nDCG@100. The formula is not printed in the paper; the reader reconstructed it as the usual exponential-gain form, sum of (2^g - 1)/log2(i + 1), normalised. — [WorkRB](https://arxiv.org/abs/2611.03525)
- Judge validation on 280 test and 224 validation pairs, re-annotated blind by a frontier model and by one human. Agreement with the frontier model / the human: quadratic weighted kappa 0.73 / 0.69; within one grade 93% / 90%; exact 51% / 59%. The cascade outperforms one-shot grading (kappa 0.686 against 0.618 and 0.631). — [WorkRB](https://arxiv.org/abs/2611.03525)
- Why binary evaluation misleads: over the top 12 systems, Kendall tau between graded and binary rankings is 0.06. The winner's ranking window holds 9 grade-0 items; BM25's holds 79. — [WorkRB](https://arxiv.org/abs/2611.03525)

**SkillSpan** (PARTIAL, sections read by me)
- 391 job postings, 14.5K sentences, over 12.5K annotated spans. Agreement on 101 posts by three annotators: Fleiss' kappa 0.70 to 0.75 at token and span level. Systems are scored by span-F1 over five seeds. — [SkillSpan](https://arxiv.org/abs/2204.12811)

### Inferences
- "Required skills for goal X" can be scored offline today: treat the O*NET or ESCO occupation profile as the gold set and report set precision, recall and F1, plus RP@K if the pipeline ranks skills.
- Gold occupation profiles are incomplete in the same way WorkRB shows sentence labels are. A sensible audit is to grade a sample of "false positives" with the four-gate cascade before counting them as errors.
- RP@K alone rewards padding the list. Pair it with precision.
- SkillSpan-style span-F1 matters only if the pipeline mines raw job-posting text.
- Canonicalising every skill to a taxonomy ID before comparison turns the fuzzy matching problem (which GenMentor delegates to an LLM) into exact set arithmetic.

### Gaps
- None of these papers evaluates occupation-to-skill generation; all evaluate sentence-to-skill linking. Transfer to our step is an inference.
- No paper reports run-to-run variance of LLM-based skill matching.
- O*NET-specific evaluation work was not found in this search.

## How should prerequisite-ordering correctness be measured?

### Takeaway
No paper read offers a validated ordering-correctness metric for LLM-generated roadmaps. The usable pieces are a violation set defined against a reference prerequisite graph, KST-Bench's reference-set comparison, and edit-distance-style sequence similarity; embedding similarity, used by the one ESCO prerequisite benchmark, cannot establish direction and should not be used.

### Cited Findings

**Reliable-Prereq-LPR** (Hafiz et al., 2026)
- Violation set at step t for a recommended resource r: U_t(r) = {(p, c, q) : c in C(r), p is a prerequisite of c, p not in K_t}, where C(r) are the concepts of r, K_t the concepts already known and q the confidence of the edge. — [Reliable-Prereq-LPR](https://arxiv.org/abs/2611.09345)
- Hybrid constraint semantics: edges with confidence q of at least 0.84 are hard masks; edges with 0.45 <= q < 0.84 add a penalty phi_t equal to the sum of their confidences. — [Reliable-Prereq-LPR](https://arxiv.org/abs/2611.09345)
- Path-level metrics are named (goal coverage, termination success, violation rate, redundancy, path efficiency) but not defined in the paper. — [Reliable-Prereq-LPR](https://arxiv.org/abs/2611.09345)
- On a frozen holdout of 541 courses and 37,747 transitions, a plain XGBoost ranker reaches MRR 0.9048 against 0.7707 for the proposed prerequisite-aware graph model. — [Reliable-Prereq-LPR](https://arxiv.org/abs/2611.09345)
- Path rollouts were realised on only 12 of 60 courses. Goal coverage: 0.5999 for a concept-continuity heuristic whose one-step MRR is 0.0530, 0.5254 for random, 0.2838 for the graph model. Violation rate is 0.0000 everywhere because masking enforces it by construction. — [Reliable-Prereq-LPR](https://arxiv.org/abs/2611.09345)
- The stated conclusion is that next-step accuracy, prerequisite-structure reliability and long-horizon path quality are "complementary rather than interchangeable". — [Reliable-Prereq-LPR abstract](https://arxiv.org/abs/2611.09345)

**ESCO-PrereqSkill** (Le and Abel, 2025)
- Ground truth is "the inverse of isEssentialSkillFor", ESCO's essential-skill relation, not a relation named prerequisite. 3,196 skills; the number of edges is not reported. — [ESCO-PrereqSkill](https://arxiv.org/abs/2507.18479)
- Metrics: cosine similarity of sentence embeddings of the predicted and reference lists, each concatenated into one string; and BERTScore, with recall R = (1/|P|) * sum over i of max over j of p_i^T p̂_j. — [ESCO-PrereqSkill](https://arxiv.org/abs/2507.18479)
- All 13 models land in a narrow band: BERTScore F1 0.8111 to 0.8347, embedding similarity 0.6049 to 0.7140. — [ESCO-PrereqSkill](https://arxiv.org/abs/2507.18479)
- An announced exact-match and error analysis never appears. There is no edge-level precision/recall/F1, no baseline, no temperature, seeds or variance. — [ESCO-PrereqSkill](https://arxiv.org/abs/2507.18479)

**Related (ABSTRACT ONLY)**
- Prerequisite-relation learning is conventionally scored as pair classification with accuracy and F1: R-VGAE reports gains "in terms of prerequisite relation prediction accuracy and F1 score", and the PRELEARN shared-task winner reports average F1 of 0.887 in-domain and 0.690 cross-domain. — [R-VGAE abstract](https://arxiv.org/abs/2004.10610); [NLP-CIC at PRELEARN abstract](https://arxiv.org/abs/2011.03760)

### Inferences
- Embedding similarity is undirected: "A before B" and "B before A" score the same. The narrow 0.81 to 0.83 band across 13 very different models suggests the metric barely discriminates.
- "Essential skill for" is not "must be learned before". Using ESCO's relation as a prerequisite graph needs expert review of a sample.
- A violation rate of zero is uninformative when the generator masks violations itself. Report it against a reference graph the generator did not use, or it only confirms the code works.
- A weak one-step ranker beating a strong one on goal coverage shows path-level and step-level quality must be measured separately.
- Recommended for this system, as standard statistics rather than metrics taken from a paper read here: violation rate = violated reference edges / reference edges with both endpoints in the roadmap; Kendall tau between the roadmap order and a reference topological order; edge precision/recall/F1 if the pipeline predicts edges.

### Gaps
- No paper found that uses Kendall tau, Spearman or graph edit distance to score a generated learning order against a reference; these remain proposals.
- No validated prerequisite graph for software-engineering skills was identified by this search.
- LectureBank-style prerequisite datasets were not read.

## How can grounding and citation faithfulness ("this topic is justified by this source") be measured?

### Takeaway
ALCE's statement-level citation recall and precision transfer directly: a roadmap topic's justification is the statement, the cited O*NET/ESCO entries are the citations. The automatic verifiers are only moderately validated (kappa 0.70 for recall, 0.53 for precision on 100 examples), so a deterministic ID-existence check should come first and the entailment check must be validated on a human-labelled sample.

### Cited Findings

**ALCE** (Gao, Yen, Yu, Chen, 2023; venue not stated in the PDF)
- Citation recall, per statement s_i with citation set C_i: 1 if and only if C_i is non-empty and phi(concat(C_i), s_i) = 1, where phi is an NLI model that returns 1 when the premise entails the hypothesis. The condition was checked by me against the LaTeX. — [ALCE](https://arxiv.org/abs/2305.14627)
- Citation precision, per citation c_{i,j}: the citation is "irrelevant" if and only if phi(c_{i,j}, s_i) = 0 and phi(concat(C_i without c_{i,j}), s_i) = 1. Precision is 1 if the statement has recall 1 and the citation is not irrelevant. — [ALCE](https://arxiv.org/abs/2305.14627)
- phi is the TRUE model (a T5-11B NLI model); cited passages are joined with a newline. — [ALCE](https://arxiv.org/abs/2305.14627)
- On ELI5, citation recall / precision: ChatGPT 51.1 / 50.0, GPT-4 44.0 / 50.1. The widely quoted "lack complete citation support 50% of the time" is a statement-averaged recall, not a share of responses. — [ALCE](https://arxiv.org/abs/2305.14627)
- Human check of the automatic metrics on 100 examples: Cohen's kappa 0.698 for recall and 0.525 for precision; accuracy 85.1% and 77.6%. The number of annotators per item could not be verified. — [ALCE](https://arxiv.org/abs/2305.14627)

**RAGAS** (Es et al.; EACL 2024 System Demonstrations, pp. 150-158)
- The paper defines exactly three metrics. Faithfulness F = |V|/|S|, where S is the set of statements extracted from the answer and V those verified as supported by the context. Answer relevance AR = (1/n) * sum of sim(q, q_i), the embedding similarity between the question and n questions generated back from the answer. Context relevance CR = sentences extracted as relevant / total sentences in the context. — [RAGAS](https://arxiv.org/abs/2309.15217)
- Context precision, context recall and answer correctness are absent from the paper. — [RAGAS](https://arxiv.org/abs/2309.15217)
- Judge is gpt-3.5-turbo-16k with ada-002 embeddings. WikiEval has 50 pages and two annotators. Pairwise accuracy against humans: 0.95 for faithfulness, 0.78 for answer relevance, 0.70 for context relevance. — [RAGAS](https://arxiv.org/abs/2309.15217)
- No limitations section; per-statement verdicts are never validated; temperature and seed are not reported. — [RAGAS](https://arxiv.org/abs/2309.15217)

**FActScore** (Min et al., 2023; venue not stated in the PDF)
- f(y) = (1/|A_y|) * sum over atomic facts a in A_y of I[a is supported by knowledge source C]; FActScore(M) = expectation over prompts of f(M_x), given that M responds. — [FActScore](https://arxiv.org/abs/2305.14251)
- Human-annotated scores: InstructGPT 42.5, ChatGPT 58.3, PerplexityAI 71.5, over 183 entities at $4 per generation with 91% agreement. — [FActScore](https://arxiv.org/abs/2305.14251)
- The "under 2% error" claim for automatic estimation holds only when the best estimator is chosen per subject; fact-level F1 of the estimators is only 53 to 88. — [FActScore](https://arxiv.org/abs/2305.14251)
- Citations appear on 36.0% of supported and 37.6% of unsupported sentences: the presence of a citation does not signal support. — [FActScore](https://arxiv.org/abs/2305.14251)

**AIS** (Rashkin et al.; PARTIAL, definition and annotation sections read by me)
- Definition 2: a pair (s, t) of a standalone proposition and a time is Attributable to Identified Sources iff the system provides parts P of a corpus K along with s, and "a generic hearer will, with a chosen level of confidence, affirm the following statement: 'According to P, s'". — [AIS §3.1](https://arxiv.org/abs/2112.12870)
- The paper states the corpus K "could be a knowledge graph, with P as parts of the underlying knowledge graph". — [AIS §3.1](https://arxiv.org/abs/2112.12870)
- Annotation is two-stage (interpretable on its own, then attributable) and all-or-nothing: "if even one span within the model output is not AIS, then the whole output is not AIS". Agreement is reported as Krippendorff's alpha, pairwise agreement and F1 against consensus. — [AIS §4.1, §5.5.1](https://arxiv.org/abs/2112.12870)

### Inferences
- Three layers, cheapest first. (1) Does every cited ID resolve to a real entry in the pinned O*NET/ESCO release? Pure lookup, fully deterministic. (2) Does the cited entry support the claim "topic T is needed for goal G"? Needs an NLI or LLM verifier. (3) Is every citation necessary? ALCE precision.
- FActScore's 36.0% against 37.6% finding is the reason layer 1 is not enough: a citation being present says nothing about support.
- Because the pipeline can write each justification as one short template sentence, statement extraction (the fragile step in RAGAS and FActScore) can be skipped.
- ALCE's kappa of 0.53 for precision means automatic precision should be reported with a human-audited sample, not alone.
- Grounding measures consistency with the source, not correctness of the source or pedagogical value. AIS says so explicitly.

### Gaps
- No grounding metric specific to education or to skill taxonomies was found.
- AIS result tables and agreement values were not transcribed.
- Whether an NLI model trained on prose handles terse taxonomy entries well is untested in anything read.

## What do papers show about LLM non-determinism at temperature 0 and with fixed seeds, and which mitigations are supported?

### Takeaway
Hosted models are not repeatable at temperature 0 with a seed: across 10 runs raw-string agreement can be as low as 16% while parsed-answer agreement stays near 80%, and as of late 2026 some vendors no longer accept a temperature setting at all. Reproducibility therefore has to be engineered around the model (pinned snapshot, cached outputs, canonical IDs, deterministic ordering code) and measured, not assumed.

### Cited Findings

**Atil et al.** (arXiv v5; published at Eval4NLP 2025, pp. 135-148, under a slightly different title)
- TAR@N is the percentage of test questions whose outputs are identical across all N runs, regardless of correctness. TARr@N compares raw output strings; TARa@N compares parsed answers. Prose definitions are verbatim; any indicator-style formula is a reconstruction. — [Atil et al.](https://arxiv.org/abs/2408.04667)
- Setup: 5 models, 8 tasks, zero-shot and few-shot, 10 runs each, temperature 0, top-p 1, seed "fixed" (value unreported). System fingerprint is never mentioned; providers and snapshots are unreported. — [Atil et al.](https://arxiv.org/abs/2408.04667)
- Accuracy varies by 5 to 15 points between runs; best-possible minus worst-possible accuracy reaches 72 points. — [Atil et al.](https://arxiv.org/abs/2408.04667)
- Few-shot mean TARa / TARr (reader's averages of Table 2): GPT-3.5 83.9 / 52.2; GPT-4o 81.0 / 16.7; Llama-3-8B 77.3 / 43.0; Llama-3-70B 75.8 / 22.8; Mixtral 48.8 / 16.1. — [Atil et al. Table 2](https://arxiv.org/abs/2408.04667)
- Offered cause, explicitly speculative: serving optimisations such as "continuous batching, chunk prefilling, or prefix caching", that is, "co-mingled data in input buffers". — [Atil et al. §8.1](https://arxiv.org/abs/2408.04667)
- Mitigations mentioned, all without numbers: top-p has "little effect on determinism"; Llama-3-8B run locally "without any optimizations" was deterministic; a fine-tuned GPT-3.5 "helps reduce instability". — [Atil et al. §3, §8.1](https://arxiv.org/abs/2408.04667)

**Ouyang et al.** (arXiv v2, Oct 2024; cited by others as ACM TOSEM, not stated in the PDF)
- 829 code-generation problems (CodeContests 165, APPS 500, HumanEval 164), 5 requests per prompt. — [Ouyang et al.](https://arxiv.org/abs/2308.02828)
- Share of problems where no two requests produce identical test output: 75.76% / 51.00% / 47.56% at temperature 1, falling to 43.64% / 27.40% / 18.29% at temperature 0. — [Ouyang et al.](https://arxiv.org/abs/2308.02828)
- Similarity measures: semantic (test pass rate, output equivalence rate), syntactic (LCS = len(lcs(s, t))/len(s), Levenshtein edit distance) and structural (AST similarity from a library). — [Ouyang et al.](https://arxiv.org/abs/2308.02828)
- Literature survey: 16 of 76 papers (21.1%) account for non-determinism. No seed, fingerprint or top-p experiments were run. — [Ouyang et al.](https://arxiv.org/abs/2308.02828)

**Song et al.** (NAACL 2025, pp. 4195-4206)
- Compares sampling at temperature 1.0 against a single greedy run; variance of repeated greedy runs is never measured. Statistics are the standard deviation of N run-level scores and best-minus-worst run. — [Song et al.](https://arxiv.org/abs/2407.10457)
- Most stable: MixEval and MMLU (std 0.18 to 0.70). Least stable: HumanEval (std 2.52 to 4.92, best-minus-worst 11.0 to 27.5). — [Song et al.](https://arxiv.org/abs/2407.10457)

**Coqueret et al. 2026** (journal data editors)
- Thesis: "data generated by an LLM should be treated as draws from a distribution, not as fixed measurements". Sources of variation listed: deliberate sampling, silent model updates, numerical rounding and expert routing inside the model. — [Coqueret et al. §1, abstract](https://arxiv.org/abs/2607.24372)
- Experiment on 20 July 2026: one fixed sentiment prompt on 100 firms, 200 runs per model. A hosted model whose temperature cannot be set: about 5% of downstream regression t-statistics cross the 90% threshold. A hosted model at temperature 0: 2 of 100 labels flip. A locally run open-weight model at temperature 0: identical in every run. — [Coqueret et al. §4](https://arxiv.org/abs/2607.24372)
- Reporting standard, Table 2 (8 items; only the first four were retained here): (1) model name, exact version or checkpoint, provider, access route and date queried, plus hardware and serving stack if local; (2) archived open weights or their hash; (3) training-data cutoff; (4) verbatim prompts, system messages and examples, machine-readable ("prompts are code"). — [Coqueret et al. Table 2](https://arxiv.org/abs/2607.24372)

**Yuan et al.** (NeurIPS 2025; locally hosted open-weight models only)
- Under greedy decoding, outputs change with GPU type, GPU count and batch size (12 configurations). For a reasoning model on a 30-question set, the standard deviation of accuracy across configurations is 9.15% and the mean per-example standard deviation of output length is about 9,190 tokens. — [Yuan et al.](https://arxiv.org/abs/2506.09501)
- FP32 is not bit-exact either (up to 30.08% of examples diverge). The proposed LayerCast (16-bit storage, 32-bit computation) matches FP32 with 34% less memory; latency is not reported. No API-served models were tested. — [Yuan et al.](https://arxiv.org/abs/2506.09501)

**Blackwell et al. 2024**
- At temperature 0 with seed 123, four of six models gave a standard deviation of 0.000 on the mean benchmark score; GPT-4o (0.005) and GPT-3.5 Turbo (0.007) did not. Determinism was judged on mean score, not on answer identity. — [Blackwell et al.](https://arxiv.org/abs/2410.03492)
- The same model on two hosts differed: 0.833 against 0.840, p = 0.013. — [Blackwell et al.](https://arxiv.org/abs/2410.03492)
- Prediction interval for a future mean of n' runs from n observed runs: x̄ ± t_{α/2, n-1} * s * sqrt(1/n + 1/n'), with n' = n. — [Blackwell et al. Eq. 3](https://arxiv.org/abs/2410.03492)

**Tam et al.** (EMNLP 2024 Industry Track)
- JSON mode against free text: Last Letter 1.78 against 56.7 and GSM8K 29.87 against 76.6 for GPT-3.5 Turbo. On classification the direction reverses (DDXPlus, Gemini: 84.92 against 41.6). — [Tam et al.](https://arxiv.org/abs/2408.02442)
- The collapse is a key-order effect: 100% of GPT-3.5 Turbo JSON-mode outputs put "answer" before "reason". With an enforced schema, GSM8K is 91.71 against 94.57 for natural language. — [Tam et al.](https://arxiv.org/abs/2408.02442)
- One model's GSM8K JSON output has 60.07% parse errors and regains 44.8 points after repair. Temperature and seeds are not reported. — [Tam et al.](https://arxiv.org/abs/2408.02442)

**Willard and Louf 2023**
- Guided generation masks the next-token distribution to the tokens allowed by a finite-state machine and then samples: the masked distribution is m(S_t) ⊙ alpha and the next token is drawn from Categorical of it. A precomputed index makes the per-token cost O(1) on average. — [Willard and Louf](https://arxiv.org/abs/2307.09702)
- The paper contains no accuracy or quality evaluation and makes no determinism claim; sampling remains random. Evidence is one runtime plot. — [Willard and Louf](https://arxiv.org/abs/2307.09702)

**JSONSchemaBench and Raj et al.** (PARTIAL, sections read by me)
- JSONSchemaBench reports constrained decoding "consistently improves the performance of downstream tasks up to 4%", contradicting Tam et al., and attributes the earlier result to prompting and schema design. It measures schema coverage and compliance, not run-to-run stability. — [JSONSchemaBench §1, §6](https://arxiv.org/abs/2501.10868)
- Semantic consistency over n outputs: Cons_sem(Y) = (1/n) * sum over i of S(y_i, Y_{-i}), with pairwise form S = (1/(n-1)) * sum over j != i of s(y_i, y_j). Exact string equality as s recovers lexical consistency. The authors find "consistency and accuracy are independent properties". — [Raj et al. Eq. 2-3](https://arxiv.org/abs/2308.09138)

**Tamba 2026** (single author; vendor claims below were not verified by the reader)
- In a safety-evaluation harness, a grader at provider-default settings flipped pass/fail on 4 of 7 borderline items over 20 runs; at temperature 0, 2 of 7 over 10 runs; with forced top-k = 1 on another model, 1 of 7. — [Tamba](https://arxiv.org/abs/2606.26185)
- The paper states that in October 2026 several current Claude models rejected the temperature parameter, that on 12 November 2026 all fifteen Anthropic models rejected it under API version 2026-10-21, and that several current OpenAI models pin temperature to 1. — [Tamba](https://arxiv.org/abs/2606.26185)

**Vendor documentation (NOT research; all retrieved 2026-11-20; no page shows a last-updated date)**
- OpenAI's seed recipe promises only "mostly deterministic outputs", says "Determinism is not guaranteed", and warns of "a small chance that responses differ even when request parameters and system_fingerprint match". The page is marked archived and names only two 2023 models. — [OpenAI Cookbook, seed parameter](https://developers.openai.com/cookbook/examples/reproducible_outputs_with_the_seed_parameter)
- Anthropic: "Even with temperature set to 0, the results will not be fully deterministic, and identical inputs might produce different outputs across API calls." — [Claude docs glossary](https://platform.claude.com/docs/en/about-claude/glossary)
- In the Messages API reference as fetched, the request-body parameter list showed no temperature, top_p, top_k or seed. This is one observation of a long page read through a fetch tool; it agrees with Tamba but should be re-checked for the exact model chosen. — [Claude API reference, Messages create](https://platform.claude.com/docs/en/api/messages/create)
- Structured outputs guarantee shape only. Anthropic: "Structured outputs guarantee schema-compliant responses through constrained decoding", with no numeric or string-length constraints supported. OpenAI: the application must still "validate any business rules that the schema does not express". Google: "Implement robust error handling for schema-compliant but semantically incorrect outputs." — [Claude docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs); [OpenAI docs](https://developers.openai.com/api/docs/guides/structured-outputs); [Gemini docs](https://aistudio.google.com/docs/structured-output)

### Inferences
- The Atil gap between raw and parsed agreement (GPT-4o: 16.7% against 81.0%) is the central design fact. The shorter and more canonical the model's output, the more stable it is. Asking the LLM for taxonomy IDs and labels rather than prose pushes the pipeline toward the parsed-answer regime.
- Even parsed agreement of about 80% is far from "same inputs give the same roadmap". The only mechanism that delivers exact repeatability with a hosted model is caching the output keyed by a hash of (model snapshot, prompt, inputs, knowledge-base version). None of the papers evaluates caching; it is an engineering inference.
- Temperature 0 and a seed help where available (Ouyang: roughly halves disagreement) but cannot be relied on, and per Tamba and the vendor page may not be available on the chosen model. The design must not depend on them.
- Ordering and time budgeting should be computed in code from the knowledge base. This is supported indirectly: KST-Bench shows the LLM's own ordering shifts with input order, and Tam shows field order inside JSON changes answers.
- If the LLM must reason before answering in JSON, put the reasoning field before the answer field in the schema.
- Schema-constrained output guarantees parseability, not content or stability. It still needs semantic validation against the knowledge base.
- A fully local open-weight model is the only setting where two papers observed identical repeats, and Yuan shows even that breaks when hardware or batch size changes.

### Gaps
- Items 5 to 8 of the Coqueret reporting standard were not retained.
- No paper read measures stability of a multi-step structured pipeline end to end, or the effect of caching, canonicalisation or majority voting on list-valued outputs.
- Prompt-sensitivity papers (other than Raj et al., partially) were identified in search but not read.
- The vendor observations are point-in-time and need re-checking at build time.

## How reliable are LLM judges for rubric scoring, and which agreement statistics should be reported?

### Takeaway
LLM judges agree with humans about as well as humans agree with each other on easy pairwise tasks, but headline agreement figures are inflated by excluding ties and not correcting for chance, and a judge can be highly self-consistent while biased. A rubric judge for roadmap quality should be reported with chance-corrected agreement against humans, human-human agreement as the ceiling, and its own test-retest reliability.

### Cited Findings

**Zheng et al.** (NeurIPS 2023 Datasets and Benchmarks per the PDF footer)
- Agreement is defined as the raw probability that two randomly chosen judges agree. Setup S1 includes ties and counts order-inconsistent judge verdicts as ties (chance 33%); setup S2 keeps non-tie votes only (chance 50%). — [Zheng et al.](https://arxiv.org/abs/2306.05685)
- MT-Bench first turn: GPT-4 against humans 66% (S1) and 85% (S2); human against human 63% and 81%. The well-known "over 80%" figure is S2 only, using 859 of 1,343 votes. — [Zheng et al.](https://arxiv.org/abs/2306.05685)
- Position consistency with the default prompt: GPT-4 65.0%, GPT-3.5 46.2%, Claude-v1 23.8%; few-shot examples lift GPT-4 to 77.5%. — [Zheng et al.](https://arxiv.org/abs/2306.05685)
- Verbosity ("repetitive list") attack failure rate: 91.3%, 91.3% and 8.7% across the three judges. Maths grading failures: 14 of 20 by default, 6 of 20 with chain-of-thought, 3 of 20 with a reference answer. Self-enhancement bias is inconclusive. — [Zheng et al.](https://arxiv.org/abs/2306.05685)
- MT-Bench has 80 questions, 58 expert annotators and about 3K votes. Not reported: kappa, alpha, ICC, rank correlations, confidence intervals, judge temperature. — [Zheng et al.](https://arxiv.org/abs/2306.05685)

**G-Eval** (Liu et al., 2023; venue not stated in the PDF)
- Score = sum for i = 1..n of p(s_i) * s_i: the rubric score is the probability-weighted mean over the possible scale values. — [G-Eval Eq. 1](https://arxiv.org/abs/2303.16634)
- For GPT-4 the probabilities were estimated by sampling 20 times at temperature 1. — [G-Eval](https://arxiv.org/abs/2303.16634)
- SummEval, GPT-4: average Spearman 0.514 and Kendall 0.418 with human ratings (coherence 0.582, consistency 0.507, fluency 0.455, relevance 0.547). Without probability weighting 0.502 / 0.446; without chain-of-thought 0.500 / 0.407. — [G-Eval](https://arxiv.org/abs/2303.16634)
- The bias toward LLM-written text is shown as a bar chart without numbers. No kappa, alpha or ICC and no run-to-run variance. — [G-Eval](https://arxiv.org/abs/2303.16634)

**Rating Roulette** (Haldar and Hockenmaier, 2025)
- Self-reliability is Krippendorff's alpha = 1 - D_o/D_e across 3 runs of the same judge, with nominal distance for binary labels and ordinal distance for rating scales. Acceptance bar 0.8. — [Rating Roulette Eq. 1-9](https://arxiv.org/abs/2510.27106)
- Alpha for three judges: 0.326 / 0.628 / 0.788 on a factual-consistency task and 0.265 / 0.507 / 0.563 on MT-Bench. Humans on MT-Bench: accuracy 0.827, alpha 0.478. — [Rating Roulette](https://arxiv.org/abs/2510.27106)
- Majority of 3 runs lifts balanced accuracy by 1.2 to 2.5 points. Runs used temperature 0.6; temperature 0 self-reliability was not measured, and neither kappa nor ICC is computed. — [Rating Roulette](https://arxiv.org/abs/2510.27106)

**Reliability without Validity** (Norman, Rivera, Hughes, 2026)
- kappa = (p_o - p_e)/(1 - p_e); "kappa deflation" is exact-match agreement minus kappa. On MT-Bench deflation is 33.8 to 41.3 points across 21 judges. The reader notes that exact match here is tie-excluded, so the gap is not chance correction alone. — [Reliability without Validity](https://arxiv.org/abs/2606.19544)
- Test-retest reliability (Krippendorff's alpha over 3 to 5 replicates at temperature 0) is 0.888 to 0.992 and never 1.0. Position bias |P(A wins) - 0.5| ranges 0.002 to 0.192; verbosity bias is below 0.011. — [Reliability without Validity](https://arxiv.org/abs/2606.19544)
- All benchmarks are pairwise; none is a rubric or Likert task. — [Reliability without Validity](https://arxiv.org/abs/2606.19544)
- Minimum Viable Validation Protocol, five items: (1) report Cohen's kappa or Krippendorff's alpha alongside any exact-match figure and treat it as the headline; (2) swap positions and report position bias; (3) measure test-retest over at least 3 independent runs at temperature 0 with caching disabled; (4) validate on at least 2 benchmarks spanning preference-style and correctness-style labels; (5) when test-retest exceeds 0.95, verify position bias is below 0.10, since "high stability with high bias is a failure mode, not a strength". — [Reliability without Validity §5.3](https://arxiv.org/abs/2606.19544)

**Also relevant**
- Tamba's grader flip counts (previous section) show a pass/fail judge is not repeatable at default settings and may not be even at temperature 0. — [Tamba](https://arxiv.org/abs/2606.26185)
- WorkRB validated its judge with quadratic weighted kappa (0.69 against one human) and found a cascade of binary questions more reliable than one-shot grading. — [WorkRB](https://arxiv.org/abs/2611.03525)

### Inferences
- Report three things for the roadmap judge: judge-human agreement, human-human agreement on the same items, and judge test-retest. Use quadratic weighted kappa or Krippendorff's ordinal alpha for a 1 to 5 rubric (ordinal scale), Cohen's kappa for pass/fail checks, and ICC if scores are averaged across raters. Raw agreement only alongside these.
- Human-human alpha of 0.478 on MT-Bench is a reminder that the human ceiling for subjective quality is low. A judge cannot be validated above it.
- Replace Likert dimensions with binary, checkable questions wherever possible ("does every module cite a resolvable source?"). WorkRB's cascade result and the reference-guided result in Zheng both point this way.
- Average the judge over at least 3 runs and record the spread. Do not use the judge to compare systems that differ by less than that spread.
- Do not use the same model family as generator and judge without checking; evidence on self-preference is inconclusive in Zheng and only charted in G-Eval.

### Gaps
- None of the judge papers read studies rubric (Likert) scoring of long structured artefacts such as a roadmap; the nearest evidence is pairwise or summary-level.
- ICC is not computed in any paper read; recommending it rests on general measurement practice.
- No published rubric for roadmap quality with demonstrated inter-rater reliability was found.

## Ranked shortlist: which papers are most useful for this system?

### Takeaway
The three to build on are KST-Bench (correctness against a formal reference, plus an order-perturbation stability test), Atil et al. (the agreement-across-runs metric that operationalises the reproducibility requirement) and ALCE (citation recall and precision for the grounding requirement). All three were read in full by a reader pass; the ranking itself rests on digests.

### Cited Findings
- **1. KST-Bench.** Gives a non-LLM reference derived from a prerequisite relation, three set metrics, a stability statistic from permuting input order (85.25% identical sets), and quantified evidence that supplying structure beats asking the model to infer it (62.8% to 96.3%). Its authors state plainly that it does not establish learning benefit. Limitation: mathematics domains, provider-default temperature. — [KST-Bench](https://arxiv.org/abs/2611.13667)
- **2. Atil et al.** TARr@N and TARa@N are simple, need no labels, and apply to any pipeline stage. The raw-versus-parsed gap justifies canonical short outputs. Limitation: closed APIs, speculative cause, seed value unreported. — [Atil et al.](https://arxiv.org/abs/2408.04667)
- **3. ALCE.** Statement-level citation recall and precision with a stated human validation (kappa 0.698 and 0.525 on 100 examples). Limitation: validated on prose question answering, not taxonomy entries. — [ALCE](https://arxiv.org/abs/2305.14627)
- **Next tier.** Reliability without Validity for its five-item judge validation protocol; Coqueret et al. for the reporting standard; Decorte et al. and WorkRB for scoring the skill step. — [Reliability without Validity](https://arxiv.org/abs/2606.19544); [Coqueret et al.](https://arxiv.org/abs/2607.24372); [WorkRB](https://arxiv.org/abs/2611.03525)
- **Closest system, weakest evidence.** GenMentor matches the task but its evaluation is LLM-referenced and LLM-judged, with judge-expert correlation of 0.38 to 0.52 on 20 items. Use its dimensions, not its protocol. — [GenMentor](https://arxiv.org/abs/2501.15749)

### Inferences
- The simulator-based learning-path papers (CSEAL and successors) rank low for this system despite being the canonical literature, because their metric cannot be computed without a learner simulator and has no validation against people.

### Gaps
- The ranking was made without the full reader notes. A second look at KST-Bench, Atil et al. and ALCE in full is advisable before they are cited as the basis of the design.

## Proposed metric suite for this system

### Takeaway
Thirteen metrics can be computed offline today from the pipeline's own outputs, a pinned knowledge base and a small expert-labelled sample; they cover reproducibility, skill-gap accuracy, ordering, grounding and judged quality. Whether the roadmap helps anyone learn can only be shown with real users, and nothing in the literature read substitutes for that.

### Cited Findings

**A. Computable offline today (no users needed)**

| # | Metric | Formula | Source | Data needed |
|---|---|---|---|---|
| A1 | Exact-repeat rate of the final roadmap | TARa@N = share of test inputs whose canonicalised roadmap is identical in all N runs (N = 10 in the source) | [Atil et al.](https://arxiv.org/abs/2408.04667) | Fixed set of (skills, goal) inputs; N cold-cache runs each |
| A2 | Raw-output repeat rate per LLM stage | TARr@N on raw strings, reported per stage | [Atil et al.](https://arxiv.org/abs/2408.04667) | Stage-level logs |
| A3 | Topic-set stability | Mean pairwise Jaccard J = \|A ∩ B\| / \|A ∪ B\| over runs | [KST-Bench](https://arxiv.org/abs/2611.13667) | Same runs as A1 |
| A4 | Order stability | Mean pairwise Kendall tau over topics common to two runs | Standard statistic; not from a paper read | Same runs as A1 |
| A5 | Input-order robustness | Share of inputs whose roadmap is unchanged when the user's skill list is permuted; plus Jaccard | [KST-Bench](https://arxiv.org/abs/2611.13667) | Seeded permutations of each input |
| A6 | Paraphrase consistency | Cons = (1/n) * sum_i (1/(n-1)) * sum_{j != i} s(y_i, y_j), with s = set equality or Jaccard on IDs | [Raj et al.](https://arxiv.org/abs/2308.09138) | Paraphrased goal statements |
| A7 | Required-skill accuracy | Precision = \|pred ∩ ref\| / \|pred\|; recall = \|pred ∩ ref\| / \|ref\|; F1; RP@K = (1/N) * sum_n [1/min(K, R_n)] * sum_{k<=K} Rel(n, k) if ranked | [GenMentor](https://arxiv.org/abs/2501.15749); [Decorte et al.](https://arxiv.org/abs/2307.10778) | O*NET/ESCO occupation-skill lists as reference; outputs as taxonomy IDs |
| A8 | Graded audit of "false positive" skills | Four-gate cascade giving grade 0 to 4; report share at grade 0 | [WorkRB](https://arxiv.org/abs/2611.03525) | Sample of unmatched skills; one expert or a validated judge |
| A9 | Prerequisite violation rate | Violations = {(p, c) : p prerequisite of c, c placed before p or p absent and not already known}; rate = violations / applicable reference edges | Violation set from [Reliable-Prereq-LPR](https://arxiv.org/abs/2611.09345); normalisation is ours | Reference prerequisite graph not used by the generator |
| A10 | Gap coverage and cost | Coverage = gap skills addressed / gap skills; cost = unique topics, or total hours against budget | [GraphMASAL](https://arxiv.org/abs/2511.11035) | Skill gap from A7 reference |
| A11 | Citation validity (deterministic) | Share of topics whose every cited ID resolves in the pinned taxonomy release | Engineering check; motivated by [FActScore](https://arxiv.org/abs/2305.14251) | Pinned O*NET/ESCO snapshot |
| A12 | Citation recall and precision | Recall: topic counts 1 iff citations non-empty and phi(concat(C_i), s_i) = 1. Precision: citation irrelevant iff phi(c, s_i) = 0 and the rest still entail s_i | [ALCE](https://arxiv.org/abs/2305.14627) | Entailment verifier; 100-item human-labelled sample to validate it |
| A13 | Rubric quality by LLM judge, with judge validation | Score per dimension averaged over at least 3 judge runs; report judge-human weighted kappa, human-human kappa, judge test-retest alpha | [Reliability without Validity](https://arxiv.org/abs/2606.19544); [Rating Roulette](https://arxiv.org/abs/2510.27106) | Two experts rating about 50 roadmaps |

- For any score reported from repeated runs, attach a prediction interval x̄ ± t_{α/2, n-1} * s * sqrt(2/n). — [Blackwell et al.](https://arxiv.org/abs/2410.03492)
- Record with every result: model name and exact snapshot, provider, date queried, verbatim prompts, and whether sampling parameters could be set. — [Coqueret et al. Table 2](https://arxiv.org/abs/2607.24372)

**B. Needs real users**

| # | Metric | Formula | Source | Data needed |
|---|---|---|---|---|
| B1 | Normalised learning gain | E_p = (E_end - E_start)/(E_sup - E_start) on real pre- and post-tests | [CSEAL](https://arxiv.org/abs/1905.12470) | Assessments on target skills, before and after |
| B2 | Goal-weighted gain | Sum over skills of w_c * (mastery after - mastery before), w_c = 1/\|target skills\| | [UniER](https://arxiv.org/abs/2605.16750) | As B1, per skill |
| B3 | Expert logicality rating | 1 to 5 rating by several experts, with agreement reported | [CSEAL](https://arxiv.org/abs/1905.12470) | Domain experts |
| B4 | Learner preference and perceived fit | Pairwise preference counts against a baseline; questionnaire means | [GenMentor](https://arxiv.org/abs/2501.15749) | Target-audience participants |
| B5 | Time-budget realism | Planned hours against actual hours per module | Not from a paper read | Usage logs |

### Inferences
- The reproducibility requirement is best stated as two numbers: A1 with the cache on (should be 100% by construction) and A1 with the cache off (the honest measure of model stability). Reporting only the first would be gaming the metric.
- A9 and A11 are trivially perfect if the generator enforces them. Report them against references the generator did not consume, or present them as conformance tests, not quality scores.
- A7 recall rewards long lists and A10 coverage rewards long roadmaps. Always show them next to precision and cost.
- A13 is the weakest offline metric. Until judge-human kappa on our own rubric is measured, its scores should be labelled provisional.
- Section A establishes that the roadmap is stable, consistent with authoritative sources and well ordered. It does not establish that following it produces learning. Only B1 or B2 can.

### Gaps
- No threshold for "stable enough" exists in the literature read, other than 0.8 for Krippendorff's alpha and 0.95 test-retest for judges. Targets for A1 to A6 must be set by the team.
- No reference prerequisite graph or validated quality rubric for software-engineering roadmaps was found; both must be built.
- B5 and the time-budget dimension generally have no supporting paper in this search.
