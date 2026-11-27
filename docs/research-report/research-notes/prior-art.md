# Track: Prior art, modal competitor solution, sponsor product DNA

Date of research: 2026-11-12.

## 0. How this was researched (read first)

- The session's WebSearch budget was already exhausted when this track started: **zero general web searches ran**. I did not route around the limit through another search service.
- What I did instead: 3 queries against a research-paper index (issued before the limit notice came back), then ~45 direct fetches of primary URLs I already knew (arXiv abstract pages, Adobe Experience League docs, vendor home pages, GitHub repo/topic pages).
- Consequence: coverage is uneven. Papers and Adobe docs are well covered. Product landscape is partly from opened pages and partly from background knowledge (marked UNVERIFIED). The "earlier Inter IIT editions, same sponsor" question is only thinly answered (two GitHub topic listings + three repos).
- All quotes below came back through a summarising fetch tool. Re-open the page and re-copy the sentence before pasting any quote into the final report.
- Pages that could NOT be opened: helpx.adobe.com Acrobat AI Assistant help (403), helpx.adobe.com Content Credentials help (403), openai.com study-mode post and help article (403), ellucian.com Degree Works (header overflow), carnegielearning.com MATHia (404), coursera.org/explore/coach (page did not describe Coach). Not attempted: EAB Navigate, Coursedog, uAchieve, Squirrel AI, Google Learn About/LearnLM, interviewing.io.

## 1. Landscape: what each product covers in Assess -> Personalise -> Learn -> Practise -> Adapt -> Demonstrate

Legend: Y = core strength, p = partial, - = absent. "V" = I opened a primary page this session; "U" = from background knowledge only (unverified today).

| Product | Assess | Personalise (plan under rules) | Learn | Practise | Adapt | Demonstrate mastery | Src | What it lacks for this brief |
|---|---|---|---|---|---|---|---|---|
| Stellic | - | Y (audit, plan, pathways, what-if across programmes) | - | - | p (advisor at-risk alerts) | - | V | No skill evidence, no learning resources, no mastery. Only AI feature named on home page is transcript processing. |
| Ellucian Degree Works | - | Y (audit, what-if, planner) | - | - | - | - | U | Same gap; rule engine only. |
| EAB Navigate | - | p (advising workflow, early alerts) | - | - | p | - | U | Advisor CRM, not a student planner with mastery. |
| Coursedog | - | p (catalogue, scheduling, curriculum mgmt) | - | - | - | - | U | Institution-side data plumbing. |
| uAchieve | - | Y (audit + planner) | - | - | - | - | U | Same as Degree Works. |
| ALEKS | Y (adaptive, ~25-30 questions, Knowledge Space Theory) | p (within one subject) | Y | Y | Y | p (knowledge state) | V | Single-subject; no degree rules, goals, credits. |
| Math Academy | Y (adaptive diagnostic -> personal knowledge graph, "knowledge frontier") | p | Y | Y | Y (mastery + spaced repetition) | p | V | Maths only; owns its content; no institutional constraints. |
| Carnegie MATHia | p | - | Y | Y | Y (skill-level tracing) | p | U | Maths only. |
| Squirrel AI | Y | p | Y | Y | Y | p | U | K-12 exam prep, proprietary content. |
| Duolingo Birdbrain | p (implicit) | - | Y | Y | Y (predicts P(correct) per exercise, picks difficulty) | - | V | No goals/plan; blog gives no model internals or effect sizes. |
| Khan Academy / Khanmigo | p | - | Y (Socratic, no direct answers, tied to Khan content) | Y | p | p | V | No degree planning; tutor not planner. |
| roadmap.sh AI tutor | - | p (generates Roadmap / Course / Guide / Quiz from a free-text prompt) | p | p | - | - | V | Not bound to any catalogue or rules; no evidence-based mastery. THIS IS THE MODAL STUDENT-TEAM DESIGN. |
| Coursera Coach | - | - | Y | p | - | - | U | Course-scoped helper. |
| Google LearnLM / Learn About | - | - | Y | p | - | - | U | Tutor behaviours; no plan/rules. |
| ChatGPT study mode | p | - | Y (Socratic, knowledge checks) | p | - | - | U (403) | No persistent verified plan; no institutional KB. |
| Claude learning mode | - | - | Y ("guides students' reasoning process rather than providing answers") | - | - | - | V (Apr 2, 2025) | Same. |
| Pramp | - | - | - | Y (peer mock interviews: DSA, system design, behavioural...) | - | p (peer feedback) | V | Human peers, not algorithmic; since Jul 2024 new sessions hosted on "Aced Practice" (Exponent Labs). |
| interviewing.io | - | - | - | Y | - | p | U | Paid human interviewers. |
| Google Interview Warmup | - | - | - | p | - | - | CHANGED | grow.google pages opened today describe Gemini Live interview simulation instead; Interview Warmup not mentioned. Treat as possibly retired; verify. |
| ResoBin (IIT Bombay DevCom) | - | - | p (shared course material) | - | - | - | V (MIT) | Course-resource sharing; no planning/assessment. |
| GYFT (metakgp, IIT Kharagpur) | - | - | - | - | - | - | V (MIT) | Timetable -> calendar export only. |

