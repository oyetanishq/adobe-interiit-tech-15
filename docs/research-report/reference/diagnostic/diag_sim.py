"""
Prototype + Monte-Carlo validation of the recommended short adaptive diagnostic:
  "Prerequisite-DAG Bayesian knowledge-state diagnostic" (KST / latent conjunctive BN posterior,
  expected weighted marginal-entropy reduction item selection, 3-outcome response model with IDK).

Pure numpy, deterministic given seeds. Generic synthetic skill graph (25 skills, 4 clusters).
The ground-truth student generator is deliberately RICHER than the estimator's model
(continuous proficiency, partial knowledge, prerequisite violations, mis-tiered items,
persona-specific IDK behaviour, biased self-reports) so the study is not an "inverse crime".
"""
import math
import sys
import time
import json
import numpy as np

# ----------------------------------------------------------------------------
# 1. Skill graph
# ----------------------------------------------------------------------------
CLUSTERS = {
    "A": ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"],
    "B": ["B1", "B2", "B3", "B4", "B5", "B6"],
    "C": ["C1", "C2", "C3", "C4", "C5"],
    "D": ["D1", "D2", "D3", "D4", "D5"],
}
SKILLS = [s for k in "ABCD" for s in CLUSTERS[k]]
IDX = {s: i for i, s in enumerate(SKILLS)}
N = len(SKILLS)
CL_OF = {s: k for k, v in CLUSTERS.items() for s in v}

WITHIN_EDGES = [
    ("A1", "A2"), ("A2", "A3"), ("A2", "A4"), ("A3", "A5"), ("A4", "A5"), ("A3", "A6"),
    ("A5", "A7"), ("A6", "A7"), ("A2", "A8"), ("A8", "A9"),
    ("B1", "B2"), ("B1", "B3"), ("B2", "B4"), ("B3", "B4"), ("B3", "B5"), ("B4", "B6"),
    ("C1", "C2"), ("C1", "C3"), ("C2", "C4"), ("C3", "C5"),
    ("D1", "D2"), ("D1", "D3"), ("D2", "D4"), ("D3", "D4"), ("D4", "D5"),
]
CROSS_EDGES = [("A2", "C1"), ("B2", "C5"), ("B1", "D1")]

# courses = groups of skills sharing one grade / one self-rating
COURSES = [
    ["A1", "A2"], ["A3", "A4"], ["A5", "A6"], ["A7"], ["A8", "A9"],
    ["B1"], ["B2", "B3"], ["B4", "B5", "B6"],
    ["C1", "C2"], ["C3"], ["C4", "C5"],
    ["D1"], ["D2", "D3"], ["D4", "D5"],
]
COURSE_OF = {s: ci for ci, c in enumerate(COURSES) for s in c}


def depths(edges):
    par = {s: [] for s in SKILLS}
    for u, v in edges:
        par[v].append(u)
    d = {}

    def dep(s):
        if s not in d:
            d[s] = 0 if not par[s] else 1 + max(dep(u) for u in par[s])
        return d[s]

    for s in SKILLS:
        dep(s)
    return d, par


DEPTH, PAR_WITHIN = depths(WITHIN_EDGES)
TOPO = sorted(SKILLS, key=lambda s: (DEPTH[s], s))


def h2(p):
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return -(p * np.log2(p) + (1 - p) * np.log2(1 - p))


# ----------------------------------------------------------------------------
# 2. Estimator: exact posterior over prerequisite-consistent knowledge states
# ----------------------------------------------------------------------------
class Component:
    """One connected component of the (estimator's) prerequisite graph."""

    def __init__(self, skills, edges, max_soft_viol=2):
        self.skills = list(skills)
        self.loc = {s: i for i, s in enumerate(self.skills)}
        n = len(self.skills)
        par = {s: [] for s in self.skills}
        for u, v, w in edges:
            par[v].append((u, w))
        order = sorted(self.skills, key=lambda s: (DEPTH[s], s))
        # make sure parents come first even with cross edges
        placed, topo = set(), []
        while len(topo) < n:
            for s in order:
                if s not in placed and all(u in placed for u, _ in par[s]):
                    topo.append(s)
                    placed.add(s)
        states, F = [], []
        cur = {}
        curF = {}

        def rec(i, nviol):
            if i == n:
                states.append([cur[s] for s in self.skills])
                F.append([curF[s] for s in self.skills])
                return
            s = topo[i]
            f = 1.0
            miss_soft = 0
            for u, w in par[s]:
                if cur[u] == 0:
                    f *= (1.0 - w)
                    miss_soft += 1
            curF[s] = f
            cur[s] = 0
            rec(i + 1, nviol)
            if f > 0.0 and nviol + miss_soft <= max_soft_viol:
                cur[s] = 1
                rec(i + 1, nviol + miss_soft)

        rec(0, 0)
        self.B = np.array(states, dtype=np.float64)       # n_states x n
        self.F = np.array(F, dtype=np.float64)            # P(m_v=1|pa) multiplier
        self.n_states = self.B.shape[0]

    def log_prior(self, pi):
        """BN prior with conjunctive CPDs: P(m_v=1|pa)=pi_v*F_v, else 1-pi_v*F_v."""
        q = np.clip(pi[None, :] * self.F, 0.0, 1.0)
        with np.errstate(divide="ignore"):
            l1 = np.where(self.B > 0, np.log(np.maximum(q, 1e-300)), 0.0)
            l0 = np.where(self.B > 0, 0.0, np.log(np.maximum(1 - q, 1e-300)))
        return (l1 + l0).sum(axis=1)


