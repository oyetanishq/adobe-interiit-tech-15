"""The batch: one pass over goals.json (plan sections 3, 7, 10, 11 and 12).

For each goal, a core profile per kind is built from the goal-wide evidence, then a profile
for each variant. A variant never stops the batch: it ends as done, skipped or failed.
"""

from __future__ import annotations

import re
from dataclasses import replace

from .evidence import Evidence, applies, directness
from .files import Inputs, supports_goal
from .importance import Row, borderline, class_verdicts, scorable, score
from .proficiency import class_levels, mapped_level, required_level
from .profiles import DIMENSIONS, EXPECTED, RANK_ORDER, STANCE_ORDER, rank
from .select import selected, selected_for_goal, tiers

LABEL_ORDER = {"MUST": 3, "SHOULD": 2, "COULD": 1}
AGREES = {"MUST": ("requires",), "SHOULD": ("requires", "prefers"), "COULD": ("requires", "prefers", "mentions")}
MUST_HEAVY = 0.6  # a profile with a larger share of MUST skills than this is flagged for review


def run_batch(inputs: Inputs, evidence: list[Evidence], scales: dict, *, generated_at: str, skill_names: dict[str, str] | None = None) -> dict:
    """The output document. It mirrors goals.json, with the skills under each variant."""
    tier_of, basis = tiers(inputs)
    names = skill_names or {}
    counts = {"done": 0, "skipped": 0, "failed": 0}
    goals_out = []
    for goal in inputs.goals_doc["goals"]:
        goal_id = goal["goal_id"]
        goal_evidence = [e for e in evidence if e.goal_id == goal_id]
        variants = inputs.variants_of(goal_id)

        # evidence about the whole goal builds one core per kind, which its variants are compared with
        goal_sources = {s.source_id for s in selected_for_goal(inputs, tier_of, goal_id)}
        goal_wide = [e for e in goal_evidence if applies(e, None) and e.source_id in goal_sources]
        cores = {kind: _attempt(inputs, kind, None, goal_wide, scales, names) for kind in dict.fromkeys(v.kind for v in variants)}

        variants_out = []
        for v in variants:
            chosen = {s.source_id for s in selected(inputs, tier_of, v)}
            if not chosen:
                result = _skipped("no source is selected for it")
            else:
                mine = [e for e in goal_evidence if applies(e, v.variant_id) and e.source_id in chosen]
                if not mine:
                    result = _skipped("no verified evidence has been collected for it")
                elif not any(_its_own(inputs, v, e) for e in mine):
                    result = _skipped("it has no evidence of its own, so the goal's core for its kind applies")
                else:
                    result = _attempt(inputs, v.kind, v.variant_id, mine, scales, names)
                    _compare_with_core(result, cores[v.kind])
            counts[result["run_status"]] += 1
            variants_out.append({"variant_id": v.variant_id, "kind": v.kind, **result})
        goals_out.append({"goal_id": goal_id, "cores": [{"kind": kind, **core} for kind, core in cores.items()], "variants": variants_out})
    return {
        "taxonomy_version": inputs.goals_doc.get("version"),
        "registry_version": inputs.registry_doc.get("version"),
        "generated_at": generated_at,
        "tiers": basis,
        "variants": counts,
        "goals": goals_out,
    }


def _its_own(inputs: Inputs, variant, e: Evidence) -> bool:
    """Evidence that is about this variant in particular and can move a score: it names the
    variant, or comes from a source that the registry limits to some variants of the goal."""
    source = inputs.sources[e.source_id]
    named = variant.variant_id in e.variants or variant.variant_id in e.direct_for or not supports_goal(source, variant.goal_id, inputs)
    return named and e.verified and bool(e.skill_id) and scorable(variant.kind, inputs.profiles[variant.kind], e, source)


def _skipped(note: str) -> dict:
    return {"run_status": "skipped", "run_note": note, "skills": []}


def _attempt(inputs: Inputs, kind: str, variant_id: str | None, records: list[Evidence], scales: dict, names: dict[str, str]) -> dict:
    try:
        return build_profile(inputs, kind, variant_id, records, scales, names)
    except Exception as err:  # noqa: BLE001 - one variant must never stop the batch
        return {"run_status": "failed", "run_note": f"{type(err).__name__}: {err}", "skills": []}


