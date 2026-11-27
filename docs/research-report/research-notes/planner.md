# Track: plan generation as constraint optimisation

Degree planning, weekly scheduling, infeasibility explanation. Research date 2026-11-12.

## 0. How this was researched, and what is and is not verified

- Six web searches ran, then the session's shared search budget ran out. Everything after that was done by opening known primary pages directly (arXiv abstract pages, ACL Anthology, the OR-Tools GitHub repo, PyPI JSON metadata, Crossref DOI records). No search-engine workaround was used.
- Verified by opening the page: all arXiv papers below, the NAACL anthology page, OR-Tools `sat_parameters.proto`, `cp_model.proto`, `troubleshooting.md`, `assumptions_sample_sat.py`, `LICENSE`, GitHub issue 5141, the CP-SAT primer parameters page, CPMpy unsat-core docs, PyPI metadata for ortools / z3-solver / clingo / PuLP / highspy / minizinc / cpmpy, Z3 / clingo / PuLP licence files.
- Verified by Crossref metadata only (title, authors, year, venue confirmed; abstract NOT opened because publisher pages returned 403 or a login redirect): Bartak-Muller-Rudova 2004, Muller-Rudova-Bartak 2005, Hartmann-Briskorn 2010 and 2022, Shakhsi-Niaei and Abuei-Mehrizi 2020, Mohamed 2015, Parameswaran et al. 2011, Shi et al. 2020, Nabizadeh et al. 2020, Liffiton-Sakallah 2008. What I say about their content is from memory and is marked as such.
- Not verified at all, mentioned only as pointers: Fox, Gerevini, Long, Serina, "Plan Stability: Replanning versus Plan Repair" (ICAPS 2006); Junker, "QuickXplain" (AAAI 2004); knowledge space theory (Doignon and Falmagne). Do not cite these in the report without opening them first.
- Measured, not read: every timing and determinism number in section 4 comes from a synthetic benchmark I ran locally (OR-Tools 9.15.6755, Python 3.14, Apple M3, macOS arm64). The data is fake and the machine is not the judges' linux/amd64 box. Treat the numbers as order-of-magnitude. Scripts: `(scratch)/bench/bench.py`, `bench2.py`, `bench3.py` in the same folder.

## 1. Decisions in one table

| Decision | Pick | Runner-up and why it lost |
|---|---|---|
| Solver | OR-Tools CP-SAT 9.15.6755, one solver for both levels | Z3: first-class unsat cores and lexicographic Optimize, but weaker and less predictable on weighted integer optimisation; 38.6 MB wheel |
| Architecture | Two levels: L1 semester course selection, L2 weekly study schedule over a rolling horizon (current semester) | One monolithic model over 8 semesters x 40 weeks: slower, and a quiz result would be able to move a course two years out |
| Role of the LLM in planning | None. LLM parses utterances into a closed set of typed override intents and verbalises solver output | LLM writes solver code (Hao et al.): flexible, but adds a failure mode and the rules are already structured in the KB |
| Determinism | L1: `num_workers=1`. L2 and relaxation: `num_workers=4, interleave_search=True`. Always `max_deterministic_time`, never a wall-clock limit. Hashed tie-break second stage. Cache by input hash | Default parallel search: gave 5 different optimal plans in 6 runs in my test |
| Infeasibility explanation | Deterministic pre-checks, then assumption literals per rule group on a feasibility-only single-worker model with presolve off, then deletion-based shrink to a MUS, then templates | CPMpy `mus` tool: does the same thing, but adds a modelling layer over the solver the team is already learning |
| Best valid alternative | Relax only student-owned rules with weighted slack; solve lexicographically (violations first, then the normal objective); offer 2-3 options from different relaxation families | Relax everything by weight: would "fix" a plan by breaking an institute rule |
| Stability | Feasibility-check the old plan first; re-solve only if broken or clearly worse; change penalty weighted toward near-term semesters; hard freeze on the registered semester and the next 1-2 weeks | Hints only: a hint speeds the solve but does not make the result stay close |
| L2 method | CP-SAT with optional modules and drop penalties, greedy serial scheduler as warm start and as fallback | Greedy scheduler alone: fast and simple, but cannot trade off drops against review windows and deadlines |

## 2. What the literature says

### 2.1 LLMs alone do not satisfy constraints; LLM plus solver does