class Estimator:
    def __init__(self, edges_w, mode="joint"):
        """edges_w: list of (u, v, w). mode 'joint' or 'independent' (no propagation)."""
        self.mode = mode
        if mode == "independent":
            edges_w = []
        # connected components
        parent = {s: s for s in SKILLS}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for u, v, w in edges_w:
            parent[find(u)] = find(v)
        groups = {}
        for s in SKILLS:
            groups.setdefault(find(s), []).append(s)
        self.comps = []
        self.comp_of = {}
        for g in groups.values():
            ed = [(u, v, w) for u, v, w in edges_w if u in g and v in g]
            c = Component(g, ed)
            self.comps.append(c)
            for s in g:
                self.comp_of[s] = c

    def n_states(self):
        return [c.n_states for c in self.comps]


class Session:
    """Posterior for one student. Evidence is a product of likelihood factors -> order independent."""

    def __init__(self, est, pi, unary_loglr):
        self.est = est
        self.logp = []
        for c in est.comps:
            idx = [IDX[s] for s in c.skills]
            lp = c.log_prior(pi[idx]) + c.B @ unary_loglr[idx]
            self.logp.append(lp)
        self._norm()

    def _norm(self):
        self.P = []
        for lp in self.logp:
            m = lp.max()
            p = np.exp(lp - m)
            self.P.append(p / p.sum())

    def marginals(self):
        out = np.zeros(N)
        for c, p in zip(self.est.comps, self.P):
            out[[IDX[s] for s in c.skills]] = p @ c.B
        return out

    def conditionals(self):
        """cond1[t,s]=P(M_t=1|M_s=1), cond0[t,s]=P(M_t=1|M_s=0) (same-component pairs)."""
        marg = np.zeros(N)
        cond1 = np.zeros((N, N))
        cond0 = np.zeros((N, N))
        same = np.zeros((N, N), dtype=bool)
        for c, p in zip(self.est.comps, self.P):
            idx = np.array([IDX[s] for s in c.skills])
            m = p @ c.B
            co = c.B.T @ (p[:, None] * c.B)
            marg[idx] = m
            ms = np.clip(m, 1e-9, 1 - 1e-9)
            cond1[np.ix_(idx, idx)] = co / ms[None, :]
            cond0[np.ix_(idx, idx)] = (m[:, None] - co) / (1 - ms)[None, :]
            same[np.ix_(idx, idx)] = True
        return marg, np.clip(cond1, 0, 1), np.clip(cond0, 0, 1), same

    def update(self, skill, lik1, lik0):
        c = self.est.comp_of[skill]
        k = self.est.comps.index(c)
        b = c.B[:, c.loc[skill]]
        self.logp[k] = self.logp[k] + b * math.log(lik1) + (1 - b) * math.log(lik0)
        m = self.logp[k].max()
        p = np.exp(self.logp[k] - m)
        self.P[k] = p / p.sum()


# ----------------------------------------------------------------------------
# 3. Item bank (cold-start parameters from a small lookup table)
# ----------------------------------------------------------------------------
SLIP_T = {"E": 0.10, "M": 0.20, "H": 0.35}
GUESS_T = {("MCQ", "E"): 0.40, ("MCQ", "M"): 0.25, ("MCQ", "H"): 0.20,
           ("CR", "E"): 0.15, ("CR", "M"): 0.05, ("CR", "H"): 0.03}
SECONDS = {"MCQ": 45.0, "CR": 80.0, "IDK": 12.0}
U1, U0 = 0.03, 0.30          # assumed P(IDK|mastered), P(IDK|not mastered)  -> LR(IDK)=0.10


