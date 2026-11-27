"""Simulation checks for the evidence-ledger mastery model. Deterministic (seeded)."""
import random
from math import exp, log
import mastery as M

E = M.Evidence
sig = lambda x: 1 / (1 + exp(-x))
logit = lambda p: log(p / (1 - p))


def p_correct(m_true, diff, guess=0.0):
    p = sig(logit(m_true) - M.DIFFICULTY[diff])
    return guess + (1 - guess) * p


def stream(rng, m_true, n, diffs, source="quiz_item", n_options=0, ts=0.0):
    guess = 1.0 / n_options if n_options else 0.0
    out = []
    for i in range(n):
        d = diffs[i % len(diffs)] if isinstance(diffs, (list, tuple)) else diffs
        ok = rng.random() < p_correct(m_true, d, guess)
        out.append(E(f"i{i}", ts, source, "k", score=1.0 if ok else 0.0, difficulty=d, n_options=n_options))
    return out


def sim_a():
    print("== A. Rasch-consistency of difficulty weights (20000 items, no decay, open response)")
    print("true_m  easy_only  medium_only  hard_only  mixed")
    rng = random.Random(1)
    for m_true in (0.2, 0.3, 0.5, 0.6, 0.7, 0.8, 0.9):
        row = []
        for diffs in ("easy", "medium", "hard", ("easy", "medium", "hard")):
            led = stream(rng, m_true, 20000, diffs)
            row.append(M.mastery(led, 0.0)["k"]["tested_estimate"])
        print(f"{m_true:5.2f}  " + "  ".join(f"{x:9.3f}" for x in row))


def sim_c():
    print("== C. 4-option MCQ: asymptotic estimate with the (1 - 1/k) discount (20000 medium items)")
    rng = random.Random(3)
    for m_true in (0.001, 0.2, 0.5, 0.7, 0.8, 0.9):
        led = stream(rng, m_true, 20000, "medium", n_options=4)
        print(f"true_m={m_true:5.3f}  estimate={M.mastery(led, 0.0)['k']['tested_estimate']:.3f}")


def first_mastery(led_fn, max_items, z, key="demonstrated"):
    """Return the 1-based item index at which `key` first becomes true, else None."""
    led = led_fn()
    old = M.Z_BAND
    M.Z_BAND = z
    try:
        for n in range(1, max_items + 1):
            if M._compute(led[:n], 0.0, (), {}, True)["k"][key]:
                return n
    finally:
        M.Z_BAND = old
    return None


def bkt_first(led, max_items, p0=0.3, pt=0.1, pg=0.2, ps=0.1, thr=0.95):
    p = p0
    for n, e in enumerate(led[:max_items], 1):
        if e.score > 0:
            p = p * (1 - ps) / (p * (1 - ps) + (1 - p) * pg)
        else:
            p = p * ps / (p * ps + (1 - p) * (1 - pg))
        p = p + (1 - p) * pt
        if p >= thr:
            return n
    return None


def ncc_first(led, max_items, k=3):
    run = 0
    for n, e in enumerate(led[:max_items], 1):
        run = run + 1 if e.score > 0 else 0
        if run >= k:
            return n
    return None


