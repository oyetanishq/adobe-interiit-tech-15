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

The second part (`checks`, docs/assessment/mastery-checks.md section 7) compares today's quiz with the new check on three
made-up students (beginner, intermediate, strong) whose real skill we set: answers come from an item-response model
with the bank's levels, so an easy question is easy to get right without the skill. It counts false mastery (marked
mastered while the real skill is under 0.6; goal under 5%) and the items and minutes the strong student needs
(goal: no more items than today).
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


# ---------------------------------------------------------------- checks against today's quiz (mastery-checks.md 7)

MASTERY, RUNG_MIN = 0.95, {"mcq": 1, "written": 5}
WRITTEN_PASS = 0.5  # a written answer passes at half its marks (api/answers.py WRITTEN_PASS)
ITEM_B = {1: -1.0, 2: 0.0, 3: 1.0}  # an item's difficulty by level (api/difficulty.py START_B)
TRUE_G = {1: 0.30, 2: 0.25, 3: 0.20}  # how guessable an MCQ of each level really is
WRITTEN_B = 0.6  # explaining is harder than recognising
SKILL_BAR = 0.6  # "really knows it"
STUDENT_KINDS = {"beginner": (0.10, 0.40), "intermediate": (0.40, 0.75), "strong": (0.75, 0.95)}
GROWTH = 0.015  # real skill gained per item worked through
MAX_ITEMS = 40
SIM_STUDENTS = 4000


def sigma(x: float) -> float:
    from math import exp

    return 1 / (1 + exp(-x))


def theta(skill: float) -> float:
    return 4 * (skill - 0.5)  # real skill 0..1 on the ability scale -2..2


def answer_mcq(skill: float, level: int, rng: random.Random) -> bool:
    g = TRUE_G[level]
    return rng.random() < g + (1 - g) * sigma(1.7 * (theta(skill) - ITEM_B[level]))


def answer_written(skill: float, rng: random.Random) -> float:
    return min(1.0, max(0.0, sigma(1.7 * (theta(skill) - WRITTEN_B)) + rng.gauss(0, 0.08)))


def soft(p: float, s: float, guess: float, slip: float) -> float:
    """api/roadmap/evidence.py bkt_soft"""
    yes = s * (1 - slip) + (1 - s) * slip
    no = s * guess + (1 - s) * (1 - guess)
    q = p * yes / (p * yes + (1 - p) * no)
    return q + (1 - q) * LEARN


def guess_slip(kind: str, level: int) -> tuple[float, float]:
    """api/roadmap/evidence.py guess_slip"""
    if kind == "written":
        return 0.05, SLIP
    return {1: (0.30, 0.08), 2: (0.25, SLIP), 3: (0.20, 0.12)}[level]


def old_quiz(skill: float, rng: random.Random) -> tuple[int | None, int, float]:
    """Today: quizzes of 5 MCQs at any level, BKT with guess 0.25, mastered at 0.95 with the last three right.
    Returns (items to mastery or None, minutes, real skill when marked)."""
    p, last, n = 0.20, [], 0
    while n < MAX_ITEMS:
        for _ in range(5):
            level = rng.choice((1, 1, 2, 2, 3))  # a module's quiz leaned on its easier questions
            ok = answer_mcq(skill, level, rng)
            p = step(p, ok, 0.25)
            n += 1
            last = (last + [ok])[-3:]
            skill = min(1.0, skill + GROWTH)
            if n >= 3 and len(last) == 3 and all(last) and p >= MASTERY:
                return n, n * RUNG_MIN["mcq"], skill - GROWTH
    return None, n, skill


def new_check(skill: float, rng: random.Random, budget: int = 10) -> tuple[int | None, int, float]:
    """The check: MCQs at the level closest to a 70% chance, two right with p >= 0.60 climbs to a written item,
    p < 0.40 after two stops; partial credit; mastered at 0.95 with the last three right and a written answer at
    half its marks or more (the produce rule)."""
    p, last, n, minutes, produced = 0.20, [], 0, 0, False
    while n < MAX_ITEMS:
        spent, mcq, rung = 0, [], 1
        while spent < budget and n < MAX_ITEMS:
            if rung == 1:
                level = min((1, 2, 3), key=lambda lv: abs(TRUE_G[lv] + (1 - TRUE_G[lv]) * sigma(theta(p) - ITEM_B[lv]) - 0.70))
                ok = answer_mcq(skill, level, rng)
                p = soft(p, float(ok), *guess_slip("mcq", level))
                mcq.append(ok)
                spent += RUNG_MIN["mcq"]
            else:
                s = answer_written(skill, rng)
                ok = s >= WRITTEN_PASS
                p = soft(p, s, *guess_slip("written", 3))
                produced |= ok
                spent += RUNG_MIN["written"]
            n += 1
            last = (last + [ok])[-3:]
            skill = min(1.0, skill + GROWTH)
            if n >= 3 and len(last) == 3 and all(last) and p >= MASTERY and produced:
                return n, minutes + spent, skill - GROWTH
            if rung == 2:
                break  # a written item ends the check
            if len(mcq) >= 2 and p < 0.40:
                break  # struggling: stop early, study first
            if len(mcq) >= 2 and all(mcq[-2:]) and p >= 0.60:
                rung = 2
        minutes += spent
        skill = min(1.0, skill + 2 * GROWTH)  # between checks the student studies
    return None, minutes, skill


def checks() -> None:
    print("\nChecks against today's quiz (docs/assessment/mastery-checks.md, section 7)")
    print(f"{'student':<13} {'flow':<13} | mastered  false mastery | median items  median minutes")
    for kind, (lo, hi) in STUDENT_KINDS.items():
        for name, flow in (("today's quiz", old_quiz), ("check", new_check)):
            rng = random.Random(11)
            marked = false = 0
            items, minutes = [], []
            for _ in range(SIM_STUDENTS):
                n, mins, real = flow(rng.uniform(lo, hi), rng)
                if n is None:
                    continue
                marked += 1
                false += real < SKILL_BAR
                items.append(n)
                minutes.append(mins)
            med = (lambda xs: f"{statistics.median(xs):>12}") if items else (lambda xs: f"{'-':>12}")
            print(f"{kind:<13} {name:<13} | {marked / SIM_STUDENTS:>8.1%}  {(false / marked if marked else 0):>13.1%} | {med(items)}  {med(minutes):>14}")


if __name__ == "__main__":
    main()
    checks()
