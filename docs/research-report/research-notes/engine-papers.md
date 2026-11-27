# Track: papers for the recommendation and adaptive-learning engine

Research date: 2026-11-17. Scope: the engine that diagnoses, recommends, sequences and adapts
(student model, diagnostic, planner, in-semester sequencing, replanning). Not grading, not chat.

## 0. The filter every paper had to pass

The PS and the doubt session put four hard constraints on this engine. A paper is only useful if
its method survives them, or if it is evidence for why a method does not.

| Constraint | Source |
|---|---|
| Personalisation, adaptivity and grading are **algorithmic, consistent, near-deterministic**; "grading the same thing ten times should not give ten different results" | Doubt session (consistency; mastery) |
| **Cold start**: no interaction logs, 50-100 synthetic personas, 20-30 skills | PS s.2.1, s.4, s.7 "Demonstrating adaptation" |
| Plans satisfy **all constraints**, say clearly when a request is impossible and offer the best valid option | PS s.2.3; rubric "Adaptation" |
| Recommend **only items in the KB**; weigh evidence by reliability; never re-assign mastered content | PS s.2.2, s.2.3; rubric "Personalisation" |

Consequence: deep KT, deep RL path recommenders and LLM-as-tracer are **evidence, not blueprints**.
The blueprints are the structure-driven, count-based and constraint-based methods.

None of the papers below is in `refs.bib` today. Verification column: "abs" = arXiv/journal abstract
opened this session; "bib" = bibliographic record confirmed (venue, pages, DOI) but body not read.
**No full text was read for any paper in this note.** Verdicts are fit judgements from abstracts against the
PS constraints. Read the full text of every "top pick" before it is cited for a specific mechanism or number.

---

## 1. Top picks: the ones that should change or defend a decision

### 1.1 FastDiag: "impossible request -> best valid option"
- **Felfernig, Schubert, Zehentner (2012). An efficient diagnosis algorithm for inconsistent constraint
  sets.** AIEDAM 26(1):53-62. arXiv 2102.09005. Verified: abs.
- **Felfernig, Burke (2008). Constraint-based recommender systems: technologies and research issues.**
  ICEC 2008, ACM, 3:1-3:10 (DBLP). Verified: bib.
- What it is: divide-and-conquer algorithm that returns a *minimal diagnosis* (the smallest set of user
  requirements to drop so the request becomes consistent with the knowledge base), and returns the
  *preferred* one when the requirements are ranked. Felfernig and Burke name the paradigm the planner already
  is: a constraint-based (knowledge-based) recommender.
- Why it fits: the rubric asks the buddy to "say clearly when a request is not possible and offer the best
  valid option". The planner note computes a conflict (MUS) and then separately relaxes student-owned
  rules. FastDiag returns the fix directly ("drop the 'no DSA and Discrete Maths together' preference")
  rather than the conflict. Rank the student-owned constraints (credit cap < pairing preference < hours),
  and the preferred diagnosis is the least costly thing to give up.
- Decision: cite both as the formal name and algorithm for §7/§8 infeasibility handling. Optional swap: run
  FastDiag over the student-owned constraint group with CP-SAT as the consistency checker. Institute rules
  are never in the candidate set.

### 1.2 ZPDES: in-semester "what to practise next" with no logs
- **Clement, Roy, Oudeyer, Lopes (2015). Multi-armed bandits for intelligent tutoring systems.** JEDM 7(2):20-48.
  arXiv 1310.3174. Verified: abs.
- **Clément, Sauzéon, Roy, Oudeyer (2024). Improved performances and motivation in ITS: combining machine
  learning and learner choice.** arXiv 2402.01669. Verified: abs.
- What it is: ZPDES uses a coarse, expert-given prerequisite graph to define a "zone" of activities the
  student is ready for, then picks inside it by *empirical learning progress* (recent improvement), not by
  a fitted model. It was tested on 400 children. The 2024 RCT (265 children) found ZPDES beat a hand-made
  curriculum, adding student choice to ZPDES raised motivation further, and adding choice to a fixed linear
  curriculum *hurt* learning.
