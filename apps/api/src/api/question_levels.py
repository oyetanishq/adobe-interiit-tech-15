"""Which questions a quiz asks, by where the student is in the topic (docs/assessment/mastery-checks.md, "Question levels").

A module's level (1-4) says how deep its whole topic sits in the domain: every module of a topic has the same one.
A question's level (1-3) is difficulty inside the topic: 1 foundation, 2 application, 3 transfer. So the module's
*position* in its topic picks the question levels, not its level:

    lo = floor(3 * position / modules) + 1        position counts from 0
    hi = ceil(3 * (position + 1) / modules)

Six modules give 1-1, 1-1, 2-2, 2-2, 3-3, 3-3; two give 1-2, 2-3; one module gives 1-3, so its check climbs.
An early module never asks a question above its band. When the band has run out of new questions, lower levels
fill in, never higher ones.

The choice is seeded, so the same student, topic, module and length always get the same questions, and two
students get different ones. The picked questions are asked easiest first.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable

from api import bank
from api.engine import kb

FULL = (1, 3)


def band(position: int, count: int) -> tuple[int, int]:
    """The question levels a module may ask, from its 0-based position among `count` modules."""
    if count <= 0:
        return FULL
    position = max(0, min(position, count - 1))
    return math.floor(3 * position / count) + 1, math.ceil(3 * (position + 1) / count)


def module_band(module_id: str) -> tuple[int, int] | None:
    """The band of a roadmap module, or None when it is not a module of the knowledge base."""
    m = kb().modules.get(module_id)
    if m is None:
        return None
    chain = kb().chain.get(m.topic_id) or []
    ids = [x.module_id for x in chain]
    return band(ids.index(module_id), len(ids)) if module_id in ids else FULL


def current_module(topic_id: str, finished: Iterable[str]) -> str | None:
    """The topic's first module the student has not finished, or None when all are done (or it has none)."""
    done = set(finished)
    return next((m.module_id for m in kb().chain.get(topic_id) or [] if m.module_id not in done), None)


def topic_band(topic_id: str, finished: Iterable[str]) -> tuple[int, int]:
    """For a quiz on a topic with no module named: the band of the module the student is on. A topic whose
    modules are all finished, or that has none, may ask any level."""
    mid = current_module(topic_id, finished)
    return (module_band(mid) or FULL) if mid else FULL


def _level(q: bank.Question) -> int:
    return q.level if q.level in (1, 2, 3) else 1


def pick(
    pool: list[bank.Question],
    count: int,
    *,
    levels: tuple[int, int],
    met: set[str],
    wrong: set[str],
    seed: str,
    module_id: str | None = None,
) -> list[bank.Question]:
    """Up to `count` questions from `pool`.

    In order of preference:
    1. new questions in the band, taking the levels in turn from the lowest (questions written for `module_id` first);
    2. new questions under the band, the closest level first;
    3. questions met before (practice: they no longer count), ones answered wrong first, in the band, then under it.
    Nothing above the band is ever asked. The result is sorted easiest first.
    """
    lo, hi = levels
    rng = random.Random(seed)

    def ordered(qs: list[bank.Question]) -> list[bank.Question]:
        qs = sorted(qs, key=lambda q: q.id)
        rng.shuffle(qs)
        return sorted(qs, key=lambda q: (module_id is None or q.module_id != module_id))  # stable: own module first

    fresh = [q for q in pool if q.id not in met and _level(q) <= hi]
    by_level = {lv: ordered([q for q in fresh if _level(q) == lv]) for lv in range(1, hi + 1)}

    picked: list[bank.Question] = []
    # 1. the band, one level at a time
    while len(picked) < count and any(by_level[lv] for lv in range(lo, hi + 1)):
        for lv in range(lo, hi + 1):
            if by_level[lv] and len(picked) < count:
                picked.append(by_level[lv].pop(0))
    # 2. under the band, closest first
    for lv in range(lo - 1, 0, -1):
        while by_level[lv] and len(picked) < count:
            picked.append(by_level[lv].pop(0))
    # 3. practice: already met, wrong ones first
    if len(picked) < count:
        seen = [q for q in pool if q.id in met and _level(q) <= hi]
        seen = ordered(seen)
        seen.sort(key=lambda q: (q.id not in wrong, not (lo <= _level(q) <= hi)))
        picked += seen[: count - len(picked)]
    return sorted(picked, key=_level)