Reading of the table: **no product spans both halves.** Degree-audit tools own "Personalise under rules" and nothing else. Adaptive-learning tools own "Assess / Practise / Adapt" inside one subject with their own content. LLM tutors own "Learn". Nobody joins institutional rules + skill evidence + goal-level mastery. That join is the brief, and it is the opportunity.

Useful borrowable facts:
- ALEKS: knowledge state located in "approximately 25-30" questions using Markovian procedures over feasible knowledge states. Our diagnostic can be shorter (8-12 items) because we only need coarse placement over 20-30 skills and can propagate through the prerequisite graph. Quote this number as the benchmark we beat on length.
- Math Academy vocabulary: "knowledge frontier" (edge of what the student knows; start just beyond it), mastery gating, spaced repetition.
- Birdbrain: model both learner ability and item difficulty, predict P(correct), choose items at the right difficulty. (Internals not on the blog page opened.)

## 2. Research prototypes of LLM advisers / planners (2023-2026)

| Paper | Venue (as verified) | What it shows | Use |
|---|---|---|---|
| Aurora: Neuro-Symbolic AI Driven Advising Agent (Quincoso Lugones et al.), arXiv 2602.17999 | Accepted, 41st ACM/SIGAPP SAC | BCNF catalogue schema + Prolog prerequisite/credit engine + LLM for explanation. Semantic alignment with expert answers 0.68 (raw LLM) -> 0.93; perfect P/R in nearly half of in-scope cases; correct fallbacks on out-of-scope; 0.71 s mean latency vs 59.2 s raw LLM (20 queries). | Closest published twin of our architecture. Cite as the precedent for "rules in a symbolic engine, LLM only narrates". |
| KnowPlan (Cao et al.), arXiv 2608.06530 | preprint | Extraction-first catalogue build with provenance-linked JSON, then CP-SAT lexicographic optimisation (hard feasibility > horizon > load/risk > personal utility). 100.0% hard feasibility; 99.5% of requests certified. | Justifies CP-SAT + lexicographic objectives + "certificate". |
| TRACE-CS (Vasileiou, Yeoh), arXiv 2409.03671 | preprint (page lists no venue) | Logic encodes scheduling constraints and produces provably correct contrastive explanations ("why not X?"); LLM only rephrases. | Pattern for "why was this recommended / why not that". |
| LLMs Can Solve Real-World Planning Rigorously with Formal Verification Tools (Hao et al.), arXiv 2404.11891 | preprint (page lists no venue) | LLM translates request to constraints, SMT solver plans: 93.9% on TravelPlanner vs ~10% for best direct LLM; on infeasible queries extracts unsat core and proposes fixes, repairing 81.6% / 91.7%. | Evidence for the "impossible request -> reason + best valid option" judging line. |
| SCHEDBench (Sharma, Sharma), arXiv 2608.00991 | EMNLP 2026 Findings | 1,132 scheduling instances incl. curriculum timetabling; 13 LLMs are not invariant to paraphrase; constraint reordering alone shifts hard-constraint violations. | Direct evidence that LLM-generated plans fail the "consistent on re-run" criterion. |
| The Plan Language of a Curriculum (Turaev, John, Awad), arXiv 2610.03392 | preprint | Time-to-degree is strongly NP-hard once per-term credit capacity binds; 88% of prerequisite-bearing courses across 22 universities are purely conjunctive; capacity, not prerequisite logic, is the operative constraint. | Says: model prerequisites as simple AND-lists, spend solver effort on credit caps. At 20-40 courses CP-SAT is instant. |
| PersonaPath (Liu et al.), arXiv 2609.18861 | AACL-IJCNLP 2026 main | 2,000 personas x KG of 4,092 concepts; strongest LLM 29.5% final pass rate; no model above 44.7% on adaptivity. | Best single number against "LLM generates the roadmap". Also precedent for persona-based evaluation. |
| Problems With LLMs for Learner Modelling (Hooshyar et al.), arXiv 2512.23036 | preprint | DKT AUC 0.83 beats zero-shot and fine-tuned LLM (fine-tuned still ~6% lower); LLM mastery updates inconsistent and sometimes wrong-direction. | Evidence for algorithmic knowledge tracing over "ask the LLM how the student is doing". |
| Harnessing LLMs for Reliable Academic Supervision (Raj), arXiv 2607.14707 | preprint | GPT-5 bare chatbot vs GPT-4o-mini in deterministic harness (schema-typed I/O, symbolic filters, deterministic risk scoring with LLM narration, audit trail): pooled mean 4.08 vs 1.23 from 10 blind raters; ablation says harness gains are largely model-invariant. | Supports "vendor-agnostic; small model is enough". Single-author preprint: cite as supporting, not primary. |
| Carolina Guide (Torsion, Zhou), arXiv 2606.28360 | preprint | Policy-QA RAG with citation enforcement; deliberately REFUSES course recommendation / personalised advising as unsafe. 98.9% retrieval success (90 queries); guardrail safety F1 0.89, refuses 86% of unsafe queries (30 adversarial). | Shows that pure RAG teams give up exactly where this brief starts. Also guardrail numbers to benchmark against. |
| hoBIT / proFILL (Kim et al.), arXiv 2608.26604 | EMNLP 2026 System Demonstrations | Same question needs different answers by department/cohort/programme; profile-blind retrieval surfaces plausible but inapplicable rules; ask only for profile attributes the query needs. | Design rule: filter KB by programme/cohort BEFORE retrieval; ask clarifying questions only when a missing attribute changes the answer. |
| AdvisingWise (Jiang et al.), arXiv 2511.05706 | preprint | Multi-agent advising where every answer is validated by a human advisor; evaluated on 20 queries + 8 advisors. | Shows state of practice still needs a human in the loop for trust; our deterministic verifier replaces that role. |
| SmartCourse (Mi, Yu, Zhao), arXiv 2507.22946 | preprint | Transcript + degree plan in context beats context-free (25 queries; PlanScore, PersonalScore, Lift, Recall). | Borrow metric names for our persona report. |
| GraphMASAL (Zeng et al.), arXiv 2511.11035 | submitted to AAMAS 2026 (acceptance not shown) | KG-grounded Diagnostician/Planner/Tutor agents with a set-cover planner beat LLM prompting on path alignment and weak-concept coverage. | Supporting. |
| Hey Chat, Can You Teach Me? (Tio, Sinha, Varakantham), arXiv 2606.11744 | preprint | Separating sequencing (prerequisite graph + small policy) from dialogue beats frontier models; "explicit curriculum structure delivers gains that scaling the underlying model does not". | Supporting quote for the split. |
| Large Content and Behavior Models (Khandelwal et al.), arXiv 2309.00359 | preprint page lists no venue; Adobe affiliation NOT shown on abstract page | Behaviour tokens in LLM training to simulate/optimise receiver behaviour. | Background to the sponsor's earlier "Behaviour Simulation Challenge". |

