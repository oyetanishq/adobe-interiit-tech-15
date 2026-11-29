"""Compare mastery rules on simulated students whose true knowledge we know.

Run:  python3 docs/personalisation/rules_sim.py
Standard library only, seeded: two runs print the same numbers. The results are quoted in README.md
("Decisions"). The chosen rule is the one in apps/api/src/api/roadmap/evidence.py: change RULES here to try
another threshold before changing it there.

Three kinds of student answer 4-option multiple-choice questions on one topic:
  - a guesser, who knows nothing and never learns (right 25% of the time)
  - a student who already knows the topic (slips 10% of the time)
  - a learner, who starts not knowing and learns with probability 0.10 after each question
Slip and learn rates are the handoff's (F-011). The true guess rate is 0.25, whatever the rule assumes.
"""

import random
import statistics
from math import comb

SLIP, LEARN = 0.10, 0.10
TRUE_GUESS = 0.25
STUDENTS = 20000


def step(p: float, correct: bool, guess: float) -> float:
    """One Bayesian knowledge tracing update (the same formula as apps/api/src/api/mastery.py)."""
    if correct:
        q = p * (1 - SLIP) / (p * (1 - SLIP) + (1 - p) * guess)
    else:
        q = p * SLIP / (p * SLIP + (1 - p) * (1 - guess))
    return q + (1 - q) * LEARN


def estimate_rule(threshold: float, guess: float, last_three: bool, prior: float = 0.20):
    """Mastered once the estimate reaches the threshold after 3 or more answers (and, optionally,
    the last three answers are all correct). Returns the number of answers it took, or None."""

    def run(answers: list[bool]) -> int | None:
        p = prior
        for i, ok in enumerate(answers, 1):
            p = step(p, ok, guess)
            if i >= 3 and p >= threshold and (not last_three or all(answers[i - 3 : i])):
                return i
        return None

    return run


def sitting_rule(size: int, need: int):
    """The app before the mastery model: one sitting of `size` questions with `need` correct marked the topic as shown."""

    def run(answers: list[bool]) -> int | None:
        for start in range(0, len(answers) - size + 1, size):
            if sum(answers[start : start + size]) >= need:
                return start + size
        return None

    return run


RULES = {
    "before: 2 of 2 in a weekly check": sitting_rule(2, 2),
    "before: 3 of 3 in a module check": sitting_rule(3, 3),
    "before: 4 of 5 in a topic quiz": sitting_rule(5, 4),
    "handoff: 0.80 after 3 answers (guess 0.20)": estimate_rule(0.80, 0.20, False),
    "0.95, no last-three rule (guess 0.20)": estimate_rule(0.95, 0.20, False),
    "spec: 0.95 + last three correct (guess 0.20)": estimate_rule(0.95, 0.20, True),
    "chosen: spec + guess 0.25": estimate_rule(0.95, 0.25, True),
    "chosen, after a strong grade (prior 0.45)": estimate_rule(0.95, 0.25, True, prior=0.45),
    "gateway topics: 0.98 + last three (guess 0.25)": estimate_rule(0.98, 0.25, True),
}


def guesser(n: int, rng: random.Random) -> tuple[list[bool], list[bool]]:
    return [rng.random() < TRUE_GUESS for _ in range(n)], [False] * n


def knower(n: int, rng: random.Random) -> tuple[list[bool], list[bool]]:
    return [rng.random() >= SLIP for _ in range(n)], [True] * n


def learner(n: int, rng: random.Random) -> tuple[list[bool], list[bool]]:
    known, answers, truth = False, [], []
    for _ in range(n):
        truth.append(known)
        answers.append(rng.random() >= SLIP if known else rng.random() < TRUE_GUESS)
        if not known and rng.random() < LEARN:
            known = True
    return answers, truth


def main() -> None:
    print(f"{'rule':<47} | guesser marked mastered   | already knows it         | learner (starts at zero)")
    print(f"{'':<47} | in 10 answers  in 20      | median answers  by 10    | marked before knowing   answers while knowing")
    for name, rule in RULES.items():
        rng = random.Random(7)
        in10 = in20 = 0
        for _ in range(STUDENTS):
            k = rule(guesser(20, rng)[0])
            in10 += k is not None and k <= 10
            in20 += k is not None
        took = [rule(knower(20, rng)[0]) for _ in range(STUDENTS)]
        by10 = sum(1 for k in took if k is not None and k <= 10) / STUDENTS
        median_known = statistics.median(k for k in took if k is not None)
        false = decided = 0
        extra: list[int] = []
        for _ in range(STUDENTS):
            answers, truth = learner(40, rng)
            k = rule(answers)
            if k is None:
                continue
            decided += 1
            if not truth[k - 1]:
                false += 1
            else:
                extra.append(k - truth.index(True))
        print(
            f"{name:<47} | {in10 / STUDENTS:>10.1%}  {in20 / STUDENTS:>10.1%}  | {median_known:>12}  {by10:>8.1%}  |"
            f" {false / decided:>18.1%}  {statistics.median(extra):>18}"
        )

    p = TRUE_GUESS
    print(f"\nA guesser passes a retention check of 3 of 3: {p**3:.1%}")
    print(f"A guesser passes a retention check of 4 of 5: {sum(comb(5, k) * p**k * (1 - p) ** (5 - k) for k in (4, 5)):.1%}")
    for seq in ("CCC", "CCCC", "WCC", "CCCW", "CCCCW"):
        v = 0.20
        for c in seq:
            v = step(v, c == "C", 0.25)
        print(f"guess 0.25, cold start, {seq:<5} -> {v:.3f}")
    v = 0.45
    for c in "CCC":
        v = step(v, True, 0.25)
    print(f"guess 0.25, strong grade (prior 0.45), CCC -> {v:.3f}")


if __name__ == "__main__":
    main()