def build_bank(rng, layout, mis_tier=0.15):
    """layout: list of (tier, fmt) per skill. Returns list of item dicts with assumed and TRUE params."""
    bank = []
    tiers = ["E", "M", "H"]
    for s in SKILLS:
        for k, (tier, fmt) in enumerate(layout):
            true_tier = tier
            if rng.random() < mis_tier:                      # label is off by one tier
                j = tiers.index(tier) + (1 if rng.random() < 0.5 else -1)
                true_tier = tiers[min(2, max(0, j))]
            slip_true = float(np.clip(SLIP_T[true_tier] + rng.normal(0, 0.07), 0.02, 0.60))
            guess_true = float(np.clip(GUESS_T[(fmt, true_tier)] + rng.normal(0, 0.05), 0.01, 0.60))
            bank.append(dict(id=f"{s}-{k}", skill=s, tier=tier, fmt=fmt,
                             slip=SLIP_T[tier], guess=GUESS_T[(fmt, tier)],
                             slip_true=slip_true, guess_true=guess_true))
    return bank


IDK_PROFILES = {True: (U1, U0), False: (0.0, 0.0), "std": (U1, U0), "guesser": (0.01, 0.05),
                "weakidk": (0.06, 0.30)}


def item_liks(it, idk=True):
    """Assumed outcome likelihoods (correct, wrong, idk) given mastered / not mastered."""
    u1, u0 = IDK_PROFILES[idk]
    l1 = np.array([(1 - u1) * (1 - it["slip"]), (1 - u1) * it["slip"], u1])
    l0 = np.array([(1 - u0) * it["guess"], (1 - u0) * (1 - it["guess"]), u0])
    return l1, l0


# ----------------------------------------------------------------------------
# 4. Ground-truth student generator (richer than the estimator)
# ----------------------------------------------------------------------------
W_TRUE_WITHIN, W_TRUE_CROSS = 0.92, 0.70
ALL_PAR = {s: [] for s in SKILLS}
for u, v in WITHIN_EDGES:
    ALL_PAR[v].append((u, W_TRUE_WITHIN))
for u, v in CROSS_EDGES:
    ALL_PAR[v].append((u, W_TRUE_CROSS))
TOPO_ALL = []
_pl = set()
while len(TOPO_ALL) < N:
    for s in TOPO:
        if s not in _pl and all(u in _pl for u, _ in ALL_PAR[s]):
            TOPO_ALL.append(s)
            _pl.add(s)

GRADE_LR = {10: 4.0, 9: 3.0, 8: 2.0, 7: 1.3, 6: 0.8, 5: 0.5, 4: 0.33, 0: 0.15}   # 0 = fail/backlog
SELF_LR = {1: 0.4, 2: 0.7, 3: 1.0, 4: 1.4, 5: 2.0}
PI_TAUGHT, PI_UNTAUGHT = 0.50, 0.12


def gen_student(rng, persona=None):
    persona = persona or {}
    g = persona.get("mu", 0.0) + persona.get("sd", 1.0) * rng.normal()
    progress = persona.get("progress")
    if progress is None:                                   # how far the student is in each cluster
        base = int(np.clip(round(2.0 + 1.2 * g + rng.normal(0, 0.8)), 0, 5))
        progress = {k: int(np.clip(base + rng.integers(-1, 2), 0, 5)) for k in "ABCD"}
    boost = persona.get("boost", {})
    cl = {k: 0.75 * g + 0.66 * rng.normal() + boost.get(k, 0.0) for k in "ABCD"}
    z, zc, taught, true = {}, {}, {}, {}
    selfstudy = persona.get("selfstudy", {"A": 0.35, "B": 0.10, "C": 0.15, "D": 0.05})
    for s in TOPO_ALL:
        zc[s] = cl[CL_OF[s]] + 0.5 * rng.normal() - (0.45 * DEPTH[s] - 0.6)     # proficiency at course time
        taught[s] = DEPTH[s] < progress[CL_OF[s]]
        forgot = taught[s] and rng.random() < 0.30                               # decay since the course
        z[s] = zc[s] - (0.9 if forgot else 0.0)
        m = z[s] > 0 and (taught[s] or rng.random() < selfstudy[CL_OF[s]])
        if m:
            for u, w in ALL_PAR[s]:
                if not true[u] and rng.random() < w:               # prerequisite missing -> usually not mastered
                    m = False
                    break
        true[s] = bool(m)
    # course grades (one per course, covers 1-3 skills) and self-ratings (one per course)
    kappa = persona.get("idk", None)
    if kappa is None:
        kappa = float(rng.choice([0.10, 0.40, 0.70], p=[0.25, 0.5, 0.25]))
    over = persona.get("overclaim", None)
    if over is None:
        over = 1.2 if rng.random() < 0.2 else 0.0
    grades, selfr = {}, {}
    for ci, c in enumerate(COURSES):
        zg = float(np.mean([zc[s] for s in c]))                 # grade reflects course-time proficiency
        zn = float(np.mean([z[s] for s in c]))
        if all(taught[s] for s in c):
            gp = 7.0 + 1.3 * zg + rng.normal(0, 1.4)
            grades[ci] = 0 if gp < 3.6 else int(np.clip(round(gp), 4, 10))
        dk = 0.6 if zn < -0.3 else 0.0                               # Dunning-Kruger style over-rating
        selfr[ci] = int(np.clip(round(3.0 + 0.8 * zn + dk + over + rng.normal(0, 1.0)), 1, 5))
    return dict(z=z, true=true, taught=taught, grades=grades, selfr=selfr, idk=kappa,
                u1=persona.get("u1", 0.08 if kappa >= 0.7 else 0.03))