Measured shortcomings, summarised:
1. Direct LLM planning fails feasibility (10% TravelPlanner; 29.5% PersonaPath) and is paraphrase-sensitive (SCHEDBench).
2. LLM learner modelling is temporally incoherent (Hooshyar).
3. RAG-only advisers retreat to policy Q&A and refuse to recommend (Carolina Guide) or need human sign-off (AdvisingWise).
4. Profile-blind retrieval returns rules for the wrong programme/cohort (hoBIT).
5. Every system that reports high reliability puts rules in a symbolic layer (Aurora Prolog, KnowPlan CP-SAT, TRACE-CS logic, Hao SMT).

## 3. The modal student-team solution and where it loses marks

Typical stack: scrape course pages -> chunk -> vector DB; chat = RAG; "roadmap" = one big LLM prompt returning JSON; "quiz" = LLM writes 5 MCQs and grades them; "adaptation" = regenerate roadmap with the score appended; "memory" = last N messages.

| Judging dimension | Where it fails | Evidence |
|---|---|---|
| Data & KB (15) | Unstructured chunks; no source/licence/retrieved-date per field; admin edit does not re-index; no consistency checks | Brief requires traceable data |
| Personalisation (15) | Invented or wrong course codes; prerequisite and credit-cap violations; cannot be verified; re-run gives a different plan | SCHEDBench; PersonaPath 29.5%; Hao 10% |
| Adaptation (15) | Whole plan regenerated -> churn; no plan diff; no trade-off statement; cannot say "impossible" | Hao unsat-core result shows what is possible instead |
| Mastery (15) | LLM grades free text; ten runs, ten scores; "completed" == "mastered" | Organiser clarification (d); Hooshyar |
| UX (15) | Goal/constraints fall out of context as chat grows; side question derails plan | Brief |
| Product thinking (15) | Becomes a study app holding content; generic exam prep | Organiser clarifications (a), (j) |
| Engineering (10) | 3-6 LLM calls per turn; no timeout fallback; KB text injected into prompts unescaped (admin-injected course description = injection vector) | Carolina Guide guardrail numbers |

