"""A check: the ladder that replaces the quiz (docs/assessment/mastery-checks.md, 2.1).

    Rung 1  RECOGNISE   an MCQ in the module's band           ~1 min    marked by code
    Rung 2  EXPLAIN     a written item                        4-6 min   the model ticks checks twice, code counts
    Rung 3  DO          a practical                           20+ min   the grader's hidden tests

Which rungs a check reaches depends on its purpose (docs/assessment/mastery-checks.md, 4 and 8):

    daily        rung 1 only: 3-4 MCQs in the module's band (the written answer comes once per module, at its end)
    checkpoint   the module's end: MCQs, then always one written item; the module is ticked only after it
    weekly       rungs 1-2 inside its share of the 15 minutes
    practice     rungs 1-2 inside the session length (from the Mastery or Practice page)
    recheck      one written item at level 3 (an MCQ at level 3 when none is left)
    prove        rung 3: one practical, 25-40 min (rung 2 when the topic has no task left)
    testout      rung 1 only: up to 6 MCQs on the topic up to the level a passed course's grade vouches for, 15 min. Passed with
                 70% right from 3 or more (testout_passed): the topic counts as known up to that level
                 (docs/roadmap/semester-and-roadmap.md, 3.3)

A topic with an open misconception or an unverified hands-on pass starts on rung 2. After each MCQ the estimate
moves (soft BKT, evidence.py); two right in a row with p >= CLIMB climbs to rung 2, p < STOP after two or more
answers stops it early. A rung with no item the student hasn't met inside the band is skipped (a practical may be
retried, see answers.py); nothing is repeated as evidence.

Items are chosen by difficulty (difficulty.py): the unseen item whose chance of a right answer is closest to 0.70,
one per objective, the module's own items first, ties broken by a shuffle seeded on (student, topic, check).

This module is pure: the routes (routes/checks.py) load the bank, the student's state and answers, and save.
"""

from __future__ import annotations

import random
from datetime import datetime
from typing import Any

from api import answers, bank, difficulty
from api.roadmap.build import TESTOUT_MCQ, TESTOUT_MIN_MCQ, TESTOUT_MINUTES, TESTOUT_PASS
from api.roadmap.evidence import GUESS_UNSURE, bkt_soft, guess_slip

PURPOSES = ("daily", "weekly", "recheck", "checkpoint", "prove", "practice", "testout")
# the time budget in minutes: daily and module checks follow the session length the student set
BUDGET = {"weekly": 15, "recheck": 5, "prove": 40, "testout": TESTOUT_MINUTES}
SESSION_BUDGET = {"5–10 min": 7, "15–30 min": 10, "30+ min": 15}
DEFAULT_BUDGET = 10
CLIMBS = {"checkpoint", "weekly", "practice"}  # purposes that go on from MCQs to a written item
DAILY_MCQ = 4
RUNG_MINUTES = {1: 1, 2: 5, 3: 20}  # what an item of each rung is planned to take
STOP, CLIMB, TARGET = 0.40, 0.60, 0.70
MAX_MS = {1: 5 * 60_000, 2: 20 * 60_000, 3: 60 * 60_000}  # one answer's time counts up to this (idle beyond)