def priors_for(stu, use_priors=True, self_lr=None, split=False):
    self_lr = self_lr or SELF_LR
    pi = np.full(N, 0.30)
    llg = np.zeros(N)
    lls = np.zeros(N)
    if use_priors:
        for s in SKILLS:
            i, ci = IDX[s], COURSE_OF[s]
            pi[i] = PI_TAUGHT if stu["taught"][s] else PI_UNTAUGHT
            if ci in stu["grades"]:
                share = 1.0 if len(COURSES[ci]) == 1 else 0.8        # one grade spread over several skills
                llg[i] += share * math.log(GRADE_LR[stu["grades"][ci]])
            lls[i] += math.log(self_lr[stu["selfr"][ci]])
    if split:
        return pi, llg, lls
    return pi, llg + lls


def respond(rng, stu, it, idk_allowed=True):
    s = it["skill"]
    zz = stu["z"][s]
    if stu["true"][s]:
        if idk_allowed and rng.random() < stu["u1"]:
            return 2
        slip = it["slip_true"] + (0.12 if zz < 0.4 else 0.0) - (0.05 if zz > 1.2 else 0.0)
        return _cw(rng, 1 - float(np.clip(slip, 0.01, 0.9)))
    if idk_allowed and rng.random() < stu["idk"]:
        return 2
    guess = it["guess_true"] + (0.15 if zz > -0.4 else 0.0)
    return _cw(rng, float(np.clip(guess, 0.01, 0.9)))


def _cw(rng, p_correct):
    """outcome code: 0=correct, 1=wrong"""
    return 0 if rng.random() < p_correct else 1


# ----------------------------------------------------------------------------
# 5. The diagnostic procedure
# ----------------------------------------------------------------------------
DEFAULTS = dict(n_max=14, n_min=6, lo=0.20, hi=0.80, eps=0.03, per_skill=2, topk=3, tol=0.90,
                t_soft=13 * 60.0, temper=1.0, rate=False)


def bank_arrays(bank):
    sj = np.array([IDX[it["skill"]] for it in bank])
    arr = {"sj": sj}
    for idk in IDK_PROFILES:
        L1 = np.array([item_liks(it, idk)[0] for it in bank])
        L0 = np.array([item_liks(it, idk)[1] for it in bank])
        arr[idk] = (L1, L0)
    return arr


_BANK_CACHE = {}


def gains(sess, bank, used, per_skill_count, w, cfg, idk=True):
    """Expected weighted marginal-entropy reduction (bits) of every item; -1 for ineligible items."""
    key = id(bank)
    if key not in _BANK_CACHE:
        _BANK_CACHE[key] = bank_arrays(bank)
    arr = _BANK_CACHE[key]
    sj = arr["sj"]
    L1, L0 = arr[idk]
    marg, c1, c0, same = sess.conditionals()
    H0 = h2(marg)
    p = marg[sj][:, None]
    pr = p * L1 + (1 - p) * L0                                   # J x 3
    q = np.where(pr > 1e-12, p * L1 / np.maximum(pr, 1e-12), 0.0)
    C1, C0, M = c1[:, sj], c0[:, sj], same[:, sj]                # N x J
    post = C1[:, :, None] * q[None, :, :] + C0[:, :, None] * (1 - q[None, :, :])
    EH = (pr[None, :, :] * h2(post)).sum(axis=2)                 # N x J
    g = ((H0[:, None] - EH) * w[:, None] * M).sum(axis=0)
    cnt = np.array([per_skill_count.get(SKILLS[i], 0) for i in sj])
    inel = cnt >= cfg["per_skill"]
    if used:
        inel[list(used)] = True
    if cfg.get("rate"):
        if "secs" not in arr:
            arr["secs"] = np.array([SECONDS[it["fmt"]] for it in bank])
        g = g / arr["secs"] * 60.0                                # bits per minute
    g = np.where(inel, -1.0, g)
    return g, marg


