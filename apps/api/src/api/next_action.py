"""One next-action score (strategy B9, handoff F-010 + F-033). Pure: no database.

Every candidate that passes the gates gets one utility

    U = clip(0.475 m + 0.275 g + 0.25 d - 0.125 c, 0, 1)

with the starting weights the mean of the handoff's two rows (F-010: 0.45 0.35 0.20 0.15; F-033: 0.50 0.20 0.30
0.10), so neither row's intent is lost before logged data can fit them.

- m, expected mastery gain: 1 - the topic's current estimate (what is left to learn there). A topic never tested
  starts at UNTESTED_GAIN (the plan begins at its start, so much is left). A stuck topic halves it: more of the same
  method is what has not been working. Course self-study has no topic estimate: NEUTRAL. A review of a weekly-check
  gap uses the Beta-smoothed share wrong, 1 - (1 + correct) / (2 + total).
- g, goal relevance: the module's weight for the goal in [0, 1] (its necessity), else by class (MUST 1.0,
  SHOULD 0.6, other 0.3). Course work 0.4: it matters for grades, not for the goal.
- d, deadline relevance: partly done today 1.0; planned today 0.8, course work up to 1.0 as its exam gets close
  (within EXAM_DAYS); this week's check gap 0.5; work planned for a later day 0.1.
- c, cost: the percentile of the candidate's minutes among all candidates (0 the shortest, 1 the longest).

Gates, before scoring: the work is open (not done, moved or skipped). Started work is kept sensible by a resume
gate: while something is partly done, another candidate can win only if its U beats the best started one by
RESUME_MARGIN. Bands: HIGH U >= 0.70 shows one action; MEDIUM 0.45-0.70 adds the runner-up to compare; LOW < 0.45
offers a short diagnostic instead of guessing.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

W_M, W_G, W_D, W_C = 0.475, 0.275, 0.25, 0.125
HIGH, MEDIUM = 0.70, 0.45
RESUME_MARGIN = 0.15
UNTESTED_GAIN = 0.7
NEUTRAL = 0.5
STUCK_FACTOR = 0.5
EXAM_DAYS = 14
CLASS_RELEVANCE = {"MUST": 1.0, "SHOULD": 0.6}
COURSE_RELEVANCE = 0.4
D_PARTIAL, D_TODAY, D_GAP, D_LATER = 1.0, 0.8, 0.5, 0.1

FACTOR_TEXT = {
    "m": "Room to learn: {pct}% of this topic is still to master",
    "g": "Goal relevance: {pct}% weight for your goal",
    "d": "Timing: {when}",
    "c": "Length: longer than {pct}% of today’s options",
}


@dataclass
class Candidate:
    id: str
    title: str
    minutes: int
    m: float
    g: float
    d: float
    partial: bool = False
    when: str = ""  # a short phrase for the timing factor
    data: dict[str, Any] = field(default_factory=dict)  # what the route needs to show it
    c: float = 0.0
    u: float = 0.0


def clip(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def utility(m: float, g: float, d: float, c: float) -> float:
    return round(clip(W_M * m + W_G * g + W_D * d - W_C * c), 4)


def band(u: float) -> str:
    return "HIGH" if u >= HIGH else "MEDIUM" if u >= MEDIUM else "LOW"


def gain(estimate: float | None, stuck: bool = False) -> float:
    """m from a topic's current estimate (None: never tested)."""
    m = UNTESTED_GAIN if estimate is None else clip(1 - estimate)
    return round(m * (STUCK_FACTOR if stuck else 1.0), 4)


def relevance(weight: float | None, cls: str | None, kind: str = "goal") -> float:
    if kind == "semester":
        return COURSE_RELEVANCE
    if isinstance(weight, (int, float)):
        return clip(weight / 100 if weight > 1 else float(weight))
    return CLASS_RELEVANCE.get(cls or "", 0.3)


def exam_deadline(days_to_exam: int | None) -> float:
    """d for course work: planned today (0.8), rising to 1.0 as the exam gets within EXAM_DAYS."""
    if days_to_exam is None or days_to_exam < 0 or days_to_exam > EXAM_DAYS:
        return D_TODAY
    return round(D_TODAY + (1 - D_TODAY) * (1 - days_to_exam / EXAM_DAYS), 4)


def cost_percentiles(minutes: list[int]) -> list[float]:
    """Each value's percentile among all of them, ties sharing their mean rank: 0 the shortest, 1 the longest."""
    n = len(minutes)
    if n <= 1:
        return [0.0] * n
    out = []
    for x in minutes:
        below = sum(1 for y in minutes if y < x)
        same = sum(1 for y in minutes if y == x) - 1
        out.append(round((below + same / 2) / (n - 1), 4))
    return out


def factors(c: Candidate) -> list[dict[str, Any]]:
    """The two factors that added most to U (cost counts when it took the most away), for the why (B4)."""
    parts = [("m", c.m, W_M * c.m), ("g", c.g, W_G * c.g), ("d", c.d, W_D * c.d), ("c", c.c, -W_C * c.c)]
    top = sorted(parts, key=lambda p: abs(p[2]), reverse=True)[:2]
    out = []
    for name, value, contrib in top:
        text = FACTOR_TEXT[name].format(pct=round(100 * value), when=c.when or "on today’s plan")
        out.append({"factor": name, "value": round(value, 3), "contribution": round(contrib, 3), "text": text})
    return out


def rank(cands: list[Candidate]) -> list[Candidate]:
    """Score every candidate and order them, best first, the resume gate applied."""
    for c, pct in zip(cands, cost_percentiles([c.minutes for c in cands]), strict=True):
        c.c = pct
        c.u = utility(c.m, c.g, c.d, c.c)
    started = [c for c in cands if c.partial]
    floor = max((c.u for c in started), default=None)

    def key(c: Candidate) -> tuple:
        # an unstarted option must clear the best started one by the margin to come first
        beats = floor is None or c.partial or c.u >= floor + RESUME_MARGIN
        return (not beats, -c.u, c.minutes, c.id)

    return sorted(cands, key=key)


def decide(cands: list[Candidate]) -> dict[str, Any] | None:
    """The pick, its band, the runner-up for MEDIUM, and the scored candidate set (for the log)."""
    if not cands:
        return None
    ranked = rank(cands)
    top = ranked[0]
    b = band(top.u)
    return {
        "top": top,
        "band": b,
        "second": ranked[1] if b == "MEDIUM" and len(ranked) > 1 else None,
        "diagnostic": b == "LOW",
        "factors": factors(top),
        "candidates": [log_row(c) for c in ranked],
    }


def log_row(c: Candidate) -> dict[str, Any]:
    row = asdict(c)
    row.pop("data", None)
    row.pop("title", None)
    row.pop("when", None)
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()}