- Why it fits: it needs only what the KB already has (the skill DAG plus a few difficulty levels) and uses
  the PS's adaptation signals directly (scores, attempts, repeated misses). The choice result supports
  letting the student override a recommendation, which the Adaptation rubric names explicitly ("student
  overrides (e.g. rejecting a recommended course)").
- Decision: use a **deterministic ZPDES** for module and topic sequencing inside the current semester. The
  zone is the outer fringe of the mastered set (s.1.3). Rank by learning progress (slope of the tested
  estimate over the last k items), break ties by a hash of (student, topic, week), and offer the student the
  top 2-3 rather than a single item. Drop the stochastic exploration: it breaks repeatability, and with
  personas there is no population to explore over.

### 1.3 Knowledge space theory: what "ready to learn next" means
- **Doignon, Falmagne (2015). Knowledge spaces and learning spaces.** Handbook chapter, arXiv 1511.06757.
  Verified: abs.
- What it is: the formal basis of ALEKS. The *outer fringe* of a knowledge state is the set of items not yet
  known whose addition still gives a valid state, i.e. what the student is ready to learn. The *inner fringe*
  is the set of most advanced items the student has mastered.
- Why it fits: the diagnostic note already uses KST/BLIM for placement, but the report cites none of its
  sources (Cosyn 2021 is in the notes only). This paper gives one definition shared by the diagnostic, the
  sequencer (s.1.2) and the "what they should do next" explanation (PS s.2.5): next = outer fringe ∩ goal's
  MUST skills.
- Decision: add it to the report (§5/§6) together with Cosyn et al. 2021 from `diagnostic.md`.
  Unverified: a secondary source quotes a ~0.93 success rate on outer-fringe items from ALEKS data. Do not
  use that number until it has been traced to a primary source.

### 1.4 GEHRL: decomposing a goal before recommending items
- **Li, Xia, Yin, Shen, Rui, Zhang, Chen, Tang, Yu (2023). Graph enhanced hierarchical reinforcement
  learning for goal-oriented learning path recommendation.** CIKM 2023, pp. 1318-1327,
  doi 10.1145/3583780.3614897. Verified: bib only; method description comes from a search-tool summary
  of the author PDF, not read directly.
- What it is: splits goal-oriented path recommendation into (a) choosing a sub-goal and (b) recommending
  items for it. A graph-based candidate selector restricts the low-level choice to items related to the
  current sub-goal.
- Why it fits: this is the published version of the report's own hierarchy (milestone > skill > topic >
  module). The RL part is not usable here (no logs, not deterministic). The decomposition and the
  candidate filter are usable.
- Decision: cite it as precedent for "plan in milestones, select in skills". The candidate filter is
  goal-relevant skills ∩ outer fringe ∩ not mastered. Its third term enforces the PS rule "must not assign
  content the student has already mastered".

### 1.5 Grade-aware course recommendation: the CGPA trade-off
- **Morsy, Karypis (2019). Will this course increase or decrease your GPA? Towards grade-aware course
  recommendation.** JEDM 11(2):20-46. arXiv 1904.11798. Verified: abs and bib.
- Supporting: **Polyzou, Karypis (2019). Grade prediction with course and student specific models.**
  arXiv 1906.00792 (abs). **Saadatfar et al. (2026). A hybrid AI framework for academic advising:
  ensemble grade prediction + rule-based expert system.** arXiv 2609.26243 (abs, preprint). It is deployed on
  a university portal with probation-risk warnings and GPA-improving suggestions.
- Why it fits: the PS's own key trade-off is "extra electives for skill-building versus CGPA and workload in
  core courses", and the UPSC and higher-studies personas both say "protect CGPA". Course recommendation
  that ignores the expected grade is the gap this paper names.
- Decision: add a **grade-risk term** to the planner objective, below hard feasibility and goal coverage.
  The grade models in these papers need years of institute grade history, which the project does not have,
  so use a deterministic proxy: weakest tested mastery among the course's prerequisite skills, plus the
  student's grades in prerequisite courses, mapped to a risk band. Cite Morsy and Karypis for the framing.
  Say plainly in the report that the model is a proxy.

### 1.6 Goal-to-skill demand and gap-filling with open resources
- **Frej, Dai, Montariol, Bosselut, Käser (2024). Course recommender systems need to consider the job market.**
  SIGIR 2024 perspective paper. arXiv 2404.10876. Verified: abs.
- **Tavakoli, Mol, Kismihók (2020). Labour market information driven, personalized, OER recommendation
  system for lifelong learners.** CSEDU 2020. arXiv 2005.07465. Verified: abs.
- What they show: Frej et al. list the properties a course recommender needs, namely *explainable, sequential,
  unsupervised, aligned with the job market and the user's goals*. Tavakoli et al. decompose jobs (Data
  Scientist, Mechanical Engineer) into skills and recommend OER to close the gap. 12 subject experts judged
  76.9% of 150+ recommendations useful.
- Why it fits: this is PS Appendix A row 1 ("map electives ... fill gaps with open resources"). Tavakoli's
  evaluation design (expert interviews rating generated recommendations) is a cheap, credible pattern for
  the "student-rated usefulness of recommendations" success metric.
- Decision: cite both in §4 (goal profiles as skill-demand vectors) and §15 (evaluation). The skill
  extraction stays offline and human-reviewed, as the KB note already requires.