DESC = {s: set() for s in SKILLS}          # descendants within the true within-cluster DAG
for _s in sorted(SKILLS, key=lambda x: -DEPTH[x]):
    for _u, _v in WITHIN_EDGES:
        if _u == _s:
            DESC[_s] |= {_v} | DESC[_v]


def run_test(rng, est, stu, bank, w, policy="adaptive", use_priors=True, cfg=None, idk=True,
             fixed_items=None, trace=None):
    cfg = dict(DEFAULTS, **(cfg or {}))
    pi, llg, lls = priors_for(stu, use_priors, cfg.get("self_lr"), split=True)
    cred = 1.0                                   # credibility of this student's self-reports
    prof = idk                                   # IDK profile assumed by the estimator
    log = []                                     # evidence log: (item index, outcome)
    sess = Session(est, pi, llg + cred * lls)
    used, cnt, n, secs = set(), {}, 0, 0.0
    ev = np.zeros(N, dtype=int)          # 0 none, 1 a descendant item answered correctly, 2 direct item
    stop = "max"
    prior_marg = sess.marginals().copy()
    if trace is not None:
        trace.append(prior_marg.copy())

    def rebuild():
        s2 = Session(est, pi, llg + cred * lls)
        for jj, rr in log:
            a1, a0 = item_liks(bank[jj], prof)
            s2.update(bank[jj]["skill"], float(a1[rr]) ** cfg["temper"], float(a0[rr]) ** cfg["temper"])
        return s2

    while n < cfg["n_max"]:
        g, marg = gains(sess, bank, used, cnt, w, cfg, prof)
        if policy == "adaptive":
            unresolved = (marg > cfg["lo"]) & (marg < cfg["hi"]) & (w >= 0.5)
            if n >= cfg["n_min"] and not unresolved.any():
                stop = "classified"
                break
            if n >= cfg["n_min"] and g.max() < cfg["eps"]:
                stop = "no_info"
                break
            if secs >= cfg["t_soft"]:
                stop = "time"
                break
            best = g.max()
            cand = [j for j in np.argsort(-g, kind="stable")[: cfg["topk"]] if g[j] >= cfg["tol"] * best and g[j] > 0]
            j = int(cand[int(rng.integers(len(cand)))]) if cand else int(np.argmax(g))
        elif policy == "random":
            avail = np.flatnonzero(g >= 0)
            j = int(avail[int(rng.integers(len(avail)))])
        else:  # fixed form
            if n >= len(fixed_items):
                break
            j = fixed_items[n]
        it = bank[j]
        r = respond(rng, stu, it, idk is not False)
        log.append((j, r))
        changed = False
        if cfg.get("selfcred") and use_priors:
            rating = stu["selfr"][COURSE_OF[it["skill"]]]
            if rating >= 4 and r != 0:           # claimed strong, failed a direct item -> halve credibility
                cred *= 0.5
                changed = True
        if cfg.get("idk_adapt") and prof in (True, "std"):
            nw = sum(1 for _, rr in log if rr == 1)
            ni = sum(1 for _, rr in log if rr == 2)
            if nw >= 2 and ni == 0:              # answers everything, misses some -> assume guessing profile
                prof = "guesser"
                changed = True
        if changed:
            sess = rebuild()
        else:
            l1, l0 = item_liks(it, prof)
            sess.update(it["skill"], float(l1[r]) ** cfg["temper"], float(l0[r]) ** cfg["temper"])
        used.add(j)
        cnt[it["skill"]] = cnt.get(it["skill"], 0) + 1
        ev[IDX[it["skill"]]] = 2
        if r == 0:
            for a in SKILLS:
                if it["skill"] in DESC[a] and ev[IDX[a]] == 0:
                    ev[IDX[a]] = 1
        n += 1
        secs += SECONDS["IDK"] if r == 2 else SECONDS[it["fmt"]]
        if trace is not None:
            trace.append(sess.marginals().copy())
    return sess.marginals(), n, secs, stop, prior_marg, ev


def fixed_form(est, bank, w, length):
    """Best static form for the 'average' student: greedy on prior-only gains, one item per skill."""
    avg = dict(taught={s: DEPTH[s] < 2 for s in SKILLS}, grades={}, selfr={ci: 3 for ci in range(len(COURSES))})
    pi, ll = priors_for(avg, True)
    sess = Session(est, pi, ll)
    cfg = dict(DEFAULTS, per_skill=1)
    g, _ = gains(sess, bank, set(), {}, w, cfg)
    order = list(np.argsort(-g))
    form, seen = [], set()
    for j in order:
        if bank[j]["skill"] not in seen:
            form.append(int(j))
            seen.add(bank[j]["skill"])
        if len(form) == length:
            break
    return form


