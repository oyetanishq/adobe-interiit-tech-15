"""Step 1: which sources are read for which variant (plan section 4).

A source's tier says when it is read: core always, specific only for a variant whose depth is
"full", parked never. Until the tiers are written into the registry, the ones proposed by the
coverage rule below are used and every report says so.
"""

from __future__ import annotations

import re
from pathlib import Path

from .files import HOME_REGIONS, Inputs, Source, Variant, supports, supports_goal
from .profiles import EXPECTED

TABLE_SOURCES = ("onet", "esco")  # published as tables; any other table says "acquisition": "api" in the registry
CLASSES_WANTED = 3  # the core gives every variant this many source classes, where the registry has them
NARROW = 3  # a source that serves this many variants or fewer is specific, not broad
READ_COST = {"table": 0.1, "link": 1.0, "search": 4.0}  # relative cost of reading a source, for the greedy pick


def acquisition(s: Source) -> str:
    """How the documents of a source are obtained (plan section 5). The registry can override it."""
    if s.acquisition:
        return s.acquisition
    if s.access == "primary":
        return "collect"
    if s.access == "internal":
        return "upload"
    if s.source_id in TABLE_SOURCES:
        return "api"
    return "fetch" if s.url else "search"


def reading(s: Source) -> str:
    """Who reads the source: code (table), the model (text), or nobody until a person supplies it (person)."""
    how = acquisition(s)
    if how == "api":
        return "table"
    return "person" if how in ("upload", "collect") else "text"


def _cost(s: Source) -> float:
    if reading(s) == "table":
        return READ_COST["table"]
    return READ_COST["link"] if s.url else READ_COST["search"]


def propose_tiers(inputs: Inputs) -> dict[str, str]:
    """The coverage rule. Core: the smallest set of open sources that gives every variant
    CLASSES_WANTED source classes, taking the cheapest to read first, plus every table.
    Specific: other open sources that serve NARROW variants or fewer. Parked: the rest."""
    open_now = [s for s in inputs.sources.values() if s.access == "open"]
    serves = {s.source_id: [v for v in inputs.variants if supports(s, v, inputs)] for s in inputs.sources.values()}
    available = {v.variant_id: {s.cls for s in open_now if v in serves[s.source_id]} for v in inputs.variants}
    target = {v: min(CLASSES_WANTED, len(classes)) for v, classes in available.items()}
    have: dict[str, set[str]] = {v.variant_id: set() for v in inputs.variants}
    chosen: list[Source] = []
    while any(len(have[v]) < target[v] for v in have):
        best, best_score = None, 0.0
        for s in open_now:  # registry order, so a tie goes to the source listed first
            if s in chosen:
                continue
            gain = sum(1 for v in serves[s.source_id] if len(have[v.variant_id]) < target[v.variant_id] and s.cls not in have[v.variant_id])
            if gain / _cost(s) > best_score:
                best, best_score = s, gain / _cost(s)
        if best is None:
            break
        chosen.append(best)
        for v in serves[best.source_id]:
            have[v.variant_id].add(best.cls)
    core = {s.source_id for s in chosen} | {s.source_id for s in open_now if reading(s) == "table"}
    out: dict[str, str] = {}
    for s in inputs.sources.values():
        if s.source_id in core:
            out[s.source_id] = "core"
        elif s.access == "open" and len(serves[s.source_id]) <= NARROW:
            out[s.source_id] = "specific"
        else:
            out[s.source_id] = "parked"
    return out


def tiers(inputs: Inputs) -> tuple[dict[str, str], str]:
    """The tier of every source, and where it came from: "registry" once any source carries a
    tier (a source without one is then parked), otherwise "proposed"."""
    if any(s.tier for s in inputs.sources.values()):
        return {s.source_id: s.tier or "parked" for s in inputs.sources.values()}, "registry"
    return propose_tiers(inputs), "proposed"


def _readable(s: Source, tier: str, depth: str) -> bool:
    return s.access == "open" and (tier == "core" or (tier == "specific" and depth == "full"))


def selected(inputs: Inputs, tier_of: dict[str, str], variant: Variant) -> list[Source]:
    return [s for s in inputs.sources.values() if supports(s, variant, inputs) and _readable(s, tier_of[s.source_id], variant.depth)]


def selected_for_goal(inputs: Inputs, tier_of: dict[str, str], goal_id: str) -> list[Source]:
    """Core sources that speak for the whole goal. A goal's core profile is built from these."""
    return [s for s in inputs.sources.values() if supports_goal(s, goal_id, inputs) and _readable(s, tier_of[s.source_id], "core")]


def evidence_plan(inputs: Inputs, tier_of: dict[str, str], variant: Variant) -> dict:
    """What will be read for a variant, and which expected classes are empty and why."""
    chosen = selected(inputs, tier_of, variant)
    classes: dict[str, list[str]] = {}
    for s in chosen:
        classes.setdefault(s.cls, []).append(s.source_id)
    missing = []
    for cls in EXPECTED.get(variant.kind, ()):
        if cls in classes:
            continue
        left_out = []
        for s in inputs.sources.values():
            if s.cls != cls or not supports(s, variant, inputs):
                continue
            if s.access == "primary":
                why = "does not exist yet"
            elif s.access == "internal":
                why = "held by the institute, not handed over"
            elif tier_of[s.source_id] == "specific":
                why = "specific, and the variant's depth is core"
            else:
                why = "parked"
            left_out.append({"source_id": s.source_id, "why": why})
        missing.append({"class": cls, "left_out": left_out})
    return {
        "variant_id": variant.variant_id,
        "kind": variant.kind,
        "depth": variant.depth,
        "sources": [
            {
                "source_id": s.source_id,
                "class": s.cls,
                "tier": tier_of[s.source_id],
                "acquisition": acquisition(s),
                "read": reading(s),
                "indirect": s.region not in HOME_REGIONS,
            }
            for s in chosen
        ],
        "classes": classes,
        "missing_classes": missing,
    }


def write_tiers(path: Path, tier_of: dict[str, str]) -> None:
    """Write a "tier" line into every source of the registry, changing nothing else in the file."""
    lines = path.read_text().split("\n")
    out: list[str] = []
    current: str | None = None
    done: set[str] = set()
    has_tier = {m.group(1) for m in re.finditer(r'"source_id": "([^"]+)"(?:(?!"source_id").)*?"tier":', path.read_text(), flags=re.S)}
    for line in lines:
        m = re.match(r'^(\s*)"source_id": "([^"]+)",\s*$', line)
        if m:
            current = m.group(2)
        if current and re.match(r'^\s*"tier": ', line):
            indent = line[: len(line) - len(line.lstrip())]
            line = f'{indent}"tier": "{tier_of[current]}",'
            done.add(current)
        out.append(line)
        if current and current not in has_tier and re.match(r'^\s*"access": ', line):
            indent = line[: len(line) - len(line.lstrip())]
            out.append(f'{indent}"tier": "{tier_of[current]}",')
            done.add(current)
    left = sorted(set(tier_of) - done)
    if left:
        raise ValueError(f"could not place a tier for {', '.join(left)}: the registry is not laid out as expected")
    path.write_text("\n".join(out))