| Source | Reported result | Verified |
|---|---|---|
| Xie et al., TravelPlanner, ICML 2024 (Spotlight), arXiv 2402.01622 | "even GPT-4 only achieves a success rate of 0.6%"; 1,225 planning intents | arXiv abstract opened |
| Zheng et al., NATURAL PLAN, arXiv 2406.04520 (2024) | Trip Planning: GPT-4 31.1%, Gemini 1.5 Pro 34.8%; "all models perform below 5% when there are 10 cities" | arXiv abstract opened |
| Valmeekam et al., "On the Planning Abilities of LLMs: A Critical Investigation", NeurIPS 2023 Spotlight, arXiv 2305.15771 | GPT-4 averages about 12% success across planning domains in autonomous mode; LLM-Modulo mode is more promising | arXiv abstract opened |
| Valmeekam et al., PlanBench, NeurIPS 2023 Datasets and Benchmarks, arXiv 2206.10498 | Benchmark built on International Planning Competition domains; LLMs fall short on plan generation. No number in the abstract | arXiv abstract opened |
| Kambhampati et al., "Position: LLMs Can't Plan, But Can Help Planning in LLM-Modulo Frameworks", ICML 2024, PMLR 235:22895-22907, arXiv 2402.01817 | Position paper: LLMs generate candidates and knowledge, external model-based critics verify | Search result plus PMLR listing; body not opened |
| Gundawar et al., "Robust Planning with LLM-Modulo Framework: Case Study in Travel Planning", arXiv 2405.20625 (2024, workshop paper) | GPT-4-Turbo 4.6x over baseline; GPT-3.5-Turbo from 0% to 5%. Baselines with GPT-3.5: CoT 0%, ReAct 0.6%, Reflexion 0% | arXiv abstract opened |
| Hao, Chen, Zhang, Fan, "LLMs Can Solve Real-World Planning Rigorously with Formal Verification Tools", NAACL 2025 pp. 3434-3483, arXiv 2404.11891 | 93.9% on TravelPlanner with an SMT solver, against 10% for o1-preview given all information. On infeasible queries it finds the unsat core and repairs 81.6% and 91.7% of them on two datasets | arXiv and ACL Anthology opened |

Note on a conflicting number: some secondary pages quote 97% for Hao et al. The arXiv v3 abstract and the NAACL page both say 93.9%. Use 93.9%.

What this means for the product:

- The gap is between roughly 0.6-35% for an LLM alone and 93.9% once a solver owns the constraints. The LLM-Modulo number (4.6x, still low in absolute terms) shows that "LLM proposes, critic rejects, retry" is weaker than "solver constructs". So the solver should construct the plan, not just check it.
- The organisers' rule that personalisation must be algorithmic and repeatable points the same way.
- Our case is easier than Hao et al.: they need the LLM to translate a free-text query into solver code. Our rules already sit in the KB as structured rows. So the LLM never writes constraints. It maps a sentence to one of a handful of typed intents, the system validates the course codes against the KB and echoes the intent back for confirmation.

### 2.2 Degree planning as optimisation

- Hahn, Martens, Nemes, Otunuya, Romero, Schaub, Schellhorn, "Reasoning about Study Regulations in Answer Set Programming", TPLP 24 (2024) pp. 790-804, arXiv 2408.04528. Formalises real study regulations (University of Potsdam), gives an ASP encoding that generates valid study plans, plus a UI to explore them. Closest prior work to our L1. (arXiv abstract opened.)
- Shakhsi-Niaei and Abuei-Mehrizi, "An optimization-based decision support system for students' personalized long-term course planning", Computer Applications in Engineering Education 28 (2020) 1247-1264. Integer programming over the remaining semesters. (Crossref metadata only; content from memory.)
- Mohamed, "A decision support model for long-term course planning", Decision Support Systems 74 (2015) 33-45. Integer programme for multi-semester plans with prerequisites and load limits. (Crossref metadata only; content from memory.)
- Parameswaran, Venetis, Garcia-Molina, "Recommendation systems with complex constraints: A course recommendation perspective", ACM TOIS 29(4) 2011. Course recommendation under prerequisite and requirement constraints (Stanford CourseRank). (Crossref metadata only; content from memory.)
- Xu, Xing, van der Schaar, "Personalized Course Sequence Recommendations", IEEE Trans. Signal Processing 64 (2016) 5340-5352, arXiv 1512.09176. Forward-search backward-induction to minimise time to graduation under prerequisites and availability, plus a bandit for GPA; tested on UCLA MAE data. (arXiv abstract opened; no numbers in abstract.)
- Jiang, Pardos, Wei, "Goal-based Course Recommendation", LAK 2019 pp. 36-45, arXiv 1812.10078. RNN recommends preparatory courses for a target course. Evidence that goal-conditioned recommendation is an established framing; we do it with a solver instead of a learned model because we have no enrolment history. (arXiv abstract opened.)

### 2.3 Curricular analytics

- Heileman, Abdallah, Slim, Hickman, "Curricular Analytics: A Framework for Quantifying the Impact of Curricular Reforms and Pedagogical Innovations", arXiv 1811.09676 (2018). (Abstract opened; it does not define the metrics. Definitions below are from the search snippet of the CRAN `CurricularAnalytics` package docs, which I did not open.)
- Blocking factor of a course: number of courses that become inaccessible if it is failed (its descendants in the prerequisite graph).
- Delay factor: length of the longest prerequisite chain that passes through the course.
- Cruciality = blocking factor + delay factor. Curriculum structural complexity = sum over courses.
- CurricularAnalytics.jl (Julia toolbox) can also "create degree plans according to various constraints and optimization criteria". Licence not confirmed.

Use in the product (cheap, all graph traversals, computed at seed load):