# ----------------------------------------------------------------------------
# 6. Metrics
# ----------------------------------------------------------------------------
def auc(score, label):
    score, label = np.asarray(score), np.asarray(label).astype(bool)
    order = np.argsort(score, kind="mergesort")
    ranks = np.empty(len(score))
    ranks[order] = np.arange(1, len(score) + 1)
    # average ranks for ties
    s_sorted = score[order]
    i = 0
    while i < len(s_sorted):
        j = i
        while j + 1 < len(s_sorted) and s_sorted[j + 1] == s_sorted[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + j + 2) / 2.0
        i = j + 1
    npos, nneg = label.sum(), (~label).sum()
    return float((ranks[label].sum() - npos * (npos + 1) / 2) / (npos * nneg))


def summarize(P, T, W, lens, secs, EV=None, PR=None, lo=0.2, hi=0.8):
    P, T, W = np.array(P), np.array(T).astype(bool), np.array(W)
    sel = W >= 0.5
    p, t = P[sel], T[sel]
    prof, noty = p >= hi, p <= lo
    unc = ~(prof | noty)
    bins = np.linspace(0, 1, 11)
    ece = 0.0
    for a, b in zip(bins[:-1], bins[1:]):
        m = (p >= a) & (p < b if b < 1 else p <= b)
        if m.any():
            ece += m.mean() * abs(p[m].mean() - t[m].mean())
    out = dict(
        auc=round(auc(p, t), 3),
        acc=round(float(((p >= 0.5) == t).mean()), 3),
        brier=round(float(((p - t) ** 2).mean()), 4),
        ece=round(float(ece), 3),
        frac_prof=round(float(prof.mean()), 3),
        prec_prof=round(float(t[prof].mean()) if prof.any() else float("nan"), 3),
        frac_noty=round(float(noty.mean()), 3),
        true_in_noty=round(float(t[noty].mean()) if noty.any() else float("nan"), 3),
        frac_unc=round(float(unc.mean()), 3),
        true_in_unc=round(float(t[unc].mean()) if unc.any() else float("nan"), 3),
        false_mastery=round(float((prof & ~t).mean()), 4),
        missed_mastery=round(float((noty & t).mean()), 4),
        base_rate=round(float(t.mean()), 3),
        mean_len=round(float(np.mean(lens)), 2),
        p95_len=float(np.percentile(lens, 95)),
        mean_min=round(float(np.mean(secs)) / 60.0, 2),
        p95_min=round(float(np.percentile(secs, 95)) / 60.0, 2),
    )
    if EV is not None:
        ev = np.array(EV)[sel]
        for code, nm in ((2, "direct"), (1, "desc_correct"), (0, "no_test_evidence")):
            m = prof & (ev == code)
            out[f"prof_{nm}_share"] = round(float(m.sum() / max(1, prof.sum())), 3)
            out[f"prof_{nm}_prec"] = round(float(t[m].mean()) if m.any() else float("nan"), 3)
        ver = prof & (ev >= 1)
        out["verified_rule_false_mastery"] = round(float((ver & ~t).mean()), 4)
        out["verified_rule_frac_prof"] = round(float(ver.mean()), 3)
    if PR is not None:
        pr = np.array(PR)[sel]
        mu = (pr > lo) & (pr < hi)
        if mu.any():
            out["initunc_share"] = round(float(mu.mean()), 3)
            out["initunc_auc"] = round(auc(p[mu], t[mu]), 3)
            out["initunc_acc"] = round(float(((p[mu] >= 0.5) == t[mu]).mean()), 3)
            out["initunc_still_unc"] = round(float(unc[mu].mean()), 3)
    return out


# ----------------------------------------------------------------------------
# 7. Experiments
# ----------------------------------------------------------------------------
LAYOUT_MIXED = [("E", "MCQ"), ("M", "MCQ"), ("M", "CR"), ("H", "CR")]
LAYOUT_MCQ = [("E", "MCQ"), ("M", "MCQ"), ("M", "MCQ"), ("H", "MCQ")]
EDGES_EST = [(u, v, 1.0) for u, v in WITHIN_EDGES]                 # default estimator: clusters, hard edges
EDGES_EST_SOFT = [(u, v, 0.92) for u, v in WITHIN_EDGES]
EDGES_EST_CROSS = EDGES_EST + [(u, v, 0.70) for u, v in CROSS_EDGES]


REF = {}


