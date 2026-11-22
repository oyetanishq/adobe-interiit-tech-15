# Adapting under a fixed deadline: slippage, triage, and when to renegotiate the goal

Research notes, 2026-11-12. Track: deadline-aware replanning policy.

## 0. Research conditions and what was actually verified

- The session-wide WebSearch budget ran out after the first 7 searches. Remaining verification was done by opening known primary URLs
  directly (publisher pages, PDFs, Crossref and Semantic Scholar metadata records by DOI, LICENSE files). No search-engine workaround was used.
- Could NOT open: earnedschedule.com (Lipke primary documents, HTTP 502 on three attempts); Crossref records for Vanhoucke and Vandevoorde 2007,
  Leach 1999, Kelley and Walker 1959 (HTTP 429); agile Monte Carlo forecasting sources (Magennis) and the Reinertsen book (never reached).
  Items resting on those are marked lower confidence below.
- One search result page (cavac.at, a wiki mirror) carried an embedded instruction unrelated to the topic. It was ignored and the page is not used.

### The single most important literature finding

**Ariely and Wertenbroch (2002), "Procrastination, Deadlines, and Performance: Self-Control by Precommitment", Psychological Science 13(3):219-224
is RETRACTED.** PubMed record 12009041 carries "Retracted article" and links the notice: Psychol Sci. 2026 Sep;37(9):665,
doi 10.1177/09567976261488042. A direct replication (Hyndman and Bisin, Psychological Science 2026, doi 10.1177/09567976261460772) found
deadline structure had a negligible effect: errors F(2,121)=0.18, p=.835; days late F(2,121)=0.35, p=.703; payment F(2,121)=0.22, p=.806;
N=124 across three conditions. "Evenly spaced deadlines, externally imposed ... did not stand out for their effectiveness."

Consequence: this is the paper every competing team will cite to justify "evenly spaced external deadlines beat self-set ones". Do not cite it
as support. Cite the retraction and the replication instead, and justify milestones as MEASUREMENT points for the forecaster, not as a
self-control device. That is both more honest and a visible differentiator in front of judges.

## 1. The principle that answers the team's question

"We cannot keep pushing work or dropping topics forever" is solved by fixing which variable is allowed to move:

- **Time is fixed** (the deadline D, e.g. the start of the placement season).
- **Capacity is bounded** (the student's weekly hours, with a hard cap).
- **Scope is the only free variable, and it is finite and pre-ranked.**

This is time-boxing as in DSDM: "typically no more than 60% Must Have effort" and "typically around 20% Could Have effort" as contingency;
a Must Have is defined by the test "Without this would we cancel the project/increment?"
(https://www.agilebusiness.org/dsdm-project-framework/moscow-prioritisation.html).

Because every rung of the ladder draws on a finite budget (buffer weeks, compression hours, the Could pool, the Should pool), adaptation
provably terminates: after the pools are empty the only remaining move is to renegotiate the goal or the date, and the system says so.
Rescheduling is therefore never "infinite"; it is a monotone walk down a ladder with four rungs.

## 2. Data model the policy needs (all deterministic, all in code)

Per goal:
- `deadline D` (date), `consolidation window C` (default 2 weeks before D reserved for timed mocks and review; never schedulable for new content),
  `scope freeze` date (default D - 8 weeks: no NEW topics may enter the plan after this) and `content freeze` (D - C).
- Required skills S with target mastery m*_s and a MoSCoW class per (goal, skill): Must / Should / Could. Stored in seed data, not decided by the LLM.
- Goal value v_s per skill (integer 1-10, seed data) used for value-density ordering.

Per plan item i (module, exercise set, checkpoint, review):
- effort estimate e_i (hours; from KB metadata, p50, no padding), skill(s) covered, prerequisite edges, class inherited from skill,
  status (planned / done / demonstrated / deferred n times / parked), deferral_count.

Per student:
- capacity calendar cap[w] = hours available in week w (declared; zero in mid-sem and end-sem exam weeks; reduced in heavy-credit semesters).
- h_max = declared maximum sustainable weekly hours (hard cap for compression).
- observed weekly earned effort a[w] (hours of plan content DEMONSTRATED, i.e. module completed AND checkpoint passed; "done" alone earns nothing).
- pace multiplier k = median(actual_time_i / e_i) over completed items (shrunk toward 1.0 until 5 items exist).
- evidence source and reliability on each number (declared hours are weak; logged and assessed are strong).

## 3. The five numbers computed at every review

### 3.1 Latest start date and point of no return (CPM backward pass)
Critical path method: forward pass gives earliest dates, backward pass from the deadline gives latest finish LF and latest start LS; slack = LS - ES.
(Kelley and Walker 1959, "Critical-path planning and scheduling", Proc. Eastern Joint Computer Conference - metadata not re-verified this session.)

Resource-constrained version used here (as-late-as-possible, ALAP):

```
def alap(items, cap, D, C, pace):
    # items: topologically sorted, prerequisites first; schedule in REVERSE order
    t = D - C                      # last usable week index
    free = dict(cap)               # remaining hours per week
    for i in reversed(topo_order(items)):
        need = items[i].effort * pace
        w = min(t, min(LS[j] for j in successors(i)) if successors(i) else t)
        while need > 0:
            take = min(need, free[w]); free[w] -= take; need -= take
            if need > 0: w -= 1
        LS[i] = w                  # latest start week of item i
    return LS
```

- `PNR_soft(s)` = min LS over the unfinished prerequisite closure of skill s, computed with cap[w] = observed median velocity.
- `PNR_hard(s)` = same with cap[w] = h_max * eta, where eta = earned hours / logged hours (efficiency).
- today > PNR_soft(s): skill s can no longer be reached at current pace -> compress or descope.
- today > PNR_hard(s): skill s cannot be reached even at maximum sustainable effort -> if s is Must, renegotiate (Level 3) immediately.

### 3.2 Buffer consumption (Critical Chain)
Goldratt (1997, Critical Chain): remove per-task safety, schedule tasks at aggressive (about 50 percent confidence) estimates, pool the safety
into one project buffer at the end; monitor buffer consumption versus chain completion on a fever chart.
Opened source (secondary): https://en.wikipedia.org/wiki/Critical_chain_project_management - "the difference between the 'safe' durations and the
50% durations"; "The date at the end of the project buffer is given to external stakeholders as the delivery date"; "If the rate of buffer
consumption is low, the project is on target"; when it "exceeds some critical value", alternative plans "need to be implemented".
Zone boundaries are not standardised ("set based on experience" per practitioner sources), so the numbers below are OUR defaults.

```
buffer_total   = max(2 weeks, 0.25 * usable_weeks_to(D - C))        # default, tune on personas
chain_done_pct = earned_effort(Must+Should) / total_effort(Must+Should)
buffer_used_pct= (forecast_finish - planned_finish) / buffer_total    # clipped to [0, 1.5]
green  if buffer_used_pct <= 0.15 + 0.50 * chain_done_pct
red    if buffer_used_pct >  0.30 + 0.70 * chain_done_pct
yellow otherwise
```
Rule: new work may never be scheduled INTO the buffer. The buffer is only consumed by slippage.

### 3.3 Earned schedule SPI(t) and forecast finish
Earned Schedule (Lipke 2003, "Schedule is Different", The Measurable News): ES = the time at which the planned cumulative value equals the value
earned now; SV(t) = ES - AT; SPI(t) = ES / AT; IEAC(t) = PD / SPI(t), long form IEAC(t) = AT + (PD - ES) / PF(t).
Why not the classic SPI = EV/PV: "When a project is completed, its SV is always 0 and SPI is always 1, even if the project was delivered
unacceptably late" (https://en.wikipedia.org/wiki/Earned_schedule, opened). Vanhoucke and Vandevoorde (JORS 58, 2007) simulated PV, earned-duration
and earned-schedule forecasts and report ES the best on average (working-paper page opened; journal record not).
Formulas come from search-result extracts of Lipke's own documents; earnedschedule.com returned 502 so they were not re-read at source.

```
ES    = week index t* such that planned_cumulative[t*] == earned_now (linear interpolation inside the week)
SPI_t = ES / AT                       # AT = weeks elapsed since baseline
finish_forecast = baseline_start + planned_duration / SPI_t
```

### 3.4 Probability of readiness at the deadline (seeded bootstrap)
```
def p_ready(remaining_must_effort, weeks_left, velocity_history, pace_samples, cap, seed, n=2000):
    rng = numpy.random.default_rng(seed)       # seed = hash(student_id, plan_version, evidence_count) -> deterministic
    hits = 0
    for _ in range(n):
        need = remaining_must_effort * rng.choice(pace_samples)          # effort uncertainty
        done = sum(min(rng.choice(velocity_history), cap[w]) for w in weeks_left)   # velocity uncertainty
        hits += done >= need
    return hits / n
```
- velocity_history = last 6-8 weekly earned-effort values; with fewer than 4 real weeks, pad with the archetype prior
  (declared hours x 0.6) so a new student does not get a falsely confident forecast.
- Same seed and same evidence give the same number on every re-run (organiser requirement on consistency).
- Output the 10/50/90 percentile finish dates for the fan chart.
- Unit-test oracle: normal approximation P = Phi((W*mean_v - R) / (sd_v * sqrt(W))).
- Sources: Monte Carlo schedule-risk analysis is standard in CCPM/PERT literature (Hoel and Taylor 1999 cited on the CCPM page); the agile
  "throughput Monte Carlo" sources were NOT opened this session. Thresholds 0.80 / 0.50 are design defaults, not literature values.

### 3.5 Readiness at the deadline including forgetting
Mastered-early skills decay. Half-life regression (Settles and Meeder, ACL 2016, pp. 1848-1858; PDF opened): reduces recall-prediction error
"by 45%+ compared to several baselines" and improved daily engagement "by 12% in an operational user study". Model form (section 3.3 of the
paper, not re-read this session): p = 2^(-delta/h), h = 2^(theta . x).
Simplified deterministic version for us: h_s starts at 7 days, doubles on each passed spaced review, halves on a failed one;
projected recall at D is p_s(D) = 2^(-(D - last_review_s)/h_s). Readiness(D) = sum_s w_s * [m_s >= m*_s] * p_s(D) / sum_s w_s.

Review spacing rule (Cepeda, Vul, Rohrer, Wixted, Pashler 2008, Psychological Science; PDF opened; >1,350 participants):
optimal gap "declined from about 20 to 40% of a 1-week test delay to about 5 to 10% of a 1-year test delay". Interpolated optimal gaps for
recall: about 3, 8, 12, 27 days for retention intervals of 7, 35, 70, 350 days (43%, 23%, 17%, 8%).
Rule: schedule the review of a mastered Must skill at gap = clamp(0.15 * days_until_D, 3, 28) days. Reviews are plan items and are NEVER dropped.

## 4. The escalation ladder

Trigger metrics: zone (3.2), SPI_t (3.3), P = p_ready on the current scope (3.4), PNR (3.1). Soft triggers must hold at two consecutive weekly
reviews before escalating (hysteresis); hard events escalate immediately.

| Level | Name | Enter when | What the system may do | Budget / cap | Student consent |
|---|---|---|---|---|---|
| 0 | Absorb | slip this week, zone green, SPI_t >= 0.90, P >= 0.80 | move missed items into slack and buffer; no scope or load change | carry-over <= 30% of next week's capacity; an item may be deferred at most 2 times | none, one-line notice |
| 1 | Compress | zone yellow for 2 reviews, or 0.75 <= SPI_t < 0.90, or 0.50 <= P < 0.80, or any item deferred a 3rd time | re-sequence critical-first; swap to a shorter KB resource covering the same skill; offer test-out on a skill via a short quiz; ask for extra hours | load <= h_max; at most +25% over baseline for at most 3 consecutive weeks; reviews and consolidation untouched | needed for extra hours |
| 2 | Descope | zone red for 2 reviews, or SPI_t < 0.75, or P < 0.50 after compress, or a Should/Could item is past PNR_soft | park Could items, then Should items, lowest value-density first, until P(remaining scope) >= 0.80 | only Could and Should pools; Must and degree requirements untouchable | confirm; student may override and keep an item (recorded as a student decision, forecast shown) |
| 3 | Renegotiate | P(Must-only at h_max) < 0.50, or a Must skill past PNR_hard, or Could+Should pools empty and still red, or mastery flat across 3 checkpoints on a Must skill (interest-evidence gap) | compute and present options: later target window; narrower goal variant; more capacity inside the rules (e.g. lighter credit load next term); adjacent goal | new baseline, buffer reset, plan version bumped | student chooses; system never silently changes the goal |

De-escalation: step down one level only after two consecutive reviews satisfy the lower level's conditions with a margin
(exit thresholds P >= 0.85 for level 0, P >= 0.60 to leave red). Parked items re-enter in reverse order (highest value-density first) when
zone is green for 2 reviews AND free capacity exists before their PNR_soft. This is the "strong mid-semester quiz" branch of the persona demo.

Hard events (bypass hysteresis, replan now): failed course or backlog entered; goal or deadline changed; admin edit to profile, scores or KB that
touches a plan item; a Must skill crossing PNR_hard; semester grades entered; a registration or course-drop window opening.

### What is never dropped
1. Degree-mandatory courses, credit minimums and every institute rule (hard constraints, not priorities).
2. Must-class skills of the active goal and their prerequisite closure.
3. Checkpoint assessments (without evidence the forecast is blind and mastery cannot be claimed).
4. Spaced reviews of already-demonstrated Must skills (Cepeda 2008; dropping them converts the plan into cramming).
5. The consolidation window (timed mocks, mock interview, project demo) - goal-level mastery is shown there.
6. The student's own hard constraints: h_max, exam-week blackouts, courses-not-together preferences.

### Descope ordering (value density with prerequisite closure)
WSJF: "relative cost of delay divided by the relative job duration"; cost of delay from "user and business value, time criticality, risk
reduction and/or opportunity enablement" (https://framework.scaledagile.com/wsjf, opened; attributed there to Reinertsen).
```
density(i)   = goal_value(i) / remaining_effort(i)                 # used to choose what to PARK (lowest first)
urgency(i)   = 1 / max(1, slack_weeks(i))
wsjf(i)      = (goal_value(i) + urgency(i) * U + unlocks(i) * R) / remaining_effort(i)   # used to ORDER what stays
park rule    : never park an item that a retained item depends on; parking an item parks its dependants in the same class or lower
```
Greedy on density is optimal for the fractional knapsack and within one item of optimal for 0/1 at this size (n < 100); it yields an ordered,
explainable drop list. An exact 0/1 solve (OR-Tools CP-SAT, Apache-2.0) is the runner-up.

## 5. Planning horizon, cadence, churn

Receding-horizon (model predictive control) pattern: optimise over a horizon, execute only the first step, re-measure, re-optimise
(Mayne, Rawlings, Rao, Scokaert 2000, Automatica 36(6):789-814, "Constrained model predictive control: Stability and optimality" - metadata verified).

| Horizon | Granularity | Mutability |
|---|---|---|
| Current week | concrete tasks: module, resource link, quiz, hours | FROZEN to automatic changes (student or hard event only) |
| Weeks 2-3 | concrete tasks | repair only (shift within slack) |
| Weeks 4-8 | module per week | free to re-sequence |
| Rest of semester | skill milestones per month + checkpoint dates | free |
| Later semesters | course codes per semester, credit totals, minors | changes only at registration / drop windows or hard events |

Freezing justification: Sridharan, Berry, Udayabhanu (1987, Management Science 33(9):1137-1149): simulation shows freezing up to 50% of the
planning horizon has only a small effect on cost. Freezing week 1 of a detailed window of 2-3 weeks is inside that bound.

Repair before replanning: Fox, Gerevini, Long, Serina (ICAPS 2006, pp. 212-221; PDF opened). Definition 2: "the difference between pi0 and pi1,
D(pi0, pi1), is the number of actions that appear in pi1 and not in pi0 plus the number of actions that appear in pi0 and not in pi1."
Result: repair "achieves more stability than replanning and can produce repaired plans more efficiently".
```
churn = D(old_plan[next 4 weeks], new_plan[next 4 weeks]) / len(old_plan[next 4 weeks])
Level 0-1: require churn <= 0.25, else keep the old plan and raise the level at the next review.
Level 2-3: exempt, but the diff is shown item by item and stored as a plan version.
At most ONE automatic plan-version bump per week from soft triggers.
```

Cadence: weekly review (fixed day) computes the five numbers and walks the ladder; event triggers run a repair pass immediately.
An admin edit is an event trigger, which satisfies "any admin edit must trigger re-processing".

## 6. Education-specific evidence and what it changes

| Evidence | Verified result | Design consequence |
|---|---|---|
| Hyndman and Bisin 2026 (replication), Ariely and Wertenbroch 2002 retracted | deadline structure had negligible effect, N=124 | milestones are measurement points; do not sell imposed deadlines as a cure for procrastination |
| Bisin and Hyndman, NBER w19874 / Games and Economic Behavior 2020 | strong demand for self-imposed deadlines; students partly naive about future self-control (abstract page; no numbers there) | let the student set intermediate dates, but compute PNR independently and show the gap |
| Baker, Evans, Li, Cung 2019, Research in Higher Education 60(4):521-552 | scheduling nudge: +0.341 SD on the first quiz, fades, about -0.3 SD in week 5 (10% level), no course-grade effect; 157 randomised | a one-off "make a schedule" prompt is not adaptation; the weekly re-forecast is the product |
| Crede, Roch, Kieszczynka 2010, Review of Educational Research 80(2):272-295 | attendance vs class grade rho=.44 (k=69, N=21,195); vs GPA rho=.41 (k=33, N=9,243); mandatory policy d=.21 | missed class hours are a leading indicator: convert each missed hour into a catch-up item and lower the velocity prior; correlational, so never state it as a grade prediction |
| Cepeda et al. 2008 | optimal review gap about 10-20% of time to the test for delays of 1-2 months | compression may add hours but may not delete reviews; reserve the consolidation window |
| Buehler, Griffin, Ross 1994, JPSP 67(3):366-381 | planning fallacy (metadata verified; numbers not re-read) | plan at 75% of declared hours; learn the pace multiplier from logged time rather than trusting estimates |
| Arnold and Pistilli 2012 (LAK), Macfadyen and Dawson 2010 (Computers and Education) | traffic-light early warning from activity data (metadata verified only; Course Signals retention claims were later disputed) | use the green/yellow/red idiom for status; do not cite retention-gain numbers |
| Wrosch, Scheier, Miller, Schulz, Carver 2003, PSPB | goal disengagement and goal reengagement both associated with higher well-being, and they interact | deliver "this goal is out of reach by this date" together with computed alternatives, never alone |
| Gollwitzer and Sheeran 2006, Adv. Exp. Soc. Psych. 38:69-119 | implementation intentions meta-analysis (metadata verified; effect size not re-read) | recovery items phrased as "when X, I will do Y" slots, optional nicety |

## 7. How to tell the student (template driven, LLM only paraphrases)

The replan engine emits a structured record; the LLM turns it into prose and may not add facts:
```
{ "level": 2, "triggers": ["zone=red x2", "SPI_t=0.71", "P=0.44"],
  "before": {"P": 0.44, "finish_p50": "2027-09-14", "buffer_used": 0.82},
  "after":  {"P": 0.83, "finish_p50": "2027-07-20", "buffer_used": 0.41},
  "parked": [{"item": "<module id>", "class": "Could", "reason": "lowest value density", "re_entry": "green x2 and 6 free hours before <date>"}],
  "kept_never_dropped": ["<skill ids>"], "options": [], "churn": 0.18, "plan_version": 7 }
```
Message rules:
1. Lead with the verdict and the number: "At your last 6 weeks' pace, about 4 in 10 simulated futures finish the Must list by 20 July."
2. Say what changed, in a diff: moved N, parked M, added K. Name each parked item and its re-entry condition.
3. Say what did not change and why (the never-dropped list).
4. At level 3, show a table of options with P for each, computed by the same forecaster. No option is pre-selected.
5. Always state the evidence base ("based on 6 weeks of logged study and 4 quiz results"); with fewer than 4 weeks say the forecast is provisional.
6. Never soften a red verdict into encouragement without the number; never present a forecast as certain.

## 8. Semester-scale version of the same ladder

- Level 0-1 inside a semester: weekly plan only.
- Level 2 at a registration window: swap a goal elective for a lighter one, or move a Could course to a later semester, subject to offerings, prerequisites and credit limits.
- Level 3 across semesters: backlog cleared first (degree requirement is a Must), goal variant changed, or target window moved to the next cycle.
- A backlog is a hard event: it inserts a Must item with a fixed re-offer semester and consumes capacity; rerun ALAP; expect an automatic level 2 or 3.

## 9. Persona tests (deterministic invariants for 50-100 profiles)

For every persona and every simulated week assert:
1. No Must item or degree requirement is ever parked.
2. Planned hours in any week <= cap[w] at level 0, <= h_max at level 1+.
3. Nothing is scheduled inside the buffer or the consolidation window.
4. Level changes by at most one step per weekly review unless a hard event fired.
5. churn <= 0.25 at levels 0-1.
6. Same inputs produce byte-identical plan and forecast (seeded).
7. Termination: with zero velocity the persona reaches level 3 within a bounded number of weeks and the plan stops mutating.
8. Paired runs: same persona with strong vs weak mid-semester quiz ends in different levels and the diff is explainable from the trigger list.
9. Near-cutoff personas: an eligibility rule failing flips the affected plan item to infeasible and produces the best valid alternative.

## 10. Build estimate (4-6 students, 3-4 weeks)

| Piece | Effort |
|---|---|
| ALAP/PNR + earned schedule + buffer zone (pure Python, networkx for the DAG) | 3 person-days |
| Seeded bootstrap forecast + fan chart data | 1.5 person-days |
| Ladder state machine with hysteresis, deferral counters, churn guard, plan versions | 3 person-days |
| Explanation record + templates + plan diff view | 2 person-days |
| Persona simulator + invariant tests | 3 person-days |
| MoSCoW/value tagging of 20-30 skills for 2-3 goals (seed data) | 1 person-day |

## 11. Sources opened

- https://pubmed.ncbi.nlm.nih.gov/12009041/ (retraction flag, abstract)
- https://journals.sagepub.com/doi/full/10.1177/09567976261460772 (replication)
- https://www.evullab.org/pdf/CepedaVulRohrerWixtedPashler-PS-2008.pdf
- https://www.nber.org/papers/w19874
- https://link.springer.com/article/10.1007/s11162-018-9521-3
- https://api.crossref.org/works/10.3102/0034654310362998 ; https://wviechtb.github.io/metadat/reference/dat.crede2010.html
- https://cdn.aaai.org/ICAPS/2006/ICAPS06-022.pdf ; https://pureportal.strath.ac.uk/en/publications/plan-stability-replanning-versus-plan-repair/
- https://api.crossref.org/works/10.1287/mnsc.33.9.1137
- https://api.crossref.org/works/10.1016/S0005-1098(99)00214-9
- https://api.crossref.org/works/10.1016/j.ijproman.2008.02.009 (Lipke, Zwikael, Henderson, Anbari 2009)
- https://en.wikipedia.org/wiki/Earned_schedule ; https://econpapers.repec.org/paper/rugrugwps/05_2f317.htm
- https://en.wikipedia.org/wiki/Critical_chain_project_management
- https://www.agilebusiness.org/dsdm-project-framework/moscow-prioritisation.html
- https://framework.scaledagile.com/wsjf
- https://aclanthology.org/P16-1174/ and https://aclanthology.org/P16-1174.pdf
- https://api.semanticscholar.org/graph/v1/paper/DOI:10.1177/0146167203256921 (Wrosch et al.)
- https://api.crossref.org/works/10.1037/0022-3514.67.3.366 (Buehler et al.)
- https://api.semanticscholar.org/graph/v1/paper/DOI:10.1145/2330601.2330666 ; .../DOI:10.1016/j.compedu.2009.09.008
- https://api.crossref.org/works/10.1016/S0065-2601(06)38002-1
- https://raw.githubusercontent.com/google/or-tools/stable/LICENSE ; https://raw.githubusercontent.com/networkx/networkx/main/LICENSE.txt