1. Objective term in L1: take high-blocking courses early; clear a backlog with a high blocking factor first.
2. Explanations: "failing this course delays 5 later courses".
3. Pre-check for infeasibility: if the delay factor of a required course exceeds the remaining semesters (accounting for odd/even offering), no plan exists. My benchmark hit exactly this case by accident: the assumption core came back as a chain of four prerequisites plus their offering rules.
4. KB quality page for the Data criterion: complexity per programme, cycles, orphan prerequisites.

### 2.4 Weekly scheduling

- The L2 problem is a resource-constrained project scheduling problem (RCPSP) with one renewable resource (study hours per week, time-varying), precedence with minimum and maximum time lags (RCPSP/max: reviews must fall inside a window after first study), release dates and deadlines, optional activities, and a weighted earliness/tardiness objective. Surveys: Hartmann and Briskorn, EJOR 207 (2010) 1-14 and the update EJOR 297 (2022) 1-14. (Crossref metadata only.)
- With week buckets it becomes a time-indexed assignment: one Boolean per (module, week). That is the simplest correct model and it is what I benchmarked.
- Learning-path recommendation on knowledge graphs: Nabizadeh et al., survey, Expert Systems with Applications 159 (2020) 113596; Shi et al., multidimensional knowledge-graph learning paths, Knowledge-Based Systems 195 (2020) 105618 (both Crossref only); Liu et al., CSEAL, KDD 2019, arXiv 1905.12470 (abstract opened): combines knowledge tracing with navigation on the prerequisite structure, trained with actor-critic RL. The idea we take from CSEAL is the candidate rule: only modules whose prerequisites are mastered are eligible next. We do not take the RL policy; there is no interaction log to train on, and RL output is not repeatable.

### 2.5 Plan stability

- Bartak, Muller, Rudova, "A New Approach to Modeling and Solving Minimal Perturbation Problems", LNCS 3010 (2004) pp. 233-249. Muller, Rudova, Bartak, "Minimal Perturbation Problem in Course Timetabling", PATAT 2004, LNCS 3616 (2005) pp. 126-146. (Crossref metadata only.) From memory: given a solved problem and a change to it, find a solution to the new problem that differs from the old solution in as few variable assignments as possible; applied to a real university timetable.
- This is the formal name for what the brief calls "adapt without churning". Cite it for the change penalty.

### 2.6 Explaining infeasibility

- Liffiton and Sakallah, "Algorithms for Computing Minimal Unsatisfiable Subsets of Constraints", J. Automated Reasoning 40 (2008) 1-33. (Crossref only.) Source for MUS (minimal conflict) and MCS (minimal correction set: the smallest set of constraints to drop to restore feasibility). MUS = "why not"; MCS = "best valid alternative".
- Gamba, Bogaerts, Guns, "Efficiently Explaining CSPs with Unsatisfiable Subset Optimization", JAIR 78 (2023) 709-746, arXiv 2303.11712. Cost-optimal unsatisfiable subsets, so the explanation shown is the simplest one under a cost function; up to 56% faster explanation generation on average. (arXiv abstract opened.) We approximate this by ordering the deletion loop.
- Hao et al. (above) is direct evidence that unsat-core-driven repair works in an LLM product: 81.6% and 91.7% of infeasible queries repaired.

## 3. OR-Tools CP-SAT specifics (verified against the `stable` branch and PyPI on 2026-11-12)

### 3.1 Version, licence, size

- Latest on PyPI: `ortools 9.15.6755`, uploaded 2026-01-14. Wheels for cp39 to cp314, `manylinux_2_27_x86_64.manylinux_2_28_x86_64`, 29.8 MB each.
- Dependencies: `absl-py>=2.0.0, numpy>=2.0.2, pandas>=2.0.0, protobuf<6.34,>=6.33.1, typing-extensions>=4.12, immutabledict>=3.0.0`. pandas and numpy come along whether you use them or not.
- Installed size in my venv (macOS arm64, so indicative only): ortools 67 MB, numpy 34 MB, pandas 81 MB; whole venv 205 MB. Irrelevant against a 5 GB image budget.
- Licence: Apache License 2.0. LICENSE grants a licence "to reproduce, prepare Derivative Works of, publicly display, publicly perform, sublicense, and distribute the Work".
- Likely to change: GitHub issue 5141 is milestoned for "v10.0", so a major release may land during the build. Pin `ortools==9.15.6755` in the lock file.

### 3.2 Determinism

From `sat_parameters.proto`:

- `num_workers`: default 0, "A value of 0 means the solver will try to use all cores on the machine." So it must be set explicitly.
- `random_seed`: default 1. "At the beginning of each solve, the random number generator used in some part of the solver is reinitialized to this seed."
- `max_deterministic_time`: "Maximum time allowed in deterministic time to solve a problem. The deterministic time should be correlated with the real time used by the solver, the time unit being as close as possible to a second."
- `interleave_search`: "Experimental. If this is true, then we interleave all our major search strategy and distribute the work amongst num_workers. The search is deterministic (independently of num_workers!)".
- `share_linear2_bounds`: "Warning: This currently non-deterministic." Leave at default (false).

Recipe:

```python
def make_solver(profile):
    s = cp_model.CpSolver()
    s.parameters.random_seed = 42
    if profile == "L1":                       # tiny model, proves optimality in ms
        s.parameters.num_workers = 1
        s.parameters.max_deterministic_time = 5
    elif profile == "L2" or profile == "RELAX":
        s.parameters.num_workers = 4
        s.parameters.interleave_search = True  # deterministic parallel
        s.parameters.max_deterministic_time = 2 if profile == "L2" else 10
    elif profile == "EXPLAIN":                # feasibility only, see 3.4
        s.parameters.num_workers = 1
        s.parameters.cp_model_presolve = False
        s.parameters.max_deterministic_time = 5
    return s
```

Plus, outside the solver:

- Build the model in a canonical order (courses sorted by code, semesters ascending). Variable order affects search.
- Integer coefficients only.
- Never use `max_time_in_seconds` as the stopping rule. A wall-clock cut-off returns whatever was best at that instant, which depends on machine load.
- Make the optimum unique (3.3) so that any run that proves OPTIMAL returns the same plan.
- Cache: `plan_id = sha256(profile facts + evidence summary + overrides + KB version + planner version)`. Same inputs return the stored plan without solving. Any admin edit changes the hash, which is also the re-processing trigger the organisers ask for.
- Run the persona suite inside the Docker image. Results are reproducible on one platform and build; I have no evidence they are bit-identical between arm64 laptops and the amd64 judge box.

### 3.3 Soft constraints and lexicographic objectives

- CP-SAT has one linear objective. `CpObjectiveProto` has no multi-objective support.
- Soft constraint = slack variable or violation Boolean with an integer weight in the objective.
- Lexicographic = solve, then add `tier_k_expr <= best_k` as a hard constraint and optimise the next tier. At our L1 size each solve is 10-30 ms, so three or four passes are free.
- Tie-break as the last tier: minimise `sum(h(c,s) * x[c,s])` with `h` a 24-bit hash of the (course code, semester) pair. In my test this gave one identical plan across 1, 4 and 8 workers. A tie-break with small repeating weights did not (two different plans), so the weights must be effectively unique.

### 3.4 Infeasibility explanation

From `cp_model.proto`, on `sufficient_assumptions_for_infeasibility`: "There is also no guarantee that we return an irreducible (aka minimal subset)." and "Important: Currently, this is minimized only in single-thread and if the problem is not an optimization problem, otherwise, it will always include all the assumptions."

From `troubleshooting.md`: "Note that this set is minimized but not guaranteed to be minimal." and "be aware that solving with assumptions is not compatible with parallelism."

Open bug: google/or-tools issue 5141 (opened 2026-04-20, still open on 2026-10-28, reproduced on 9.15.6755 and 9.14.6206): with presolve on, the method can return a literal that was never passed as an assumption. A maintainer called presolve plus assumptions "best effort support". Disabling presolve gives correct cores. `keep_all_feasible_solutions_in_presolve` did not fix it for the reporter.

So the explain path must be: no objective, `num_workers=1`, `cp_model_presolve=False`, and the code must drop any returned index that is not in its own assumption map.

Official pattern (`assumptions_sample_sat.py`): `model.add(x > y).only_enforce_if(a)`, then `model.add_assumptions([a, b, c])`, then after INFEASIBLE read `solver.sufficient_assumptions_for_infeasibility()`.

The CP-SAT primer adds two caveats: "not all constraints in CP-SAT support reification" (linear ones do, which is all we need) and the solver "is stateless and always starts from scratch" (no incremental reuse between calls; irrelevant at millisecond solve times).

### 3.5 Solution hints

- `model.add_hint(var, value)` seeds the search. `repair_hint` (default false): "If true, the solver tries to repair the solution given in the hint."; `hint_conflict_limit` default 10.
- `fix_variables_to_their_hinted_value = True` turns hints into hard assignments. Primer: use it to verify a hint, and for what-if scenarios without copying the model. That is our "is the old plan still valid?" check.
- Primer caveat: presolve can make a feasible hint infeasible; `debug_crash_on_bad_hint` "only triggers in multi-worker mode".
- A hint does not make the answer stay near the old plan. The change penalty does. My test: 10 changed variables with no penalty against 4 with a penalty of 30, same hint in both.

### 3.6 Diverse alternatives

- `enumerate_all_solutions` works only "without objective", and with more than one worker "each solutions can be found more than once". Not useful for ranked options.
- Do it by hand: after the optimum, add `objective <= best + tolerance` and `sum(differences from plan 1) >= d`, solve again; repeat for a third. Three options, each 10-30 ms.

### 3.7 Other solvers (PyPI metadata read on 2026-11-12)

