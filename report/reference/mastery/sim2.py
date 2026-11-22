import random
from math import exp, log
import mastery as M
E = M.Evidence
sig = lambda x: 1/(1+exp(-x)); logit = lambda p: log(p/(1-p))

print("== H. Clean successes needed for MASTERED from a cold start (tested-only posterior, z=0.8416, T_m=0.70)")
for label, kw in [("medium quiz item (open response)", dict(source="quiz_item")),
                  ("medium quiz item (4-option MCQ)", dict(source="quiz_item", n_options=4)),
                  ("hard quiz item (open response)", dict(source="quiz_item", difficulty="hard")),
                  ("hard timed item", dict(source="timed_item", difficulty="hard", timed=True)),
                  ("hard coding item", dict(source="coding_item", difficulty="hard", timed=True)),
                  ("easy quiz item (open response)", dict(source="quiz_item", difficulty="easy"))]:
    n = None
    for k in range(1, 60):
        led = [E(f"i{i}", 0, "k", "k", **kw) if False else E(f"i{i}", 0, kw["source"], "k", score=1.0, **{a:b for a,b in kw.items() if a!="source"}) for i in range(k)]
        if M.mastery(led, 0)["k"]["demonstrated"]:
            n = k; break
    # one miss in the middle: how many successes then?
    m = None
    for k in range(1, 80):
        led = [E(f"i{i}", 0, kw["source"], "k", score=1.0, **{a:b for a,b in kw.items() if a!="source"}) for i in range(k)]
        led.append(E("miss", 0, kw["source"], "k", score=0.0, **{a:b for a,b in kw.items() if a!="source"}))
        if M.mastery(led, 0)["k"]["demonstrated"]:
            m = k; break
    print(f"{label:36} all-correct: {n:>3}   with one miss: {m}")

print("== I. Days until MASTERED lapses with no new evidence (item half-life 120 d)")
for label, k in [("just mastered: 4 hard coding", 4), ("6 hard coding", 6), ("10 hard coding", 10), ("20 hard coding", 20)]:
    led = [E(f"i{i}", 0, "coding_item", "k", score=1.0, difficulty="hard", timed=True) for i in range(k)]
    d = next((d for d in range(0, 2000) if not M.mastery(led, d)["k"]["demonstrated"]), None)
    print(f"{label:30} lapses after {d} days")

print("== J. Calibration of next-item prediction after n items (5000 learners, true m ~ Uniform(0.15,0.95))")
rng = random.Random(11)
for n_items in (3, 5, 10, 20):
    bins = {}; brier = 0.0; brier_base = 0.0; N = 5000
    for j in range(N):
        m_true = rng.uniform(0.15, 0.95)
        led = []
        for i in range(n_items):
            d = ("easy", "medium", "hard")[i % 3]
            ok = rng.random() < sig(logit(m_true) - M.DIFFICULTY[d])
            led.append(E(f"i{i}", 0, "quiz_item", "k", score=1.0 if ok else 0.0, difficulty=d))
        est = M._compute(led, 0, (), {}, True)["k"]["estimate"]
        d = "medium"
        p = est
        y = 1.0 if rng.random() < m_true else 0.0
        brier += (p - y) ** 2; brier_base += (0.55 - y) ** 2
        b = min(9, int(p * 10)); acc = bins.setdefault(b, [0, 0.0, 0.0]); acc[0] += 1; acc[1] += p; acc[2] += y
    ece = sum(abs(v[1] - v[2]) for v in bins.values()) / N
    print(f"n={n_items:2}: Brier={brier/N:.4f} (constant 0.55 baseline {brier_base/N:.4f})  ECE={ece:.3f}")

print("== K. Width of the 80% band and |estimate - truth| after n medium/hard items (2000 learners per n)")
rng = random.Random(5)
for n_items in (0, 3, 5, 8, 12, 20):
    w = 0.0; err = 0.0; N = 2000
    for j in range(N):
        m_true = rng.uniform(0.15, 0.95)
        led = []
        for i in range(n_items):
            d = ("medium", "hard")[i % 2]
            ok = rng.random() < sig(logit(m_true) - M.DIFFICULTY[d])
            led.append(E(f"i{i}", 0, "quiz_item", "k", score=1.0 if ok else 0.0, difficulty=d))
        r = M._compute(led, 0, (), {}, True).get("k") or M.readout({})
        w += r["high"] - r["low"]; err += abs(r["estimate"] - m_true)
    print(f"n={n_items:2}: mean band width={w/N:.2f}  mean abs error={err/N:.3f}")

print("== L. Source weights from validity coefficients: n_eq = r^2 (1-rho1) / (rho1 (1-r^2))")
for rho1 in (0.10, 0.15, 0.20):
    print(f"rho1={rho1:.2f}: " + "  ".join(f"r={r:.2f}->{r*r*(1-rho1)/(rho1*(1-r*r)):.2f}" for r in (0.29, 0.34, 0.39, 0.50, 0.60)))