---

## 2. Defend the student model (cite, don't change)

| Paper | Venue / verified | Use |
|---|---|---|
| **Pelánek (2017). Bayesian knowledge tracing, logistic models, and beyond: an overview of learner modeling techniques.** | UMUAI 27(3-5):313-350, doi 10.1007/s11257-017-9193-2. bib | Standard survey. Cite as the map of the design space the Beta ledger was chosen from. |
| **Pelánek (2016). Applications of the Elo rating system in adaptive educational systems.** | Computers & Education 98:169-179, doi 10.1016/j.compedu.2016.03.017. bib (also opened in `mastery.md`) | Already the runner-up in `mastery.md` but missing from `refs.bib`. Gives a **recalibration path**: once real usage exists, estimate item difficulty with Elo offline and feed it back as frozen config, which keeps run time deterministic. |
| **Liu et al. (2022). pyKT: a Python library to benchmark deep learning based knowledge tracing models.** | NeurIPS 2022 Datasets and Benchmarks; arXiv 2206.11460. abs | "The improvement of many DLKT approaches is minimal compared to the very first DLKT model." Supports not using deep KT. |
| **Sarsa, Leinonen, Hellas (2022). Empirical evaluation of deep learning models for knowledge tracing.** | arXiv 2112.15072. abs | "Even simple baselines with little to no predictive value may outperform DLKT models." |
| **Yamaguchi, Okada (2018). Comparison among cognitive diagnostic models for TIMSS 2007.** | PLOS ONE, doi 10.1371/journal.pone.0188691. abs | Cognitive diagnosis models (Q-matrix: items tagged with skills, slip/guess) fit better than IRT on a real assessment. The diagnostic's three-outcome slip/guess model is a CDM, so name it as one. |

## 3. Why not RL or a learned path model (cite as evidence)

| Paper | Venue / verified | Use |
|---|---|---|
| **Doroudi, Aleven, Brunskill (2019). Where's the reward? A review of RL for instructional sequencing.** | IJAIED 29(4):568-620, doi 10.1007/s40593-019-00187-x. bib + abstract summary | RL has been most successful when constrained by learning-science theory. Supports a structure-first, theory-driven sequencer. |
| **Liu et al. (2019). Exploiting cognitive structure for adaptive learning (CSEAL).** | KDD 2019; arXiv 1905.12470. abs | Even the RL path model needs a "navigation algorithm on the knowledge structure" to keep paths logical. The structure carries the load. |
| **Hafiz et al. (2026). Reliable prerequisite-aware learning path recommendation under uncertain knowledge structures.** | arXiv 2611.09345 (preprint, Nov 2026). abs | Next-step ranking accuracy and long-horizon path quality are "complementary rather than interchangeable". Score the persona benchmark on whole-plan properties, not next-item hit rate. Also discusses hard, soft and hybrid prerequisite semantics. |
| **Olukola, Rahimi (2026). MC-CPO: mastery-conditioned constrained policy optimization.** | arXiv 2604.04251 (preprint). abs | 26.5% of Junyi interactions were engagement with no mastery gain. Making a concept available only once its prerequisites meet a mastery threshold is safer than filtering afterwards. Supports gating the sequencer by tested mastery and never optimising for activity. |
| **Chung, Zhang, Kung, H. Bastani, O. Bastani (2026). Effective personalized AI tutors via LLM-guided RL.** | arXiv 2608.16907 (preprint). abs | Field RCT, Python, ten high schools: adaptive sequencing +0.15 SD on an unassisted final exam vs fixed sequence. An honest effect size to quote instead of "two sigma". |
| **Lee, Park (2026). Can a System-One LLM perform knowledge tracing when few or no learners are logged?** | arXiv 2610.11135 (preprint). abs | Counterpoint to know before judges ask: zero-shot LLM KT reached AUC .706 vs .689 for deep KT trained on 8 learners. Still ruled out, because the output is not deterministic or auditable, and the organisers rejected LLM grading. |

## 4. Review and forgetting (multi-semester plans)

| Paper | Venue / verified | Use |
|---|---|---|
| **Tabibian et al. (2019). Enhancing human learning via spaced repetition optimization (MEMORIZE).** | PNAS 116(10), doi 10.1073/pnas.1815156116. abs | The optimal review intensity is proportional to predicted forgetting. Deterministic form: schedule a review check when the decayed estimate of a demonstrated skill crosses a threshold. This matches the existing STALE status. |
| **Choffin, Popineau, Bourda, Vie (2019). DAS3H.** | EDM 2019; arXiv 1905.06873. abs | The right model for *skills* (multi-skill items with forgetting), as opposed to flashcards. Already rejected in `mastery.md` for needing logs. Cite it as the upgrade path once real data exists. |