| Tool | Version, licence, x86_64 wheel | Unsat explanation | Optimisation | Verdict |
|---|---|---|---|---|
| OR-Tools CP-SAT | 9.15.6755, Apache-2.0, 29.8 MB | Assumptions, non-minimal core, caveats in 3.4 | Strong on integer/Boolean; single objective | Pick |
| Z3 (`z3-solver`) | 5.4.1.0 (uploaded 2026-11-11), MIT, 38.6 MB | First-class unsat cores | Has an optimiser with soft constraints; from experience slower and less predictable on weighted sums (not benchmarked here) | Runner-up |
| PuLP | 4.2.0, MIT, 0.7 MB | None native | Depends on backend | Lost. Also changed recently: "CBC is not shipped inside the PuLP package"; you now need `pulp[cbc]` (cbcbox) or HiGHS |
| HiGHS (`highspy`) | 1.16.0, MIT, 3.2 MB | No assumption interface that I know of | Good MIP | Lost: explanations would have to be built from scratch |
| MiniZinc (`minizinc` Python) | 0.10.0, MPL-2.0, wrapper only | Tooling lives in the separate MiniZinc bundle | Depends on backend | Lost: extra binary in the image and a second language to learn |
| clingo | 5.8.3, MIT, 2.0 MB | Possible via assumptions | Weak fit for weighted credit sums | Lost on team time; best fit for pure regulation logic (Hahn et al. used it) |
| CPMpy | 1.1.1, Apache-2.0, 0.4 MB, wraps OR-Tools | Ready-made `cpmpy.tools.mus` (deletion-based) | Via OR-Tools | Fallback if the hand-rolled MUS loop gives trouble |

## 4. Benchmark (synthetic, my machine)

Setup: OR-Tools 9.15.6755, Python 3.14, Apple M3. L1: 40 courses (two thirds core), 8 semesters, odd/even/both offerings, 0-2 prerequisites each, credits 6-12, semester load 18-48, 48 elective credits required, 25 skills. L2: modules of 1-3 hours, 70% with one prerequisite, priorities 1-5, blackout weeks.

| Test | Result |
|---|---|
| L1 optimise, 1 worker, 10 runs | OPTIMAL every time, one identical plan, 10-33 ms |
| L1 optimise, 4 workers default search, 6 runs | OPTIMAL every time, same objective, 5 different plans |
| L1, 4 workers + `interleave_search`, 6 runs | One identical plan, 0.39 s average |
| L1 two-stage with hashed tie-break, 1/4/8 workers | One identical plan; second stage 33 ms |
| L1 replan from semester 4 after a failed core course | No change penalty: 10 assignments differ from the old plan. Penalty 30: 4 differ. 3-12 ms |
| L1 infeasible (credit cap 20 in every semester + 6 electives rejected), 102 assumption groups | INFEASIBLE in 2-6 ms; core of 3 groups (one required course, one prerequisite, one rejection). Presolve on and off agreed here |
| Deletion-based shrink of that core | 4 solves, 10 ms, MUS of 3 |
| Relaxation with integer slack, 1 worker, 20 deterministic seconds | FEASIBLE, 8.6 s wall, best 4273 against bound 4244: optimum found but not proven |
| Same, 4 workers + `interleave_search` | OPTIMAL 4273 in 1.04 s |
| L2 300 modules x 40 weeks, 1 worker, 10 deterministic seconds | FEASIBLE, 6.4 s wall, gap 0.38%; 3 identical runs |
| Same, 30 deterministic seconds | FEASIBLE, 22.4 s wall, gap 0.16% |
| L2 100 modules x 18 weeks with optional modules, 1 worker, 5 deterministic seconds | FEASIBLE, 4.6-5.0 s wall, 1713 against bound 1688; 3 identical runs |
| Same, 4 workers + `interleave_search`, 2 deterministic seconds | FEASIBLE, 2.7-3.0 s wall, 1697 against bound 1691; 3 identical runs |
| L2 repair after weekly hours cut by 25% | No penalty: 80 of 83 kept modules moved, 17 dropped. Penalty 8 per week moved: 52 of 84 moved, 16 dropped. Dropped modules averaged priority 1.6-1.8 on a 1-5 scale |

Reading:

- L1 is trivial for the solver. Everything interactive (what-if, why-this-course, alternatives) can be a fresh solve.
- L2 does not prove optimality in a few seconds, but lands within about 0.5-1.5% of the bound and is repeatable. Run it as a background job on evidence events, not inside a chat turn.
- The 300 x 40 full-year model is 3-8 times slower than the rolling 100 x 18 one for no benefit, since weeks beyond the current semester will be replanned anyway.
- The first synthetic catalogue I generated was infeasible. The assumption core named the cause directly: a five-course prerequisite chain whose offerings alternate, which cannot fit in 8 semesters. That is the explanation feature working on a real modelling error.

## 5. Architecture

```
events (grade entered, quiz scored, hours logged, override, goal change, admin edit)
        |
        v
  trigger rules (deterministic thresholds, hysteresis)
        |
        +--> L1 semester planner  (CP-SAT, ms)  --> plan version n+1 + diff + reasons
        |         ^   |
        |         |   v
        |     verifier (pure Python, no solver)  <-- also checks every LLM reply
        |
        +--> L2 week scheduler  (CP-SAT, 2-5 s, background) --> week plan + drops + slack meter
                  |
                  +--> escalate to L1 when must-have items no longer fit
LLM: utterance -> typed intent (closed schema) ; structured result -> prose
```