def build_profile(inputs: Inputs, kind: str, variant_id: str | None, records: list[Evidence], scales: dict, names: dict[str, str]) -> dict:
    """Steps 4 to 8 for one variant, or for a goal's core when variant_id is None."""
    sources, profile, cutoffs, conf = inputs.sources, inputs.profiles[kind], inputs.cutoffs, inputs.confidence
    usable = [e for e in records if e.verified and e.skill_id]
    if not usable:
        return _skipped("no verified evidence has been collected for it")
    scored = score(kind, profile, cutoffs, usable, sources)
    if scored.skip:
        return _skipped(scored.skip)

    def is_defining(e: Evidence) -> bool:
        return rank(kind, sources[e.source_id]) == "defining"

    # re-runs for stability: each leaves one source class out. A defining source is never left out.
    classes = sorted({sources[e.source_id].cls for e in usable if not is_defining(e)})
    without = {cls: [e for e in usable if is_defining(e) or sources[e.source_id].cls != cls] for cls in classes}
    reruns = {cls: score(kind, profile, cutoffs, left, sources) for cls, left in without.items()}

    usable = [replace(e, stance=scored.stances[e.evidence_id]) if e.evidence_id in scored.stances else e for e in usable]
    collected = {sources[e.source_id].cls for e in usable}
    missing_classes = [cls for cls in EXPECTED[kind] if cls not in collected]
    by_skill: dict[str, list[Evidence]] = {}
    for e in usable:
        by_skill.setdefault(e.skill_id, []).append(e)

    rows, below = [], []
    for skill, row in scored.rows.items():
        if row.label is None:
            below.append(skill)
            continue
        mine = sorted(by_skill[skill], key=lambda e: e.evidence_id)
        direct = {e.evidence_id: directness(e, sources[e.source_id], variant_id) for e in mine}
        verdicts = class_verdicts(mine, sources)
        levels = class_levels(kind, mine, direct, sources, scales)
        level, basis = required_level(kind, row.label, levels)

        flags = []
        if profile["method"] == "weighted" and borderline(row.necessity, cutoffs):
            flags.append("borderline")
        if row.label == "MUST" and not _passes_must_gate(kind, mine, direct, verdicts, sources):
            flags.append("needs_corroboration")
        if len(verdicts) == 1 and missing_classes:
            flags.append("under_researched")
        if basis == "estimated":
            flags.append("estimated_level")

        # confidence in the label
        same = sum(1 for cls in classes if _label(reruns[cls], skill) == row.label)
        parts = {
            "stability": same / len(classes) if classes else 1.0,
            "coverage": len(set(verdicts) & set(EXPECTED[kind])) / len(EXPECTED[kind]),
            "agreement": sum(1 for stance in verdicts.values() if stance in AGREES[row.label]) / len(verdicts),
            "directness": sum(1 for e in mine if direct[e.evidence_id] == "direct") / len(mine),
        }
        caps = []
        if len(verdicts) == 1 and not any(is_defining(e) for e in mine):
            caps.append(conf["caps"]["single_class"])
        if any(e.checked_by is None for e in mine):
            caps.append(conf["caps"]["not_checked_by_a_person"])
        in_label = _confidence(parts, conf["weights"], caps)

        # confidence in the level
        signalled = [e for e in mine if mapped_level(e, scales) is not None and sources[e.source_id].cls in levels]
        droppable = sorted({sources[e.source_id].cls for e in signalled if not is_defining(e)})
        kept = 0
        for cls in droppable:
            left = [e for e in mine if is_defining(e) or sources[e.source_id].cls != cls]
            kept += required_level(kind, row.label, class_levels(kind, left, direct, sources, scales))[0] == level
        level_parts = {
            "stability": kept / len(droppable) if droppable else 1.0,
            "coverage": min(len(levels), 2) / 2,
            "agreement": sum(1 for value, _ in levels.values() if abs(value - level) <= 1) / len(levels) if levels else 0.0,
            "directness": sum(1 for e in signalled if direct[e.evidence_id] == "direct") / len(signalled) if signalled else 0.0,
        }
        in_level = _confidence(level_parts, conf["weights"], caps + ([conf["caps"]["estimated_level"]] if basis == "estimated" else []))

        rows.append(
            {
                "skill_id": skill,
                "skill_name": names.get(skill, skill),
                "importance": row.label,
                "necessity_score": row.necessity,
                "necessity_basis": row.basis,
                "dimensions": row.dimensions,
                "required_proficiency": level,
                "proficiency_basis": basis,
                "confidence": {"overall": min(in_label, in_level), "importance": in_label, "proficiency": in_level},
                "flags": flags,
                "status": "proposed",
                "reason": _reason(kind, row, mine, verdicts, levels, level, basis, sources, scales),
                "evidences_supported": [_evidence_entry(kind, profile, e, direct[e.evidence_id], sources, scales) for e in mine],
            }
        )
    rows.sort(key=lambda r: (-r["necessity_score"], r["skill_id"]))
    musts = sum(1 for r in rows if r["importance"] == "MUST")
    return {
        "run_status": "done",
        "missing_classes": missing_classes,
        "missing_dimensions": scored.missing,
        "profile_flags": ["must_heavy"] if rows and musts / len(rows) > MUST_HEAVY else [],
        "to_review": sum(1 for r in rows if r["flags"]),
        "below_cutoff": sorted(below),
        "skills": rows,
    }


def _label(scored, skill: str) -> str | None:
    row = scored.rows.get(skill)
    return row.label if row else None


