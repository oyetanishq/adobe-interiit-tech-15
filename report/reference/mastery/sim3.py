import random
from math import exp, log
import mastery as M
E = M.Evidence
sig = lambda x: 1/(1+exp(-x)); logit = lambda p: log(p/(1-p))
print("== M. Mis-specified difficulty tags: model assumes hard = +1 logit, truth is +0.5 / +1 / +2 (hard-only stream, 20000 items)")
print("true_m  true_gap=0.5  true_gap=1.0  true_gap=2.0")
rng = random.Random(9)
for m_true in (0.3, 0.5, 0.7, 0.8, 0.9):
    row = []
    for gap in (0.5, 1.0, 2.0):
        led = [E(f"i{i}", 0, "quiz_item", "k", score=1.0 if rng.random() < sig(logit(m_true) - gap) else 0.0, difficulty="hard") for i in range(20000)]
        row.append(M._compute(led, 0, (), {}, True)["k"]["tested_estimate"])
    print(f"{m_true:5.2f}   " + "   ".join(f"{x:10.3f}" for x in row))
print("== N. Same, but a balanced easy/medium/hard mix (errors partly cancel)")
for m_true in (0.3, 0.5, 0.7, 0.8, 0.9):
    row = []
    for gap in (0.5, 1.0, 2.0):
        led = []
        for i in range(21000):
            d = ("easy", "medium", "hard")[i % 3]
            off = {"easy": -gap, "medium": 0.0, "hard": gap}[d]
            led.append(E(f"i{i}", 0, "quiz_item", "k", score=1.0 if rng.random() < sig(logit(m_true) - off) else 0.0, difficulty=d))
        row.append(M._compute(led, 0, (), {}, True)["k"]["tested_estimate"])
    print(f"{m_true:5.2f}   " + "   ".join(f"{x:10.3f}" for x in row))
print("== O. Learner who improves: true m 0.35 for 10 items, then 0.85 (after study). Estimate after each block of 5 items")
rng = random.Random(21)
tot = [0.0] * 8; N = 2000
for j in range(N):
    led = []
    for b in range(8):
        m_true = 0.35 if b < 2 else 0.85
        for i in range(5):
            d = ("medium", "hard")[i % 2]
            led.append(E(f"b{b}i{i}", b * 7.0, "quiz_item", "k", score=1.0 if rng.random() < sig(logit(m_true) - M.DIFFICULTY[d]) else 0.0, difficulty=d))
        tot[b] += M._compute(led, b * 7.0, (), {}, True)["k"]["tested_estimate"]
print("weekly blocks:", " ".join(f"{x/N:.2f}" for x in tot), "(truth: 0.35 0.35 then 0.85)")