## 5. KB support (skill tagging, offline only)

- **Musazade, Mezei, Zhang (2026). UniSkill: matching university curricula to professional competencies.**
  arXiv 2603.03134 (preprint), abs. ESCO skills <-> course pairs, released annotation guidelines, BERT baseline
  87% F1 on course-skill matching. Use its guidelines for tagging courses to skills. Keep the result human-reviewed,
  in line with Moore 2024 already in refs.

---

## 6. What this changes in the report, in one table

| Section | Change | Papers |
|---|---|---|
| §5 student model | Add citations only. The model stays. Name Elo as the recalibration path. | Pelánek 2016, 2017; pyKT; Sarsa 2022 |
| §6 diagnostic | Cite the KST sources; call the response model a CDM | Doignon and Falmagne 2015; Cosyn 2021; Yamaguchi and Okada 2018 |
| §7 planner | Add a grade-risk objective term with a deterministic proxy; cite the goal decomposition | Morsy and Karypis 2019; GEHRL 2023 |
| §7/§8 infeasibility | Name the paradigm; FastDiag preferred diagnosis over student-owned constraints | Felfernig and Burke 2008; Felfernig et al. 2012 |
| §8 adaptation | Deterministic ZPDES sequencer over the outer fringe; top-2-3 offered with student choice | Clement 2015; Clément 2024; Olukola 2026 |
| §8 review | Review checks triggered by decay | Tabibian 2019 |
| §12 benchmark | Score whole-plan quality, not next-item accuracy; expert-rated usefulness | Hafiz 2026; Tavakoli 2020 |
| §17 research | New row "Why not RL" | Doroudi 2019; CSEAL; Chung 2026 |

## 7. Second shortlist (reviewed 2026-11-17): where each one belongs

| Paper | Verified | Layer | Verdict |
|---|---|---|---|
| **Christakopoulou et al. (2025). Conversational planning for personal plans.** arXiv 2502.19500 | abs | Conversation | **Borrow the macro-action pattern.** The LLM picks a macro-action (ask, add, modify); option policies execute it. In our version the actions are typed intents (`clarify`, `what_if`, `commit_change`, `explain`) and the solver executes them. The LLM never writes plan steps. `what_if` runs on a sandbox copy and leaves the saved plan untouched until the student commits. Same family as Bocklisch 2024, already cited. Evaluation is qualitative only. |
| **Lee, Wang, Albarghouthi, Porfirio, Mutlu (2026). U-Define: hard and soft constraints in LLM-based planning.** arXiv 2605.02765 (preprint) | abs | Overrides UX | **Borrow the workflow, not the verifier.** The student labels a request "must" or "prefer". Hard constraints get formal checks, which fits our solver. Its LLM-as-judge for soft preferences conflicts with the organisers' rule that adaptivity be algorithmic. Our soft preferences are structured (avoid course X, pair or split, hours, credit cap), so they become weighted solver penalties. Persist each override in the ledger. |
| **Lv et al. (2025). GenAL: generative agent for adaptive learning.** AAAI-25, 39(1):577-585, doi 10.1609/aaai.v39i1.32038 | bib + abstract | Sequencing | **Cite only the separation.** Keeping the learner profile separate from item selection is already the ledger/planner split. An LLM choosing the next item is not deterministic, and its knowledge-tracing tools need datasets we don't have. |
| **Zhang, Wu, Liu et al. (2026). CBEGRec: concept bundling and exercise generation.** KDD 2026, pp. 6452-6463 | bib only (body not opened) | Practice checkpoints | **Idea only: bundle related topics into one checkpoint.** It can be done deterministically: topics sharing a skill, plus topics missed together, draw from the verified bank. Runtime exercise generation is ruled out by §6 ("never generate a quiz live") and by the doubt-session rule that questions come from KB course content. Low priority: the buddy is not a learning app. |
| **Wang et al. (2026). IB-GRPO.** arXiv 2601.14686 (preprint) | abs | Path policy | **Reject for the build.** SFT + RL fine-tuning of Qwen2.5-7B, evaluated on simulators only. A custom-trained model breaks the env-configurable LiteLLM rule (PS s.5) and no-GPU (s.6). |
| **Xiong et al. (2026). U-GLAD.** arXiv 2604.14613 (preprint) | abs | Path policy | **Reject for the build.** Needs interaction logs and training. The diffusion sampler is not deterministic. No semester constraints. |

Not opened and not to be cited until checked: Junker, QuickXplain (AAAI 2004); Ritter et al., "How mastery
learning works at scale" (L@S 2016, bibliographic record only, doi 10.1145/2876034.2876039); the ~0.93
outer-fringe figure.
