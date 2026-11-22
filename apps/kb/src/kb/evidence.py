"""Evidence records: one claim that one source makes about one skill (plan section 5).

A record is either a row read from a table by code, or a claim the model extracted from a
text whose quoted span code has found in the source. Either way `verified` is true; a record
that is not verified is never scored.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path

from .files import HOME_REGIONS, Inputs, Source
from .profiles import STANCES


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    source_id: str
    goal_id: str
    skill_id: str | None  # None: the phrase matched no canonical skill and waits in the candidate queue
    stance: str = "mentions"
    variants: tuple[str, ...] = ()  # empty: the claim is about the whole goal
    direct_for: tuple[str, ...] = ()  # goal-wide evidence that is nonetheless about these variants in particular
    dimension: str | None = None  # set by an adapter that measured one dimension directly
    count: float | None = None  # postings that list the skill, marks on it, panel votes for it ...
    total: float | None = None  # ... out of this many
    level: float | str | None = None  # a level signal, in the source's own scale
    level_scale: str | None = None
    document_id: str | None = None
    locator: str = ""
    quote: str | None = None
    phrase: str = ""
    senior: bool = False  # about a more senior level than entry
    verified: bool = False
    checked_by: str | None = None


def applies(e: Evidence, variant_id: str | None) -> bool:
    """Goal-wide evidence applies to every variant. A goal's core (variant_id None) takes only goal-wide evidence."""
    if variant_id is None:
        return not e.variants
    return not e.variants or variant_id in e.variants


def directness(e: Evidence, source: Source, variant_id: str | None) -> str:
    """direct: about this variant, from India or global, at entry level.
    adjacent: another region or a more senior level. generic: about the goal, not this variant.
    It depends on the variant, so it is worked out on use and never stored on the record."""
    if source.region not in HOME_REGIONS or e.senior:
        return "adjacent"
    if variant_id is None or variant_id in e.variants or variant_id in e.direct_for:
        return "direct"
    return "generic"


def load_evidence(path: Path, inputs: Inputs) -> tuple[list[Evidence], list[str]]:
    """Read one JSON record per line. Returns the records and what is wrong with the file."""
    names = {f.name for f in fields(Evidence)}
    variant_ids = {v.variant_id: v.goal_id for v in inputs.variants}
    goal_ids = set(inputs.goal_ids)
    records: list[Evidence] = []
    wrong: list[str] = []
    seen: set[str] = set()
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        if not line.strip():
            continue
        where = f"{path.name} line {number}"
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as err:
            wrong.append(f"{where}: not valid JSON ({err.msg})")
            continue
        unknown = sorted(set(raw) - names)
        if unknown:
            wrong.append(f"{where}: unknown field {', '.join(unknown)}")
            continue
        missing = [k for k in ("evidence_id", "source_id", "goal_id") if not raw.get(k)]
        if missing:
            wrong.append(f"{where}: no {', '.join(missing)}")
            continue
        raw["variants"] = tuple(raw.get("variants", ()))
        raw["direct_for"] = tuple(raw.get("direct_for", ()))
        raw.setdefault("skill_id", None)
        e = Evidence(**raw)
        if e.evidence_id in seen:
            wrong.append(f"{where}: evidence_id {e.evidence_id} is used twice")
        seen.add(e.evidence_id)
        if e.source_id not in inputs.sources:
            wrong.append(f"{where}: source {e.source_id} is not in the registry")
        if e.goal_id not in goal_ids:
            wrong.append(f"{where}: goal {e.goal_id} is not in goals.json")
        for v in e.variants + e.direct_for:
            if variant_ids.get(v) != e.goal_id:
                wrong.append(f"{where}: {v} is not a variant of {e.goal_id}")
        if e.stance not in STANCES:
            wrong.append(f"{where}: stance {e.stance} is not one of {', '.join(STANCES)}")
        if (e.count is None) != (e.total is None):
            wrong.append(f"{where}: count and total must be given together")
        elif e.count is not None and not 0 <= e.count <= e.total:
            wrong.append(f"{where}: count must lie between 0 and total")
        elif e.total is not None and e.total <= 0:
            wrong.append(f"{where}: total must be above 0")
        if (e.level is None) != (e.level_scale is None):
            wrong.append(f"{where}: level and level_scale must be given together")
        records.append(e)
    return records, wrong