### 5.1 L1: semester-level course selection

Sets: courses C (not yet passed), remaining semesters S, skills K, requirement categories G, minors M.

Variables:

- `x[c,s]` in {0,1}: course c taken in semester s.
- `take[c]` = sum over s of `x[c,s]`.
- `sem[c]` = sum over s of `s * x[c,s]` (for shift costs).
- `minor[m]` in {0,1}.
- `cov[k]` integer: covered level of goal skill k, capped at its target.
- `extra` in {0,1,2}: semesters beyond the normal duration (lets "impossible in 8" become "possible in 9" as an explicit option).

Hard constraints. Each carries `rule_id`, `owner` (institute / programme / student / system), a message template and a source reference from the KB.

| id | Constraint | Form |
|---|---|---|
| H1 | Each course at most once; passed courses excluded | `sum_s x[c,s] = take[c]`; variables for passed courses are not created |
| H2 | Offering pattern | `x[c,s] = 0` if c is not offered in the term of s |
| H3 | Prerequisite | `x[c,s] <= sum_{t<s} x[p,t]` (or 1 if p already passed). OR-group: right side sums over the alternatives |
| H4 | Co-requisite | `x[c,s] <= sum_{t<=s} x[q,t]` |
| H5 | Semester credit bounds | `Lmin_s <= sum_c cr[c]*x[c,s] <= Lmax_s`; `Lmax_s` chosen before the solve from the CGPA band and backlog status |
| H6 | Core courses | `take[c] = 1` for required c |
| H7 | Category credits | `sum_{c in g} cr[c]*take[c] >= req[g]` |
| H8 | Minor | `minor[m] = 0` if CGPA below cut-off or slots insufficient; `sum_{c in basket m} cr[c]*take[c] >= req[m]*minor[m]` |
| H9 | Online-credit cap (NPTEL/SWAYAM) | `sum_{c online} cr[c]*take[c] <= cap` |
| H10 | Slot clash, next semester only | `x[a,s1] + x[b,s1] <= 1` |
| H11 | Backlog | failed required course must be retaken at its next offering |
| S1 | Student rejects a course | `take[c] = 0` |
| S2 | Never X with Y | `x[a,s] + x[b,s] <= 1` for all s |
| S3 | Student credit cap | `sum_c cr[c]*x[c,s] <= cap_student[s]` |
| S4 | Pin | `x[c,s] = 1` |

Assumptions that must be stated in the UI: future credit caps use the current CGPA band; future offerings follow the seeded odd/even pattern; slot clashes are checked only where slot data exists.

Soft objective, minimised. Top tiers solved lexicographically, the rest as one weighted sum.

| Tier | Term | Suggested weight |
|---|---|---|
| 1 | Extra semesters | lexicographic first |
| 2 | Goal skill gap: `sum_k imp[k] * (target[k] - cov[k])` | lexicographic second (or 1000 per unit) |
| 3 | Lateness of goal-relevant courses past the milestone semester (for example placement season) | 60 per course-semester late |
| 3 | High-blocking courses late: `block[c] * sem[c]` | 8 |
| 3 | Overload: max semester load, and number of courses flagged hard-for-this-student in one semester above 2 | 3 per credit of max load; 40 per extra hard course |
| 3 | Preference match, scaled by evidence reliability (assessed 1.0, grades 0.8, self-declared 0.3) | 20 x reliability |
| 3 | Change against previous plan (5.4) | 40 / 25 / 15 / 10 by distance in semesters |
| 4 | Hashed tie-break | last pass |

These weights are starting values. Tune them on the persona suite: for each weight, check that the plan reacts to the trigger it is meant to react to and does not react to noise.

Goal outside the curriculum (GATE, civil services, startup): only `imp[k]` and `target[k]` change. Same model, which is what the organisers asked for.

"Completed" against "proficient": a passed course is never rescheduled in L1. If assessed mastery of one of its skills is below the bar, that skill's gap stays open and is closed in L2 with remedial modules, or in L1 by an elective that also covers the skill.

### 5.2 L2: week-level study schedule

Horizon: the current semester's weeks, re-solved on events. Items: learning modules for goal skills, remedial modules, practice sets, quizzes, project checkpoints, review tasks. Long resources are split into chunks of at most 3 hours when the KB is built.

Variables: `y[i,w]` in {0,1}; `present[i]` in {0,1} (1 for must-have items); `week[i] = sum_w w*y[i,w]`; `peak` = max weekly hours.

Hard constraints:

- `sum_w y[i,w] = present[i]`.
- Capacity: `sum_i hours[i]*pace[i]*y[i,w] <= cap[w]`. `cap[w]` = declared weekly hours minus a reserve; 0 in exam blackout weeks (or a small review-only allowance).
- Precedence: `week[i] >= week[p]` when both present; `present[i] <= present[p]`.
- Deadlines for milestone-linked items: `week[i] <= due[i]`.
- Quiz follows its module: `0 <= week[q] - week[i] <= 1`.
- Spaced review windows: `lo_r <= week[r] - week[i] <= hi_r`, for example reviews at +1, +3 and +7 weeks with a one-week tolerance.
- Freeze: items in the current and next week keep their week unless infeasible.