def budget(purpose: str, session_len: str | None, weekly_topics: int = 1) -> int:
    if purpose == "weekly":
        return max(4, BUDGET["weekly"] // max(1, weekly_topics))
    if purpose in BUDGET:
        return BUDGET[purpose]
    return SESSION_BUDGET.get(session_len or "", DEFAULT_BUDGET)


def new_state(
    topic_id: str,
    purpose: str,
    p: float,
    band: tuple[int, int],
    module_id: str | None,
    budget_min: int,
    *,
    explain_first: bool = False,
    max_mcq: int | None = None,
    llm: bool = True,
) -> dict[str, Any]:
    """A fresh check. `explain_first`: the topic has an open misconception or an unverified hands-on pass."""
    rung = 3 if purpose == "prove" else 2 if purpose == "recheck" or (explain_first and purpose in CLIMBS) else 1
    if purpose == "recheck":
        band = (3, 3)  # a re-check asks level 3 first
    if purpose == "prove":
        band = (1, 3)  # the whole topic
    if purpose == "daily" and max_mcq is None:
        max_mcq = DAILY_MCQ
    if purpose == "testout" and max_mcq is None:
        max_mcq = TESTOUT_MCQ
    return {
        "topic_id": topic_id,
        "purpose": purpose,
        "module_id": module_id,
        "band": list(band),
        "p0": round(p, 4),
        "p": round(p, 4),
        "rung": rung,
        "asked": [],
        "objectives": [],
        "spent_ms": 0,
        "budget_ms": budget_min * 60_000,
        "max_mcq": max_mcq,
        "current": None,
        "attempt": None,  # a practical waiting for the grader
        "skipped": {},  # rung -> why it was skipped
        "ended": None,  # why the check ended: done | struggling | time | no_items
        "llm": llm,
    }


def time_left(state: dict[str, Any]) -> int:
    return state["budget_ms"] - state["spent_ms"]


def fits(state: dict[str, Any], rung: int) -> bool:
    return time_left(state) >= RUNG_MINUTES[rung] * 60_000


def _seeded(seed: str, items: list[bank.Question]) -> dict[str, float]:
    rng = random.Random(seed)
    return {q.id: rng.random() for q in sorted(items, key=lambda q: q.id)}


def _fresh(state: dict[str, Any], pool: list[bank.Question], met: set[str]) -> list[bank.Question]:
    asked = {a["question_id"] for a in state["asked"]}
    hi = state["band"][1]
    return [q for q in pool if q.id not in met and q.id not in asked and (q.level or 1) <= hi]


def _new_objective(state: dict[str, Any], items: list[bank.Question]) -> list[bank.Question]:
    """Items whose objective this check hasn't asked yet; all of them when every one has been asked."""
    new = [q for q in items if not q.objective or q.objective not in state["objectives"]]
    return new or items


def pick_mcq(state: dict[str, Any], pool: list[bank.Question], met: set[str], known: dict[str, float], seed: str) -> bank.Question | None:
    """Rung 1: the unseen MCQ in the band whose chance of a right answer is closest to 0.70. When the band has
    none left, the closest level under it. Never above the band."""
    lo, _hi = state["band"]
    fresh = _fresh(state, pool, met)
    if not fresh:
        return None
    in_band = [q for q in fresh if (q.level or 1) >= lo]
    items = _new_objective(state, in_band or [q for q in fresh if (q.level or 1) == max((x.level or 1) for x in fresh)])
    tie = _seeded(seed, items)
    p = state["p"]
    own = state["module_id"]
    return min(items, key=lambda q: (own is None or q.module_id != own, round(abs(difficulty.p_right(p, difficulty.b_of(q, known), difficulty.guess(q)) - TARGET), 3), tie[q.id]))


def pick_written(state: dict[str, Any], pool: list[bank.Question], met: set[str], seed: str) -> bank.Question | None:
    """Rung 2: an unseen written item at or below the band, the module's own first, then the highest level."""
    items = _new_objective(state, _fresh(state, pool, met))
    if not items:
        return None
    tie = _seeded(seed, items)
    own = state["module_id"]
    return min(items, key=lambda q: (own is None or q.module_id != own, -(q.level or 1), tie[q.id]))


def pick_practical(state: dict[str, Any], pool: list[bank.Question], met: set[str], counted: dict[str, list[datetime]], now: datetime, seed: str) -> bank.Question | None:
    """Rung 3: an unseen task at or below the band (the highest level first); else one the student may submit
    again for credit (answers.practical_retry), the one tried longest ago first."""
    hi = state["band"][1]
    asked = {a["question_id"] for a in state["asked"]}
    fresh = _fresh(state, pool, met)
    if fresh:
        tie = _seeded(seed, fresh)
        return min(fresh, key=lambda q: (-(q.level or 1), tie[q.id]))
    again = [q for q in pool if q.id not in asked and (q.level or 1) <= hi and answers.practical_retry(counted.get(q.id, []), now) is None and q.id in met]
    if not again:
        return None
    return min(again, key=lambda q: (max(counted.get(q.id, [datetime.min])), q.id))


def record(
    state: dict[str, Any], q: bank.Question, s: float, counted: bool, ms: int | None, attempt_id: int | None = None, extra: dict[str, Any] | None = None,
    confidence: int | None = None,
) -> None:
    """One answer of the check: the estimate moves (when the answer counts) and the time is spent. A right answer
    marked "Guessing" (confidence 0) counts weakly, as it does for mastery (evidence.add_answer; B22)."""
    rung = {"mcq": 1, "written": 2, "practical": 3}[q.kind]
    if counted:
        g, sl = guess_slip(q.kind, q.level, q.cognitive_action)
        if q.kind == "mcq" and s >= 1 and confidence == 0:
            g = max(g, GUESS_UNSURE)
        state["p"] = round(bkt_soft(state["p"], s, g, sl), 4)
    spent = min(int(ms or 0), MAX_MS[rung]) if ms is not None else RUNG_MINUTES[rung] * 60_000
    state["spent_ms"] += spent
    if q.objective and q.objective not in state["objectives"]:
        state["objectives"].append(q.objective)
    state["asked"].append({"question_id": q.id, "kind": q.kind, "rung": rung, "s": round(s, 3), "counted": counted, "ms": spent, "attempt_id": attempt_id, **(extra or {})})
    state["current"] = None
    state["attempt"] = None


def _over(state: dict[str, Any]) -> str:
    return "done" if state["asked"] else "no_items"


def advance(state: dict[str, Any]) -> None:
    """After an answer: stay on the rung, climb, or end (docs/assessment/mastery-checks.md, 2.1 flow)."""
    last = state["asked"][-1]
    purpose = state["purpose"]
    if purpose == "recheck" or last["rung"] >= 2:
        state["ended"] = "done"  # a re-check is one item; a written item or a practical ends a check
        return
    mcq = [a for a in state["asked"] if a["rung"] == 1 and a["counted"]]
    climbs = purpose in CLIMBS
    out_of_mcq = state["max_mcq"] is not None and sum(1 for a in state["asked"] if a["rung"] == 1) >= state["max_mcq"]
    if len(mcq) >= 2 and state["p"] < STOP:
        state["ended"] = "struggling"
    elif climbs and len(mcq) >= 2 and all(a["s"] >= 1 for a in mcq[-2:]) and state["p"] >= CLIMB and (purpose == "checkpoint" or fits(state, 2)):
        state["rung"] = 2
    elif out_of_mcq or not fits(state, 1):
        if purpose == "checkpoint":
            state["rung"] = 2  # the module's end: its written item, whatever the time
        else:
            state["ended"] = "done" if out_of_mcq and purpose == "testout" else "time"


def skip(state: dict[str, Any], rung: int, why: str) -> None:
    """A rung with nothing to ask: note why and go to the next one, or end."""
    state["skipped"][str(rung)] = why
    purpose = state["purpose"]
    if rung == 1:
        if purpose in CLIMBS:
            state["rung"] = 2
        else:
            state["ended"] = _over(state)
    elif rung == 2:
        if (purpose == "recheck" or (purpose in CLIMBS and not state["asked"])) and "1" not in state["skipped"]:
            state["rung"] = 1  # nothing to explain (or no model): MCQs instead, one hard one for a re-check
        else:
            state["ended"] = _over(state)
    elif purpose == "prove" and "2" not in state["skipped"] and not state["asked"]:
        state["rung"] = 2  # no task to do: explain instead
    else:
        state["ended"] = _over(state)


SKIP_WHY = {
    1: "No new multiple-choice questions left for this module",
    2: "No new explain item left for this module: the proof comes from a hands-on task or the next module",
    3: "No hands-on task to do now",
    "llm": "Explain items are marked by the assistant, which is off: the proof has to come from a hands-on task",
}


def next_item(
    state: dict[str, Any],
    pools: dict[str, list[bank.Question]],
    met: set[str],
    known: dict[str, float],
    counted_tasks: dict[str, list[datetime]],
    now: datetime,
    seed: str,
) -> bank.Question | None:
    """The item to ask now, moving past rungs that have nothing to ask. None: the check is over."""
    for _ in range(6):
        if state["ended"]:
            return None
        rung = state["rung"]
        if rung == 1:
            q = pick_mcq(state, pools["mcq"], met, known, seed)
        elif rung == 2:
            if not state["llm"]:
                skip(state, 2, SKIP_WHY["llm"])
                continue
            q = pick_written(state, pools["written"], met, seed)
        else:
            q = pick_practical(state, pools["practical"], met, counted_tasks, now, seed)
        if q is not None:
            state["current"] = q.id
            return q
        skip(state, rung, SKIP_WHY[rung])
    state["ended"] = state["ended"] or "no_items"
    return None


def produced(state: dict[str, Any]) -> bool:
    """Was a rung-2 or rung-3 answer given, or was there none to give? A module check ticks the module only then."""
    return any(a["rung"] >= 2 for a in state["asked"]) or "2" in state["skipped"]


def score(state: dict[str, Any]) -> float:
    asked = state["asked"]
    return sum(a["s"] for a in asked) / len(asked) if asked else 0.0


def shown_by(state: dict[str, Any]) -> list[str]:
    """What this check showed: recognise, explain, do (a right MCQ, a written answer at half its marks or more, a
    hands-on task at 70% or more)."""
    names = {1: "recognise", 2: "explain", 3: "do"}
    return [names[r] for r in (1, 2, 3) if any(a["rung"] == r and passed(a) for a in state["asked"])]


def passed(a: dict[str, Any]) -> bool:
    """One answer of a check: right (MCQ) or at its kind's pass mark."""
    return a["s"] >= 1 if a["kind"] == "mcq" else answers.passes(a["kind"], a["s"])


def testout_passed(state: dict[str, Any]) -> bool:
    """A test-out check is passed with TESTOUT_PASS of its answers right, from TESTOUT_MIN_MCQ or more, unless it
    stopped early because the answers went wrong."""
    asked = [a for a in state["asked"] if a["rung"] == 1]
    right = sum(1 for a in asked if passed(a))
    return state["ended"] != "struggling" and len(asked) >= TESTOUT_MIN_MCQ and right >= TESTOUT_PASS * len(asked)
