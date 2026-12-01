"""Several goals at once (strategy B15, handoff F-035).

The profile's `goal` is the primary goal. `goals` (optional) lists the student's other goals, ranked:
[{"variant_id", "hard_date", "rank", "share"}]. Each other goal gets `share` of the goal minutes (over a week, in
blocks, see allot) until its own hard date; the primary goal gets the rest, so it keeps at least 1 - MAX_OTHER_SHARE.

Each goal is a lane. Lanes are ordered by hard date, then rank (the primary is rank 0), so the goal due first
comes first. A module that more than one goal needs is planned once, in the lane of the earliest-due goal that
needs it (mastery is per topic, so the work counts for every goal). With no other goals there is one lane and
the planner takes its old path unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .kb import KB, KBError

MAX_OTHER_GOALS = 3
MAX_OTHER_SHARE = 0.8  # the primary goal keeps at least 20% of the goal minutes
MIN_SHARE = 0.05
DEFAULT_SHARES = (0.3, 0.2, 0.1)  # by rank, when the student gives no share
BLOCK_MINUTES = 60  # goal minutes are handed to the goals in blocks this long (like semester self-study)


@dataclass(frozen=True)
class Lane:
    variant_id: str
    hard: date
    rank: int  # 0 is the primary goal
    share: float  # of the goal minutes over a week; the primary's is what the others leave
    primary: bool


def other_goals(profile: dict) -> list[dict]:
    return list(profile.get("goals") or [])


def permille(share: float) -> int:
    """A share in whole thousandths, so the daily split has no float rounding."""
    return int(round(float(share) * 1000))


def check_goals(kb: KB, profile: dict) -> None:
    """Reject a malformed `goals` list with a named error."""
    goals = profile.get("goals")
    if not goals:
        return
    if not isinstance(goals, list):
        raise KBError("BAD_GOALS", "goals must be a list")
    if len(goals) > MAX_OTHER_GOALS:
        raise KBError("BAD_GOALS", f"at most {MAX_OTHER_GOALS} other goals besides the primary one")
    primary = profile["goal"]["variant_id"]
    seen: set[str] = set()
    ranks: set[int] = set()
    total = 0
    for g in goals:
        vid = g.get("variant_id") if isinstance(g, dict) else None
        if vid not in kb.variants:
            raise KBError("UNKNOWN_GOAL", f"unknown goal {vid!r}")
        if vid == primary:
            raise KBError("BAD_GOALS", f"{vid} is already the primary goal")
        if vid in seen:
            raise KBError("BAD_GOALS", f"{vid} is listed twice")
        seen.add(vid)
        try:
            date.fromisoformat(g["hard_date"])
        except (KeyError, TypeError, ValueError) as exc:
            raise KBError("BAD_GOALS", f"goal {vid} needs an ISO hard_date") from exc
        rank = g.get("rank")
        if not isinstance(rank, int) or isinstance(rank, bool) or rank < 1 or rank in ranks:
            raise KBError("BAD_GOALS", f"goal {vid} needs a unique rank of 1 or more")
        ranks.add(rank)
        share = g.get("share")
        if not isinstance(share, (int, float)) or isinstance(share, bool) or permille(share) < permille(MIN_SHARE):
            raise KBError("BAD_SHARE", f"goal {vid} needs a share of at least {MIN_SHARE}")
        total += permille(share)
    if total > permille(MAX_OTHER_SHARE):
        raise KBError("BAD_SHARE", f"the other goals' shares add up to {total / 1000:g}; at most {MAX_OTHER_SHARE:g}, so the primary goal keeps {1 - MAX_OTHER_SHARE:.0%}")


def lanes(profile: dict, hard: date) -> list[Lane]:
    """Every goal as a lane, in planning order: earliest hard date first, then rank."""
    others = sorted(other_goals(profile), key=lambda g: (g["rank"], g["variant_id"]))
    rest = 1000 - sum(permille(g["share"]) for g in others)
    out = [Lane(profile["goal"]["variant_id"], hard, 0, rest / 1000, True)]
    out += [Lane(g["variant_id"], date.fromisoformat(g["hard_date"]), int(g["rank"]), permille(g["share"]) / 1000, False) for g in others]
    return sorted(out, key=lambda lane: (lane.hard, lane.rank))


def allot(days: list[tuple[date, int]], lanes_: list[Lane], min_part: int) -> list[list[int]]:
    """Each day's goal minutes per lane (in lane order). The minutes go out in blocks of up to BLOCK_MINUTES (a
    last piece under `min_part` joins the block before it), each block to the goal furthest behind its share so
    far, ties to the better rank. So every goal gets its share over a week without slivers too short to study in.
    An other goal takes part up to its own hard date; the primary takes the rest of the shares, and after its
    date the best-ranked goal still running does. Pure and deterministic: the verifier calls it again."""
    n = len(lanes_)
    deficit = [0] * n
    out: list[list[int]] = []
    for d, free in days:
        caps = [0] * n
        running = [i for i in range(n) if d <= lanes_[i].hard]
        if running and free > 0:
            share = {i: permille(lanes_[i].share) for i in running if not lanes_[i].primary}
            receiver = min(running, key=lambda i: lanes_[i].rank)
            share[receiver] = share.get(receiver, 0) + 1000 - sum(share.values())
            rest = free
            while rest > 0:
                size = min(BLOCK_MINUTES, rest)
                if rest - size < min_part:
                    size = rest
                for i in running:
                    deficit[i] += share[i] * size
                pick = max(running, key=lambda i: (deficit[i], -lanes_[i].rank))
                deficit[pick] -= 1000 * size
                caps[pick] += size
                rest -= size
        out.append(caps)
    return out