## 4. Earlier Inter IIT Tech Meet editions (thin evidence; confidence low)

What I could open (GitHub topic pages `inter-iit`, `interiit-techmeet`, `interiit`):
- `ES7/Adobe-Behaviour-Simulation-Challenge`: README calls it the Adobe "Mid Prep" PS of Tech Meet 13.0 (my recollection is that this PS ran in 12.0, Dec 2023; unresolved). Two tasks: behaviour prediction (they bucketed into 7 classes with DistilBERT) and content generation (LoRA fine-tunes), scored with BLEU/ROUGE/CIDEr. No placement stated.
- `6sLOGAN78/feather`: tagged "Inter IIT Adobe PS"; an AI mobile image-editing / style-transfer app (React Native + Expo, Gemini for prompt refinement, on-device Llama 3.2, SDXL on Modal). Edition and placement not stated.
- `DeepakSilaych/Financial_Agentic_RAG`: "1st place, Inter IIT Tech Meet 13.0" (sponsor not named in README; not an Adobe PS). Agentic RAG with query decomposition, document-relevance grading, hallucination check, cited answers, an `evaluation/` directory, a `report.pdf`, and a demo mode that keeps the app working without API keys.

What can honestly be said:
- Sponsor PS history skews to generative media and behaviour modelling, with numeric leaderboards. This year's PS is a product/system build with rubric judging, so past Adobe winners are weak guides.
- The one verified first-place repo shows: self-checking pipeline (grade retrieval, check hallucination), citations, a shipped evaluation pipeline, a written report, graceful degradation without the LLM. These are the same things this brief's Engineering and Mastery rubrics reward. One sample; treat as suggestive.
- No public write-up of a winning Adobe-PS approach was found. Do not claim one exists.

## 5. Sponsor product DNA and the analogous design concept