def sim_b(reps=2000, max_items=30):
    print(f"== B. Mastery decisions within {max_items} items (stationary learner, {reps} learners per row)")
    print("   P(declared) and median items-to-declare. Mixed difficulty = medium,hard alternating, open response.")
    print("true_m | advance rule    | MASTERED z=.84  | MASTERED z=1.28 | BKT>=.95        | 3-in-a-row      | 5-in-a-row")
    for m_true in (0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 0.95):
        rng = random.Random(int(m_true * 1000))
        res = {k: [] for k in ("adv", "o84", "o128", "bkt", "n3", "n5")}
        for _ in range(reps):
            led = stream(rng, m_true, max_items, ("medium", "hard"))
            res["adv"].append(first_mastery(lambda: led, max_items, 0.8416, "advance_ok"))
            res["o84"].append(first_mastery(lambda: led, max_items, 0.8416))
            res["o128"].append(first_mastery(lambda: led, max_items, 1.2816))
            res["bkt"].append(bkt_first(led, max_items))
            res["n3"].append(ncc_first(led, max_items, 3))
            res["n5"].append(ncc_first(led, max_items, 5))
        cells = []
        for k in ("adv", "o84", "o128", "bkt", "n3", "n5"):
            hits = sorted(x for x in res[k] if x is not None)
            med = hits[len(hits) // 2] if hits else "-"
            cells.append(f"{len(hits) / reps:5.2f} med={str(med):>3}")
        print(f"{m_true:5.2f}  | " + " | ".join(f"{c:15}" for c in cells))


def sim_b2(reps=2000):
    print("== B2. Chance-level guesser on 4-option MCQs (knows nothing): P(mastery declared within 30 items)")
    rng = random.Random(77)
    hit = {"ours": 0, "bkt": 0, "n3": 0}
    for _ in range(reps):
        led = stream(rng, 0.001, 30, "medium", n_options=4)
        hit["ours"] += first_mastery(lambda: led, 30, 0.8416) is not None
        hit["bkt"] += bkt_first(led, 30) is not None
        hit["n3"] += ncc_first(led, 30, 3) is not None
    print({k: round(v / reps, 3) for k, v in hit.items()})


def sim_d():
    print("== D. Decay: typical mastered profile = grade 9 + 4/5 medium quiz + 5/5 hard timed, then no practice")
    base = [E("g", 0, "course_grade", "k", score=M.GRADE_10[9])]
    base += [E(f"q{i}", 0, "quiz_item", "k", score=1 if i < 4 else 0) for i in range(5)]
    base += [E(f"t{i}", 0, "timed_item", "k", score=1, difficulty="hard", timed=True) for i in range(5)]
    for hl in (90, 120, 150, 180):
        for s in ("quiz_item", "timed_item", "coding_item"):
            M.SOURCES[s]["hl"] = hl
        r0 = M.mastery(base, 0)["k"]
        cells = []
        for days in (0, 90, 180, 365, 730, 1095):
            r = M.mastery(base, days)["k"]
            cells.append(f"{days}d est={r['estimate']:.2f}({r['estimate'] / r0['estimate']:.0%}) proven={r['proven']:.2f} {'M' if r['demonstrated'] else '-'}")
        print(f"hl_item={hl}: " + " | ".join(cells))
    for s in ("quiz_item", "timed_item", "coding_item"):
        M.SOURCES[s]["hl"] = 120


def show(label, r):
    print(f"{label:58} est={r['estimate']:.2f} [{r['low']:.2f},{r['high']:.2f}] conf={r['confidence']:.2f} "
          f"tested_mass={r['tested_mass']:.1f} proven={r['proven']:.2f} status={r['status']} flags={r['flags']}")


def sim_f():
    print("== F. Fusion walk-through for one skill ('dsa'), day numbers are days since profile creation")
    led = [E("s1", 0, "self_declared", "dsa", score=M.SELF_LEVEL["advanced"])]
    show("d0 self-declared 'advanced' only", M.mastery(led, 0)["dsa"])
    led.append(E("g1", 0, "course_grade", "dsa", score=M.GRADE_10[7], coverage=1.0))
    show("d0 + course grade 7/10 (entered manually)", M.mastery(led, 0)["dsa"])
    diag = [1, 0, 1, 0, 0]
    led += [E(f"d{i}", 1, "quiz_item", "dsa", score=x, n_options=4, rt=40, expected_rt=60) for i, x in enumerate(diag)]
    show("d1 + diagnostic 2/5 (4-option MCQ, medium)", M.mastery(led, 1)["dsa"])
    weak = led + [E(f"w{i}", 45, "quiz_item", "dsa", score=x, difficulty="medium") for i, x in enumerate([1, 0, 0, 1, 0, 0])]
    strong = led + [E(f"m{i}", 45, "quiz_item", "dsa", score=x, difficulty="hard") for i, x in enumerate([1, 1, 1, 1, 1, 0])]
    show("d45 WEAK mid-sem quiz 2/6 medium", M.mastery(weak, 45)["dsa"])
    show("d45 STRONG mid-sem quiz 5/6 hard", M.mastery(strong, 45)["dsa"])
    strong2 = strong + [E(f"c{i}", 90, "coding_item", "dsa", score=1, difficulty="hard", timed=True) for i in range(3)]
    show("d90 strong path + 3/3 hard timed coding problems", M.mastery(strong2, 90)["dsa"])
    strong3 = strong2 + [E("p1", 120, "project_rubric", "dsa", score=0.8)]
    show("d120 + project rubric 0.8", M.mastery(strong3, 120)["dsa"])
    show("d485 same ledger one year later, no new evidence", M.mastery(strong3, 485)["dsa"])
    rapid = led + [E(f"r{i}", 45, "quiz_item", "dsa", score=1, n_options=4, rt=2, expected_rt=60) for i in range(6)]
    show("d45 alt: 6/6 correct MCQ but each answered in 2 s", M.mastery(rapid, 45)["dsa"])


def sim_g():
    print("== G. Prerequisite propagation and topic shrinkage")
    parent = {"arrays": "dsa", "trees": "dsa", "graphs": "dsa", "dp": "dsa"}
    prereq = [("arrays", "trees"), ("trees", "graphs"), ("prog", "dsa")]
    led = [E(f"g{i}", 0, "coding_item", "graphs", score=1, difficulty="hard") for i in range(3)]
    out = M.mastery(led, 0, prereq, parent)
    for n in ("dsa", "graphs", "trees", "arrays", "dp"):
        r = out[n]
        print(f"3/3 hard coding on graphs -> {n:7} est={r['estimate']:.2f} proven={r['proven']:.2f} tested_mass={r['tested_mass']:.1f} status={r['status']}" + (f" coverage={r['coverage']:.2f}" if 'coverage' in r else ""))
    led2 = [E(f"a{i}", 0, "quiz_item", "arrays", score=0) for i in range(4)]
    out2 = M.mastery(led2, 0, prereq, parent)
    for n in ("arrays", "trees", "graphs"):
        r = out2[n]
        print(f"0/4 on arrays            -> {n:7} est={r['estimate']:.2f} status={r['status']}")


if __name__ == "__main__":
    sim_a(); sim_c(); sim_b(); sim_b2(); sim_d(); sim_f(); sim_g()