def experiment(name, n_students, seed, est, bank, w, policy="adaptive", use_priors=True, cfg=None,
               idk=True, fixed_items=None, persona=None, collect_trace=False):
    rng_s = np.random.default_rng(seed)             # students
    P, T, W, EV, PR, lens, secs, stops = [], [], [], [], [], [], [], {}
    traces = []
    for k in range(n_students):
        stu = gen_student(rng_s, persona)
        rng_t = np.random.default_rng([seed, k, 7])  # test/response randomness
        tr = [] if collect_trace else None
        marg, n, sec, stop, pm, ev = run_test(rng_t, est, stu, bank, w, policy, use_priors, cfg, idk,
                                               fixed_items, tr)
        pi, ll = priors_for(stu, True)
        PR.extend(Session(REF["est"], pi, ll).marginals().tolist())
        P.extend(marg.tolist())
        T.extend([stu["true"][s] for s in SKILLS])
        W.extend(w.tolist())
        EV.extend(ev.tolist())
        lens.append(n)
        secs.append(sec)
        stops[stop] = stops.get(stop, 0) + 1
        if collect_trace:
            traces.append((tr, [stu["true"][s] for s in SKILLS]))
    c = dict(DEFAULTS, **(cfg or {}))
    out = summarize(P, T, W, lens, secs, EV, PR, lo=c["lo"], hi=c["hi"])
    out["stops"] = stops
    out["name"] = name
    return out, traces


def retest(n_students, seed, est, bank, w, cfg=None):
    rng_s = np.random.default_rng(seed)
    agree, c1, c2, kap = [], [], [], []
    lab = lambda p: np.where(p >= 0.8, 2, np.where(p <= 0.2, 0, 1))
    for k in range(n_students):
        stu = gen_student(rng_s)
        m1 = run_test(np.random.default_rng([seed, k, 1]), est, stu, bank, w, cfg=cfg)[0]
        m2 = run_test(np.random.default_rng([seed, k, 2]), est, stu, bank, w, cfg=cfg)[0]
        agree.append(float((lab(m1) == lab(m2)).mean()))
        c1.append(float(m1.sum()))
        c2.append(float(m2.sum()))
    return dict(label_agreement=round(float(np.mean(agree)), 3),
                score_corr=round(float(np.corrcoef(c1, c2)[0, 1]), 3),
                score_sem_skills=round(float(np.sqrt(np.mean((np.array(c1) - np.array(c2)) ** 2) / 2)), 2))