| Adobe concept | What the docs say (re-verify quotes) | Analogue in the learning buddy |
|---|---|---|
| Real-Time Customer Profile (AEP) | "Real-Time Customer Profile merges data from various enterprise systems"; profile fragments per dataset are merged into one profile | **Learner Profile built from evidence fragments.** Every fact is a fragment {attribute, value, source, timestamp, reliability}. The profile is a computed view, never hand-edited. |
| Merge policies | "merge policies are the rules that Experience Platform uses to determine how data will be prioritized". Methods: dataset precedence ("give priority to profile fragments based on the dataset from which they came") and timestamp ordered ("priority is given to the profile fragment which was updated most recently") | **Evidence merge policy**: source precedence (proctored/timed test > graded transcript > quiz > project checkpoint > behaviour > self-declared), then recency. This is literally the brief's "weigh by reliability". Show the policy on an admin page. |
| Identity Service | "The identity graph is a collection of identities that represent a single customer"; namespaces give identity values context | **Skill identity resolution**: one canonical skill ID; course modules, NPTEL/OCW resources, question tags, and free-text goals ("DSA", "data structures") all link to it via namespaces. Fixes the crawler's duplicate-skill problem. |
| Profile guardrails | Soft limits degrade, hard limits error | **KB guardrails**: seed-load validator with hard errors (dangling prerequisite, credit mismatch) and soft warnings (module without questions). |
| Acrobat AI Assistant | Press release 2024-02-20: "Adobe's custom attribution engine and proprietary AI generate citations" so "customers can easily verify the source of AI Assistant's answers" | **Attributed answers**: every sentence that states a fact about a course, rule or the student carries a numbered chip resolving to a KB record, rule ID or evidence ID. A deterministic post-check drops/flags any course code not in the KB. |
| Content Credentials / C2PA | C2PA "provides an open technical standard ... to establish the origin and edits of digital content"; credentials "function like a nutrition label for digital content"; you can "determine the method of creation and see a record of editing history". Adobe is a steering-committee member | **Plan Credentials**: each plan version is a signed-style manifest (inputs hash, rule-set version, KB snapshot hash, solver seed, which evidence triggered it, what the LLM wrote vs what the solver decided). Hash-chained versions = edit history. A "nutrition label" card on every recommendation: source, licence, retrieved date, why chosen. |
| Adobe Target | A/B tests and rules-based targeting; Auto-Allocate is "a multi-armed bandit approach" that "balances exploratory learning and exploitation"; 20% of visitors stay randomly assigned "to adapt to changing visitor behavior" | **Counterfactual persona lab**: run the same persona through two evidence streams (strong vs weak mid-sem quiz) and show the plan diff side by side. Optional: epsilon-reserved exploration when choosing between equivalent resources. The 100-persona run is our "experimentation" story. |
| Journey Optimizer | Journeys are "dynamic and event-based"; orchestrate "scheduled marketing campaigns and real-time, event-triggered communications"; "react to real-time signals"; centralised decisioning | **Learning journey orchestration**: plan changes are triggered by events (quiz graded, week missed, admin edit, goal changed, semester rollover), each handled by a named deterministic policy; scheduled checkpoints (mid-sem, end-sem) are the "campaigns". |

Naming caution: use these as analogies in the report and pitch ("inspired by the profile/merge-policy pattern"). Do not name features after Adobe trademarks.

## 6. Differentiation map

| Capability | Typical team | Best existing product | Opportunity (what we build) |
|---|---|---|---|
| Catalogue + rules | Text chunks in a vector DB | Stellic / Degree Works rule engines (closed, no skills) | Typed KB with per-field provenance and load-time guardrails |
| Student profile | One JSON blob, self-declared == assessed | ALEKS knowledge state (one subject) | Evidence fragments + visible merge policy; every profile item shows its source and weight |
| Plan generation | LLM writes roadmap JSON | Degree audit + what-if | CP-SAT plan + independent verifier + per-constraint audit table; same input -> same plan |
| Impossible requests | LLM apologises or silently violates | Audit shows unmet requirement | Minimal conflict set in plain words + nearest valid plan |
| Explanations | LLM prose | none / audit report | Attributed answers; contrastive "why not X" from solver facts |
| Assessment | LLM writes and grades quiz | ALEKS / Math Academy adaptive diagnostics | Short adaptive diagnostic over KB-derived item bank; keyed, deterministic grading |
| Mastery | Course done = skill done | Mastery gating within a subject | Completion vs proficiency ledger; goal readiness only from tested evidence |
| Adaptation | Regenerate everything | Spaced repetition / difficulty tuning | Event-triggered, minimal-change replanning with plan diff, triage ladder and deadline freeze |
| Memory | Last N messages | Vendor chat memory | State lives in DB (profile, plan versions, decisions); prompt is rebuilt from state each turn |
| Evaluation | 3 hand-picked demos | none public | 100-persona regression suite with invariants + paired counterfactuals |

## 7. The five most defensible differentiators

1. **Evidence-fragment learner profile with an explicit merge policy.** Maps one-to-one onto the brief's "record source, weigh by reliability" and onto the sponsor's own profile architecture. Admin edit = new fragment -> profile recomputed -> replan event. Cheap to build (two tables + one pure function), very visible in the admin panel.
2. **Verified plans with a certificate, and honest infeasibility.** Solver builds; a separate small verifier re-checks every constraint and prints the audit. Zero hallucinated course codes by construction. When the request is impossible, return the conflicting constraints and the closest valid plan.
3. **Attribution and Plan Credentials.** Nothing is said or recommended without a resolvable source; every plan version carries a manifest and is hash-chained. No other team is likely to frame provenance this way, and an Adobe judge will recognise it instantly.
4. **Completion is not proficiency.** Two separate columns everywhere. Mastery moves only on keyed, deterministic assessment evidence; self-declared skills start low and are flagged "unverified"; interest-evidence gaps are surfaced as a first-class event.
5. **Bounded, event-driven adaptation proven on a persona lab.** Minimal-change replans with a visible diff; a triage ladder (catch up -> compress -> drop optional -> renegotiate goal) and a freeze window near deadlines so the plan does not thrash forever; 100 personas run as a regression suite with invariants (0 rule violations, 0 non-KB items, identical output on re-run) and paired strong/weak counterfactuals.

