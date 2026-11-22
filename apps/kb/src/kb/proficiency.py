"""Step 6: the level a skill must be held at, 1 to 5 (plan section 9).

Each source class gives one level, mapped from the source's own scale by a crosswalk table.
The result is their weighted median. With no level signal the level is estimated from the
importance label and marked so.
"""

from __future__ import annotations

import json
from pathlib import Path

from .evidence import Evidence
from .files import Source
from .profiles import RANK_ORDER, TOP_LEVEL_KINDS, rank

RANK_WEIGHT = {"defining": 3.0, "strong": 2.0, "supporting": 1.0}
ESTIMATED = {"MUST": 3, "SHOULD": 2, "COULD": 2}
NOT_A_LEVEL_SOURCE = ("job_postings",)  # posting wording is only a tie-break in the plan, so it sets no level here


def load_crosswalks(folder: Path) -> dict:
    """The crosswalk tables, one per source scale. A scale without a table gives no level signal."""
    path = folder / "level-crosswalks.json"
    return json.loads(path.read_text()).get("scales", {}) if path.exists() else {}


def mapped_level(record: Evidence, scales: dict) -> int | None:
    scale = scales.get(record.level_scale) if record.level is not None else None
    if not scale:
        return None
    if "map" in scale:
        return scale["map"].get(str(record.level).strip().lower())
    try:
        value = float(record.level)
    except (TypeError, ValueError):
        return None
    if scale.get("identity"):
        return int(value) if value in (1, 2, 3, 4, 5) else None
    bands = scale.get("bands", [])
    for low, high, level in bands:
        if low <= value < high:
            return level
    return bands[-1][2] if bands and value == bands[-1][1] else None


def class_levels(kind: str, records: list[Evidence], direct: dict[str, str], sources: dict[str, Source], scales: dict) -> dict[str, tuple[int, float]]:
    """For each class with a level signal: its level (the median of its records, the higher of
    two middle values) and its weight (3 defining, 2 strong, 1 supporting; halved when none of
    its records is direct)."""
    by_class: dict[str, list[tuple[int, Evidence]]] = {}
    for r in records:
        level = mapped_level(r, scales)
        cls = sources[r.source_id].cls
        if level is not None and cls not in NOT_A_LEVEL_SOURCE:
            by_class.setdefault(cls, []).append((level, r))
    out: dict[str, tuple[int, float]] = {}
    for cls, found in by_class.items():
        levels = sorted(level for level, _ in found)
        best_rank = max((rank(kind, sources[r.source_id]) for _, r in found), key=RANK_ORDER.get)
        weight = RANK_WEIGHT[best_rank]
        if not any(direct[r.evidence_id] == "direct" for _, r in found):
            weight /= 2
        out[cls] = (levels[len(levels) // 2], weight)
    return out


def weighted_median(levels: dict[str, tuple[int, float]]) -> int:
    """The level at which more than half of the weight is reached. When two levels split the
    weight evenly the higher is taken, so that the student is not under-prepared."""
    half = sum(weight for _, weight in levels.values()) / 2
    reached = 0.0
    for level, weight in sorted(levels.values()):
        reached += weight
        if reached > half:
            return level
    return max(level for level, _ in levels.values())


def required_level(kind: str, label: str, levels: dict[str, tuple[int, float]]) -> tuple[int, str]:
    """(level, basis). basis is "evidence" or "estimated"."""
    if not levels:
        return ESTIMATED[label], "estimated"
    level = weighted_median(levels)
    if level == 5 and kind not in TOP_LEVEL_KINDS:
        level = 4
    return level, "evidence"
