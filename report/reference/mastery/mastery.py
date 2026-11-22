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