## 8. Sketches the team can lift

Merge policy (pure function, deterministic):

```
RELIABILITY = {timed_mock: 1.0, transcript_grade: 0.9, quiz: 0.7,
               project_checkpoint: 0.7, exercise: 0.5, behaviour: 0.3,
               self_declared: 0.15}
def merged(attribute, fragments):
    live = [f for f in fragments if not f.superseded]
    # precedence first, recency second (AEP: dataset precedence, then timestamp)
    return max(live, key=lambda f: (RELIABILITY[f.source], f.timestamp))
# for skill mastery use a weighted update instead of winner-takes-all:
# p <- p + RELIABILITY[source] * k * (observed - p), recency-decayed
```

Plan credential (stored per plan version):

```
{plan_version, parent_hash, kb_snapshot_hash, ruleset_version,
 profile_hash, trigger_event_id, solver: {name, seed, status},
 audit: [{constraint_id, status, detail}],
 items: [{kb_id, course_code, why: [evidence_id|rule_id|goal_id]}],
 narrated_by_llm: true, hash}
```

Triage ladder on a shortfall (stop at the first rung that restores feasibility before the deadline):
1. absorb into remaining slack this week; 2. reschedule within the semester; 3. compress (swap to shorter resource for same skill); 4. drop lowest goal-weight optional items; 5. surface goal-evidence gap and offer goal re-scope. Inside the freeze window (last N weeks before a fixed deadline) only rungs 1-2 are allowed and the buddy says so.

Persona-lab invariants: every plan passes the verifier; every recommended ID exists in KB; no mastered skill is re-assigned; re-run with same seed is byte-identical; weak-quiz twin has >= remedial load of strong-quiz twin; admin-injected course appears in the plan when it dominates.

## 9. URLs opened

- https://arxiv.org/abs/2602.17999 , 2608.06530 , 2609.18861 , 2512.23036 , 2404.11891 , 2409.03671 , 2606.28360 , 2607.14707 , 2608.26604 , 2610.03392 , 2608.00991 , 2511.05706 , 2507.22946 , 2511.11035 , 2606.11744 , 2309.00359
- https://experienceleague.adobe.com/en/docs/experience-platform/profile/home
- https://experienceleague.adobe.com/en/docs/experience-platform/profile/merge-policies/overview
- https://experienceleague.adobe.com/en/docs/experience-platform/identity/home
- https://experienceleague.adobe.com/en/docs/target/using/introduction/intro
- https://experienceleague.adobe.com/en/docs/target/using/activities/auto-allocate/automated-traffic-allocation
- https://experienceleague.adobe.com/en/docs/journey-optimizer/using/get-started/get-started
- https://news.adobe.com/news/news-details/2024/adobe-brings-conversational-ai-to-trillions-of-pdfs-with-the-new-ai-assistant-in-reader-and-acrobat
- https://contentcredentials.org/ , https://c2pa.org/
- https://www.stellic.com/ , https://www.aleks.com/about_aleks/knowledge_space_theory , https://www.mathacademy.com/how-it-works
- https://blog.duolingo.com/learning-how-to-help-you-learn-introducing-birdbrain/ , https://www.khanmigo.ai/ , https://roadmap.sh/ai
- https://www.anthropic.com/news/introducing-claude-for-education , https://www.pramp.com/ , https://grow.google/certificates/interview-warmup/ , https://grow.google/interview-warmup/
- https://github.com/topics/inter-iit , https://github.com/topics/interiit-techmeet , https://github.com/topics/interiit
- https://github.com/ES7/Adobe-Behaviour-Simulation-Challenge , https://github.com/6sLOGAN78/feather , https://github.com/DeepakSilaych/Financial_Agentic_RAG
- https://github.com/wncc/ResoBin , https://github.com/metakgp/gyft