def _confidence(parts: dict[str, float], weights: dict[str, int], caps: list[int]) -> int:
    """Each part is 0 to 1 and the weights sum to 100, so the result is 0 to 100. A cap is the
    highest confidence a row may have in that state."""
    value = int(sum(weights[name] * parts[name] for name in weights) + 0.5)
    return min([value, *caps])


def _passes_must_gate(kind: str, records: list[Evidence], direct: dict[str, str], verdicts: dict[str, str], sources) -> bool:
    """A MUST needs a direct "requires" from a defining or strong class and support from a second
    class. A defining source passes alone."""
    requires = [e for e in records if e.stance == "requires"]
    if any(rank(kind, sources[e.source_id]) == "defining" for e in requires):
        return True
    strong = any(direct[e.evidence_id] == "direct" and rank(kind, sources[e.source_id]) == "strong" for e in requires)
    supporting = [cls for cls, stance in verdicts.items() if stance in ("requires", "prefers")]
    return strong and len(supporting) >= 2


def _evidence_entry(kind: str, profile: dict, e: Evidence, direct: str, sources, scales: dict) -> dict:
    source = sources[e.source_id]
    supports = ["relevance"] if e.stance != "absent" else []
    if profile["method"] == "weighted":
        feeds = any(d.takes(name, e, source) for name, d in DIMENSIONS[kind].items())
    else:
        feeds = rank(kind, source) == "defining" or e.count is not None
    if feeds:
        supports.append("importance")
    if mapped_level(e, scales) is not None:
        supports.append("level")
    return {
        "evidence_id": e.evidence_id,
        "source_id": e.source_id,
        "class": source.cls,
        "stance": e.stance,
        "directness": direct,
        "supports": supports,
        "locator": e.locator,
        "quote": e.quote,
    }


def _reason(kind: str, row: Row, records: list[Evidence], verdicts: dict[str, str], levels: dict, level: int, basis: str, sources, scales: dict) -> str:
    """Two or three sentences, each ending with the evidence ids behind it."""

    def strength(e: Evidence) -> tuple:
        return (STANCE_ORDER[e.stance], RANK_ORDER[rank(kind, sources[e.source_id])])

    per_class = {}
    for e in records:  # the strongest record of each class stands for it
        cls = sources[e.source_id].cls
        if cls not in per_class or strength(e) > strength(per_class[cls]):
            per_class[cls] = e
    ids = "".join(f"[{per_class[cls].evidence_id}]" for cls in sorted(per_class))
    words = ", ".join(cls.replace("_", " ") for cls in sorted(per_class))
    sentences = [f"Supported by {len(per_class)} source {'class' if len(per_class) == 1 else 'classes'}: {words} {ids}."]

    top = max(records, key=lambda e: (*strength(e), e.evidence_id))
    if top.stance in ("requires", "prefers"):
        sentences.append(f"The strongest evidence is {sources[top.source_id].name}, which {top.stance} it [{top.evidence_id}].")

    counted = [e for e in records if e.count is not None]
    if basis == "evidence":
        behind = [e for e in records if mapped_level(e, scales) is not None and sources[e.source_id].cls in levels]
        sentences.append(f"Level {level} is set by {', '.join(sorted(cls.replace('_', ' ') for cls in levels))} {''.join(f'[{e.evidence_id}]' for e in behind)}.")
    elif counted:
        e = max(counted, key=lambda e: (e.total, e.evidence_id))
        sentences.append(f"{sources[e.source_id].name} counts it in {e.count:g} of {e.total:g} [{e.evidence_id}].")
    return " ".join(sentences)


def unsupported_sentences(reason: str, evidence_ids: set[str]) -> list[str]:
    """Sentences of a reason that cite no evidence of the row. The list must be empty before a row is published."""
    out = []
    for sentence in re.split(r"(?<=\.)\s+(?=[A-Z])", reason.strip()):
        cited = set(re.findall(r"\[([^\]]+)\]", sentence))
        if not cited or not cited <= evidence_ids:
            out.append(sentence)
    return out


def _compare_with_core(result: dict, core: dict) -> None:
    """Sibling consistency: a variant that differs from its goal's core by more than one level or
    one importance class on a core skill is flagged."""
    if result["run_status"] != "done" or core["run_status"] != "done":
        return
    if len(core["missing_dimensions"]) > len(result["missing_dimensions"]):
        return  # the core rests on fewer dimensions than the variant, so it is not the yardstick
    in_core = {r["skill_id"]: r for r in core["skills"]}
    for r in result["skills"]:
        c = in_core.get(r["skill_id"])
        if c and (abs(r["required_proficiency"] - c["required_proficiency"]) > 1 or abs(LABEL_ORDER[r["importance"]] - LABEL_ORDER[c["importance"]]) > 1):
            r["flags"].append("inconsistent_with_core")
    result["to_review"] = sum(1 for r in result["skills"] if r["flags"])