Objective: `sum_i prio[i]*week[i]` (important things early) + `200*prio[i]*(1-present[i])` (drop penalty) + `5*peak` + `8*|week[i] - prev_week[i]|`.

`pace[i]` is a per-skill-family multiplier from logged time against estimated time (exponentially smoothed, clamped to 0.7-2.0). This is how "time spent" changes the plan.

`prio[i]` = goal importance of the skill x current gap, bucketed 1-5. Must-have items (the backbone of the goal) are not optional.

### 5.3 Adaptation without endless reshuffling

This answers the "I cannot keep adjusting DSA every week before placements" worry.

- The horizon is anchored to a fixed milestone date. The plan carries explicit slack: `slack = capacity until the milestone - hours of all present items`.
- Adaptation spends slack first. When slack hits zero the solver drops optional items by priority (the benchmark dropped priority 1.6-1.8 items first).
- When must-have items no longer fit, L2 returns INFEASIBLE and the system says so. It moves the student to a "goal at risk" state and offers a fixed set of choices, each a solved plan: more hours per week (the minimum needed is itself a solve: minimise `peak` with all must-have items present), a narrower goal, a later milestone, or a different goal.
- Triggers are thresholds, not every data point: quiz mastery below the bar; a topic missed twice; logged hours under 60% of plan for two consecutive weeks; pace multiplier changed by more than 25%.
- At most one L2 replan per week from behaviour signals, plus immediate replans for explicit requests and admin edits. L1 replans only on grades, goal change, overrides, catalogue edits, or L2 escalation.

### 5.4 Stability

1. Check the old plan against the new facts (verifier, or solve with `fix_variables_to_their_hinted_value`). If it is still valid and its objective is within a tolerance of the new optimum (say 5%), keep it and say "no change needed".
2. Otherwise re-solve with the change penalty and the old plan as hint.
3. Penalty, L1: for each course, `w_drop` if it was planned and now is not, `w_add` if new, `w_shift * |sem[c] - sem_prev[c]|` if moved; weights larger for near semesters. Simplest linear form when the old value is a constant: cost `(1 - x)` where the old plan had 1, cost `x` where it had 0.
4. Hard freeze: the registered semester in L1, the current and next week in L2.
5. Store each plan version with its input hash, the trigger event, and the diff. "How did my plan change and why" is a table lookup.

### 5.5 Infeasibility explanation and best valid alternative

Step 1, pre-checks, each with its own message:

- Total required credits against the sum of semester maxima.
- Longest prerequisite chain of each required course against remaining semesters, with offering parity.
- A rejected course that is required, or is the only prerequisite route to a required course.
- A minor whose cut-off the student does not meet.

Step 2, solver core: build the feasibility-only model, one assumption literal per rule group (for example `prereq:A->B`, `student_credit_cap:sem5`), solve with the EXPLAIN profile, map indices to names, discard unknown indices.

Step 3, shrink:

```python
def shrink(core):                      # deletion-based MUS
    core = sorted(core, key=owner_rank)  # institute rules tried first, student rules last
    for g in list(core):
        trial = [h for h in core if h != g]
        if is_infeasible(trial):       # one EXPLAIN solve, ms
            core = trial
    return core
```

Step 4, render: each group has a template filled from the KB, for example "You asked not to take {code}. {code} is the only prerequisite for {code2}, which is required for your degree ({rule ref})." The LLM may rephrase; the reply is checked to contain only the course codes in the facts list.