def main():
    n_students = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    seed = 20261112
    w = np.ones(N)
    rng_b = np.random.default_rng(seed + 1)
    bank = build_bank(rng_b, LAYOUT_MIXED)
    bank_mcq = build_bank(np.random.default_rng(seed + 1), LAYOUT_MCQ)
    est = Estimator(EDGES_EST)
    est_ind = Estimator(EDGES_EST, mode="independent")
    est_soft = Estimator(EDGES_EST_SOFT)
    REF["est"] = est
    print("states per component (hard):", est.n_states(), " soft:", est_soft.n_states(), flush=True)
    res = []
    t0 = time.time()

    def go(*a, **k):
        r, tr = experiment(*a, **k)
        res.append(r)
        print(json.dumps(r), flush=True)
        return r, tr

    go("prior_only", n_students, seed, est, bank, w, cfg=dict(n_max=0))
    go("no_prior_no_test", n_students, seed, est, bank, w, use_priors=False, cfg=dict(n_max=0))
    _, traces = go("ADAPTIVE_recommended", n_students, seed, est, bank, w, collect_trace=True)
    go("adaptive_soft_edges_0.92", n_students, seed, est_soft, bank, w)
    go("adaptive_no_priors", n_students, seed, est, bank, w, use_priors=False)
    go("adaptive_no_dag", n_students, seed, est_ind, bank, w)
    for L in (6, 8, 10, 12, 14, 20, 25):
        ff = fixed_form(est, bank, w, L)
        go(f"fixed_form_{L}", n_students, seed, est, bank, w, policy="fixed", fixed_items=ff, cfg=dict(n_max=L))
    for L in (4, 6, 8, 10, 12, 14):
        go(f"adaptive_fixedlen_{L}", n_students, seed, est, bank, w, cfg=dict(n_max=L, n_min=L, eps=-1, t_soft=1e9))
    for L in (8, 12):
        go(f"random_{L}", n_students, seed, est, bank, w, policy="random", cfg=dict(n_max=L))
    go("adaptive_hi0.85", n_students, seed, est, bank, w, cfg=dict(hi=0.85))
    go("adaptive_hi0.90", n_students, seed, est, bank, w, cfg=dict(hi=0.90))
    go("adaptive_hi0.85_lo0.15", n_students, seed, est, bank, w, cfg=dict(hi=0.85, lo=0.15))
    go("adaptive_temper0.8", n_students, seed, est, bank, w, cfg=dict(temper=0.8))
    go("adaptive_temper0.8_hi0.85", n_students, seed, est, bank, w, cfg=dict(temper=0.8, hi=0.85))
    go("adaptive_gain_per_minute", n_students, seed, est, bank, w, cfg=dict(rate=True))
    go("adaptive_gain_per_minute_hi0.85", n_students, seed, est, bank, w, cfg=dict(rate=True, hi=0.85))
    go("adaptive_nmax12", n_students, seed, est, bank, w, cfg=dict(n_max=12))
    go("adaptive_nmax10", n_students, seed, est, bank, w, cfg=dict(n_max=10))
    ff12 = fixed_form(est, bank, w, 12)
    go("noprior_fixed_form_12", n_students, seed, est, bank, w, policy="fixed", fixed_items=ff12, use_priors=False, cfg=dict(n_max=12))
    go("noprior_adaptive_fixedlen_12", n_students, seed, est, bank, w, use_priors=False, cfg=dict(n_max=12, n_min=12, eps=-1, t_soft=1e9))
    go("noprior_random_12", n_students, seed, est, bank, w, policy="random", use_priors=False, cfg=dict(n_max=12))
    go("adaptive_mcq_only_bank", n_students, seed, est, bank_mcq, w)
    go("adaptive_mcq_only_bank_hi0.85", n_students, seed, est, bank_mcq, w, cfg=dict(hi=0.85))
    go("adaptive_no_idk_option", n_students, seed, est, bank, w, idk=False)
    go("adaptive_topk1_deterministic", n_students, seed, est, bank, w, cfg=dict(topk=1))
    # personas
    for pname, per in [
        ("persona_beginner", dict(mu=-1.2, sd=0.4, progress=dict(A=1, B=1, C=0, D=0))),
        ("persona_intermediate", dict(mu=0.0, sd=0.4, progress=dict(A=3, B=2, C=1, D=2))),
        ("persona_strong", dict(mu=1.3, sd=0.4, progress=dict(A=5, B=4, C=3, D=4))),
        ("persona_overclaimer", dict(mu=-0.5, sd=0.5, overclaim=2.0)),
        ("persona_guesser_never_idk", dict(idk=0.0)),
        ("persona_cautious_idk", dict(idk=0.8)),
        ("persona_uneven_strongA_weakD", dict(mu=0.0, sd=0.4, boost=dict(A=1.3, D=-1.3))),
    ]:
        go(pname, max(300, n_students // 3), seed + 5, est, bank, w, persona=per)
    # robustness: wrong DAG in the estimator (drop 3 true edges, add 3 spurious ones)
    wrong = [e for e in WITHIN_EDGES if e not in [("A3", "A6"), ("B3", "B5"), ("D2", "D4")]] + \
            [("A4", "A8"), ("B5", "B6"), ("C2", "C3")]
    est_wrong = Estimator([(u, v, 1.0) for u, v in wrong])
    go("robust_wrong_dag_hard", n_students, seed, est_wrong, bank, w)
    est_wrong_soft = Estimator([(u, v, 0.92) for u, v in wrong])
    go("robust_wrong_dag_soft", n_students, seed, est_wrong_soft, bank, w)
    bank_bad = build_bank(np.random.default_rng(seed + 2), LAYOUT_MIXED, mis_tier=0.45)
    go("robust_45pct_mis_tiered_items", n_students, seed, est, bank_bad, w)
    # accuracy by number of items (trace)
    maxlen = max(len(tr) for tr, _ in traces)
    curve = []
    for k in range(maxlen):
        ps, ts = [], []
        for tr, tt in traces:
            m = tr[min(k, len(tr) - 1)]
            ps.extend(m.tolist())
            ts.extend(tt)
        ps, ts = np.array(ps), np.array(ts).astype(bool)
        unc = (ps > 0.2) & (ps < 0.8)
        curve.append(dict(items=k, auc=round(auc(ps, ts), 3), acc=round(float(((ps >= 0.5) == ts).mean()), 3),
                          frac_unc=round(float(unc.mean()), 3)))
    print("CURVE", json.dumps(curve), flush=True)
    rt = retest(max(300, n_students // 2), seed + 9, est, bank, w)
    print("RETEST", json.dumps(rt), flush=True)
    # determinism check: same seeds -> identical output
    a, _ = experiment("det", 50, seed, est, bank, w)
    b, _ = experiment("det", 50, seed, est, bank, w)
    print("DETERMINISTIC", a == b, flush=True)
    # cross-cluster joint (one 25-skill component with soft cross edges) on fewer students
    est_cross = Estimator(EDGES_EST_CROSS)
    print("states with cross edges:", est_cross.n_states(), flush=True)
    t1 = time.time()
    go("adaptive_cross_cluster_joint", min(200, n_students), seed, est_cross, bank, w)
    print("sec per student (cross joint):", round((time.time() - t1) / min(200, n_students), 3), flush=True)
    go("adaptive_recommended_same200", min(200, n_students), seed, est, bank, w)
    print("total seconds", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
