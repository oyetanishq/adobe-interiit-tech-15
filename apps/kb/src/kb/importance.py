"""Step 5: how important each skill is for a variant (plan section 8).

The weights, floor, cut-offs and marks shares come from goals.json. This file only knows how
to measure a dimension from the evidence that feeds it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import sqrt

from .evidence import Evidence
from .files import LABELS, Source
from .profiles import DIMENSIONS, STANCE_ORDER, rank

STANCE_SCORE = {"requires": 100.0, "prefers": 50.0}
VOICE_WEIGHT = {"requires": 1.0, "prefers": 0.5}
BORDERLINE = 5  # a necessity this close to a cut-off is flagged for the reviewer


@dataclass
class Row:
    skill_id: str
    necessity: int
    label: str | None  # None: below the COULD cut-off, so kept as a candidate and not published
    dimensions: dict[str, float]
    basis: str = "weighted mean"  # what set the necessity: the mean, one dimension standing alone, or a floor


@dataclass
class Scored:
    rows: dict[str, Row]
    with_data: list[str]
    missing: list[str]
    skip: str | None = None  # why the variant cannot be scored at all
    stances: dict[str, str] = field(default_factory=dict)  # evidence_id -> the stance a counted record's score implies


def score(kind: str, profile: dict, cutoffs: dict, records: list[Evidence], sources: dict[str, Source]) -> Scored:
    """Necessity and label for every skill the records mention. `records` are verified, carry a
    skill and apply to the variant being scored."""
    if profile["method"] == "marks":
        return _by_marks(profile, records, sources)
    return _by_weights(kind, profile, cutoffs, records, sources)


def label_for(necessity: int, cutoffs: dict) -> str | None:
    return next((label for label in LABELS if necessity >= cutoffs[label]), None)


def borderline(necessity: int, cutoffs: dict) -> bool:
    return any(abs(necessity - cutoffs[label]) <= BORDERLINE for label in LABELS)


def class_verdicts(records: list[Evidence], sources: dict[str, Source]) -> dict[str, str]:
    """One verdict per source class: its strongest stance."""
    out: dict[str, str] = {}
    for r in records:
        cls = sources[r.source_id].cls
        if cls not in out or STANCE_ORDER[r.stance] > STANCE_ORDER[out[cls]]:
            out[cls] = r.stance
    return out


# ---- weighted kinds ----


def _by_weights(kind: str, profile: dict, cutoffs: dict, records: list[Evidence], sources: dict[str, Source]) -> Scored:
    dims, weights = DIMENSIONS[kind], profile["weights"]
    fed = {name: _measurable(dims[name].measure, [r for r in records if dims[name].takes(name, r, sources[r.source_id])]) for name in weights}
    with_data = [name for name in weights if fed[name]]
    missing = [name for name in weights if not fed[name]]
    if not with_data:
        return Scored({}, [], missing, skip=f"no evidence for any dimension of kind {kind}")
    curves, alone, floor = profile.get("curves", {}), profile.get("alone", {}), profile.get("floor")
    scores = {name: _curved(_measure(dims[name].measure, fed[name], sources), curves.get(name)) for name in with_data}
    weight_sum = sum(weights[name] for name in with_data)  # a dimension with no data is dropped, the rest rescaled
    # A count carries no wording, so its stance is read off its score: at the MUST cut-off the
    # source in effect requires the skill, at the SHOULD cut-off it prefers it.
    stances = {}
    for name in with_data:
        for r in fed[name]:
            if r.count is not None and STANCE_ORDER[r.stance] < STANCE_ORDER["requires"]:
                value = scores[name].get(r.skill_id, 0.0)
                implied = "requires" if value >= cutoffs["MUST"] else "prefers" if value >= cutoffs["SHOULD"] else r.stance
                if STANCE_ORDER[implied] > STANCE_ORDER[r.stance]:
                    stances[r.evidence_id] = implied
    backing: dict[str, set[str]] = {}  # skill -> the source classes that require or prefer it
    for r in records:
        if stances.get(r.evidence_id, r.stance) in ("requires", "prefers"):
            backing.setdefault(r.skill_id, set()).add(sources[r.source_id].cls)

    rows: dict[str, Row] = {}
    for skill in sorted({r.skill_id for r in records}):
        value = sum(weights[name] * scores[name].get(skill, 0.0) for name in with_data) / weight_sum
        basis = "weighted mean"
        if len(with_data) == 1 and with_data[0] in alone:
            # the whole profile rests on one dimension, so nothing in it can go past what that dimension carries alone
            value, basis = alone[with_data[0]] * scores[with_data[0]].get(skill, 0.0) / 100, f"{with_data[0]} alone"
        # Silence in the other dimensions must not erase strong evidence in one, so a dimension
        # can carry a skill on its own, up to the share of its score that goals.json allows.
        for name in with_data:
            carried = alone.get(name, 0) * scores[name].get(skill, 0.0) / 100
            if carried > value:
                value, basis = carried, f"{name} alone"
        if floor and floor["dimension"] in scores and scores[floor["dimension"]].get(skill, 0.0) >= floor["at_least"] and floor["necessity"] > value:
            # the floor makes a MUST, and a MUST needs a second source class behind it
            if not floor.get("with_second_class") or len(backing.get(skill, ())) >= 2:
                value, basis = floor["necessity"], f"floor on {floor['dimension']}"
        necessity = int(value + 0.5)
        rows[skill] = Row(skill, necessity, label_for(necessity, cutoffs), {name: round(scores[name].get(skill, 0.0), 1) for name in with_data}, basis)
    return Scored(rows, with_data, missing, stances=stances)


def scorable(kind: str, profile: dict, record: Evidence, source: Source) -> bool:
    """True when the record can move a score: it feeds a dimension, and carries a count where the dimension needs one."""
    if profile["method"] == "marks":
        return rank(kind, source) == "defining" or record.count is not None
    return any(d.takes(name, record, source) and _measurable(d.measure, [record]) for name, d in DIMENSIONS[kind].items())


def _curved(scores: dict[str, float], curve: list[list[float]] | None) -> dict[str, float]:
    """Map a raw measure through a curve of [raw, score] points, in a straight line between points."""
    if not curve:
        return scores

    def through(x: float) -> float:
        if x <= curve[0][0]:
            return float(curve[0][1])
        for (x0, y0), (x1, y1) in zip(curve, curve[1:]):
            if x <= x1:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return float(curve[-1][1])

    return {skill: through(value) for skill, value in scores.items()}


def _measurable(measure: str, records: list[Evidence]) -> list[Evidence]:
    """A counted dimension can only be measured from records that carry a count."""
    return [r for r in records if r.count is not None] if measure in ("counts", "low", "scaled") else records


def _measure(measure: str, records: list[Evidence], sources: dict[str, Source]) -> dict[str, float]:
    if measure == "stance":
        out: dict[str, float] = {}
        for r in records:
            out[r.skill_id] = max(out.get(r.skill_id, 0.0), STANCE_SCORE.get(r.stance, 0.0))
        return out
    if measure == "voices":
        return _voices(records, sources)
    counted = [r for r in records if r.count is not None]
    if measure == "entrance":
        return _scaled(counted) if counted else _voices(records, sources)
    if measure == "scaled":
        return _scaled(counted)
    sums: dict[str, list[float]] = {}
    for r in counted:
        pair = sums.setdefault(r.skill_id, [0.0, 0.0])
        pair[0] += r.count
        pair[1] += r.total
    if measure == "low":
        return {skill: 100 * wilson_low(c, t) for skill, (c, t) in sums.items()}
    return {skill: 100 * c / t for skill, (c, t) in sums.items()}  # counts


def _voices(records: list[Evidence], sources: dict[str, Source]) -> dict[str, float]:
    """Share of voices in which the skill appears. A voice is one document; sources that derive
    from one another share a lineage and count as one voice between them."""

    def voice(r: Evidence) -> str:
        return sources[r.source_id].lineage or f"{r.source_id}/{r.document_id or ''}"

    voices = {voice(r) for r in records}
    best: dict[str, dict[str, float]] = {}
    for r in records:
        per_voice = best.setdefault(r.skill_id, {})
        per_voice[voice(r)] = max(per_voice.get(voice(r), 0.0), VOICE_WEIGHT.get(r.stance, 0.0))
    return {skill: 100 * sum(per_voice.values()) / len(voices) for skill, per_voice in best.items()}


def _scaled(records: list[Evidence]) -> dict[str, float]:
    sums: dict[str, list[float]] = {}
    for r in records:
        pair = sums.setdefault(r.skill_id, [0.0, 0.0])
        pair[0] += r.count
        pair[1] += r.total
    shares = {skill: c / t for skill, (c, t) in sums.items()}
    top = max(shares.values(), default=0.0)
    return {skill: 100 * share / top if top else 0.0 for skill, share in shares.items()}


def wilson_low(count: float, total: float, z: float = 1.96) -> float:
    """Lower end of the 95% interval of count / total."""
    if total <= 0:
        return 0.0
    p = count / total
    centre = p + z * z / (2 * total)
    margin = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    return max(0.0, (centre - margin) / (1 + z * z / total))


# ---- exams ----


def _by_marks(profile: dict, records: list[Evidence], sources: dict[str, Source]) -> Scored:
    """Only skills in the official syllabus are kept, ranked by marks. MUST is the set that
    carries the first must_marks percent of marks, SHOULD the next should_marks percent."""
    syllabus = [r for r in records if rank("exam", sources[r.source_id]) == "defining"]
    if not syllabus:
        return Scored({}, [], ["syllabus", "marks"], skip="no official syllabus has been collected")
    skills = sorted({r.skill_id for r in syllabus if r.stance != "absent"})
    marks = {skill: 0.0 for skill in skills}
    for r in records:
        if r.count is not None and r.skill_id in marks:
            marks[r.skill_id] += r.count
    total = sum(marks.values())
    if not total:  # no marks to rank by, so everything in the syllabus is equal
        rows = {skill: Row(skill, 100, "MUST", {}) for skill in skills}
        return Scored(rows, ["syllabus"], ["marks"])
    must, should = profile["must_marks"], profile["should_marks"]
    order = sorted(skills, key=lambda skill: (-marks[skill], skill))
    top = marks[order[0]]
    rows, carried = {}, 0.0
    for skill in order:
        share = 100 * marks[skill] / total
        label = "MUST" if carried < must else "SHOULD" if carried < must + should else "COULD"
        carried += share
        rows[skill] = Row(skill, int(100 * marks[skill] / top + 0.5), label, {"marks_share": round(share, 1)})
    return Scored(rows, ["syllabus", "marks"], [])