Step 5, best valid alternative: institute and programme rules stay hard. Student-owned rules get slack: an integer for caps (credits above the cap), a Boolean for rejections and pins. Minimise weighted slack first (a rejection costs more than a few credits over a cap; the student's stated ranking overrides these defaults), then the normal objective. Produce up to three options from different families: relax caps only; un-reject the fewest courses; add a semester. Each is shown with what it costs. If institute rules alone are infeasible, that is a data error: block the plan and flag it on the admin page.

The same machinery answers "why can't I take X next semester?" (assume `x[X, next] = 1`, read the core) and "why was Y recommended?" (re-solve with `take[Y] = 0`, report which objective terms got worse and by how much).

### 5.6 How overrides enter

| Utterance | Typed intent | Model effect | Owner |
|---|---|---|---|
| "I don't want that course" | `reject_course(code)` | S1 | student |
| "Never X and Y in the same semester" | `not_together(a, b)` | S2 | student |
| "Max N credits" (optionally a semester) | `credit_cap(n, sem?)` | S3 | student |
| "I want X in semester s" | `pin(code, sem)` | S4 | student |
| "Only N hours a week now" | `weekly_hours(n)` | L2 capacity | student |
| "I'd rather aim for Z" | `goal_change(goal_id)` | new `imp`, `target` | student |

Rules: codes must exist in the KB or the system asks again; every override is stored with timestamp and source and stays until withdrawn; overrides are hard by default and are the only rules the relaxation step may loosen; the student can mark one as "prefer" to make it soft from the start.

## 6. Build order for 4-6 people, 3-4 weeks

1. Days 1-3: rule schema in the KB (each rule a row with id, owner, parameters, template, source). Verifier in plain Python. Persona golden-file harness.
2. Days 3-7: L1 model with H1-H7, S1-S4, tiers 1-3, determinism recipe, plan cache.
3. Days 7-10: explanation path (pre-checks, assumptions, shrink, templates) and the relaxation step.
4. Days 10-14: L2 with optional modules, triggers, slack meter, escalation.
5. Days 14-18: stability (versioning, diff, change penalty), why-this-course, what-if.
6. Remaining: minors, online-credit cap, slot clashes, weight tuning on personas.

Cut first if short of time: slot clashes, diverse alternatives, review windows in L2 (fall back to fixed offsets).

## 7. Ideas that may set the entry apart

- A constraint certificate shown with every plan: each rule, pass/fail, and margin ("credits 39 of 42"), produced by the verifier, not the LLM.
- "Why not" answers from unsat cores, in milliseconds, with KB citations.
- A feasibility margin for the goal: minimum weekly hours needed to reach the milestone against the student's actual average. This is the interest-against-evidence gap as one number.
- Backlog triage by blocking factor.
- Counterfactual recommendations: "this elective is here because removing it loses two goal skills".
- Golden-plan regression tests over 50-100 personas, run in the Docker image, with a violation count of zero as a published metric.

## 8. Risks and open questions

- Cross-platform determinism is untested. Single-worker and interleaved runs repeated exactly on one machine; nothing here shows arm64 and amd64 give the same plan.
- `interleave_search` is labelled "Experimental" in the proto.
- Issue 5141 may be fixed or may change behaviour in v10.0. Keep the "discard unknown indices" guard and a unit test with a known core.
- L2 timing was measured on an M3. On a slower shared amd64 CPU, 2 deterministic seconds may take 5-10 s of wall time. It must be a background job.
- Weights are untuned guesses.
- Real institute rules may not be linear (for example CGPA-dependent caps in future semesters). The plan assumes the current band; a grade change triggers a replan.
- The relaxation model was the slowest L1-family solve (1 s parallel, more than 8 s single worker without a proof). Keep slack families small.
- Several older papers are confirmed by metadata only; open them before quoting their content in the report.

## 9. URLs

Papers
- https://arxiv.org/abs/2402.01622
- https://arxiv.org/abs/2406.04520
- https://arxiv.org/abs/2305.15771
- https://arxiv.org/abs/2206.10498
- https://arxiv.org/abs/2402.01817 and https://proceedings.mlr.press/v235/kambhampati24a.html
- https://arxiv.org/abs/2405.20625
- https://arxiv.org/abs/2404.11891 and https://aclanthology.org/2025.naacl-long.176/
- https://arxiv.org/abs/2408.04528
- https://arxiv.org/abs/1811.09676
- https://arxiv.org/abs/1512.09176
- https://arxiv.org/abs/1812.10078
- https://arxiv.org/abs/1905.12470
- https://arxiv.org/abs/2303.11712
- https://doi.org/10.1007/978-3-540-24662-6_13
- https://doi.org/10.1007/11593577_8
- https://doi.org/10.1016/j.ejor.2021.05.004 and https://doi.org/10.1016/j.ejor.2009.11.005
- https://doi.org/10.1002/cae.22299
- https://doi.org/10.1016/j.dss.2015.03.002
- https://doi.org/10.1145/2037661.2037665
- https://doi.org/10.1016/j.knosys.2020.105618
- https://doi.org/10.1016/j.eswa.2020.113596
- https://doi.org/10.1007/s10817-007-9084-z

Tools and docs
- https://pypi.org/project/ortools/
- https://raw.githubusercontent.com/google/or-tools/stable/LICENSE
- https://raw.githubusercontent.com/google/or-tools/stable/ortools/sat/sat_parameters.proto
- https://raw.githubusercontent.com/google/or-tools/stable/ortools/sat/cp_model.proto
- https://raw.githubusercontent.com/google/or-tools/stable/ortools/sat/docs/troubleshooting.md
- https://raw.githubusercontent.com/google/or-tools/stable/ortools/sat/samples/assumptions_sample_sat.py
- https://github.com/google/or-tools/issues/5141
- https://d-krupke.github.io/cpsat-primer/parameters.html
- https://cpmpy.readthedocs.io/en/latest/unsat_core_extraction.html
- https://pypi.org/project/z3-solver/ and https://raw.githubusercontent.com/Z3Prover/z3/master/LICENSE.txt
- https://pypi.org/project/clingo/ and https://raw.githubusercontent.com/potassco/clingo/master/LICENSE.md
- https://pypi.org/project/PuLP/ and https://raw.githubusercontent.com/coin-or/pulp/master/LICENSE
- https://pypi.org/project/highspy/
- https://pypi.org/project/minizinc/
- https://pypi.org/project/cpmpy/
- https://curricularanalytics.github.io/CurricularAnalytics.jl/latest/
