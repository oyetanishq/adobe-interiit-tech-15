"""The two input files: goals.json and source-registry.json.

Every number that decides a score is read from goals.json: the weights of each kind, the
floors, the cut-offs and the confidence numbers. None of them is written in code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
TAXONOMY = HERE / "taxonomy"
DATA = HERE / "data"  # raw downloads (not in git), the manifest, evidence, reports and the output
SKILLS_FILE = HERE.parent / "data-crawl" / "taxonomy" / "new-skills.csv"  # the one skill list the apps share

TIERS = ("core", "specific", "parked")
DEPTHS = ("core", "full")
LABELS = ("MUST", "SHOULD", "COULD")
CONFIDENCE_PARTS = ("stability", "coverage", "agreement", "directness")
CONFIDENCE_CAPS = ("single_class", "not_checked_by_a_person", "estimated_level")
HOME_REGIONS = ("IN", "global", "institute")  # evidence from any other region is indirect


@dataclass(frozen=True)
class Variant:
    goal_id: str
    variant_id: str
    name: str
    kind: str
    depth: str = "core"


@dataclass(frozen=True)
class Source:
    source_id: str
    name: str
    cls: str
    region: str
    url: str | None
    access: str
    goals: tuple[str, ...]
    variants: tuple[str, ...] = ()
    tier: str | None = None
    acquisition: str | None = None
    lineage: str | None = None


@dataclass
class Inputs:
    goals_doc: dict
    registry_doc: dict
    variants: list[Variant]  # in file order
    sources: dict[str, Source]  # in file order

    @property
    def profiles(self) -> dict:
        return self.goals_doc.get("kind_profiles", {})

    @property
    def cutoffs(self) -> dict:
        return self.goals_doc.get("necessity_cutoffs", {})

    @property
    def confidence(self) -> dict:
        return self.goals_doc.get("confidence", {})

    @property
    def goal_ids(self) -> list[str]:
        return [g["goal_id"] for g in self.goals_doc.get("goals", [])]

    def variants_of(self, goal_id: str) -> list[Variant]:
        return [v for v in self.variants if v.goal_id == goal_id]


def load_inputs(folder: Path = TAXONOMY) -> Inputs:
    goals_doc = json.loads((folder / "goals.json").read_text())
    registry_doc = json.loads((folder / "source-registry.json").read_text())
    variants = [
        Variant(g["goal_id"], v["variant_id"], v.get("name", v["variant_id"]), v["kind"], v.get("depth", "core"))
        for g in goals_doc.get("goals", [])
        for v in g.get("variants", [])
    ]
    sources = {
        s["source_id"]: Source(
            source_id=s["source_id"],
            name=s.get("name", s["source_id"]),
            cls=s["class"],
            region=s.get("region", "global"),
            url=s.get("url"),
            access=s.get("access", "open"),
            goals=tuple(s.get("goals", [])),
            variants=tuple(s.get("variants", [])),
            tier=s.get("tier"),
            acquisition=s.get("acquisition"),
            lineage=s.get("lineage"),
        )
        for s in registry_doc.get("sources", [])
    }
    return Inputs(goals_doc, registry_doc, variants, sources)


def supports(source: Source, variant: Variant, inputs: Inputs) -> bool:
    """A source supports a variant when it lists the variant's goal (or "all"). Where it lists
    variants of that goal, the variant must be among them."""
    if variant.goal_id not in source.goals and "all" not in source.goals:
        return False
    own = {v.variant_id for v in inputs.variants_of(variant.goal_id)}
    listed = [v for v in source.variants if v in own]
    return not listed or variant.variant_id in listed


def supports_goal(source: Source, goal_id: str, inputs: Inputs) -> bool:
    """True when the source speaks for the whole goal, not just some of its variants."""
    if goal_id not in source.goals and "all" not in source.goals:
        return False
    own = {v.variant_id for v in inputs.variants_of(goal_id)}
    return not any(v in own for v in source.variants)


def problems(inputs: Inputs) -> list[str]:
    """What is wrong with the two files. A batch does not start while this list is not empty."""
    from .profiles import DIMENSIONS, named_sources  # here, because profiles describes what the files must match

    out: list[str] = []
    doc, profiles = inputs.goals_doc, inputs.profiles
    kinds = doc.get("enums", {}).get("kind", {})

    seen: set[str] = set()
    for v in inputs.variants:
        if v.variant_id in seen:
            out.append(f"goals.json: variant {v.variant_id} is listed twice")
        seen.add(v.variant_id)
        if kinds and v.kind not in kinds:
            out.append(f"goals.json: variant {v.variant_id} has an unknown kind {v.kind}")
        if v.kind not in profiles:
            out.append(f"goals.json: kind {v.kind} (used by {v.variant_id}) has no entry in kind_profiles")
        if v.depth not in DEPTHS:
            out.append(f"goals.json: variant {v.variant_id} has depth {v.depth}; it must be core or full")

    for kind, profile in profiles.items():
        method = profile.get("method")
        if method == "weighted":
            weights = profile.get("weights", {})
            if sum(weights.values()) != 100:
                out.append(f"goals.json: the weights of kind {kind} sum to {sum(weights.values())}, not 100")
            known = DIMENSIONS.get(kind, {})
            for name in weights:
                if name not in known:
                    out.append(f"goals.json: kind {kind} has a weight for {name}, which the engine does not know how to compute")
            for name in known:
                if name not in weights:
                    out.append(f"goals.json: kind {kind} has no weight for the dimension {name}")
            for setting in ("curves", "alone"):
                for name in profile.get(setting, {}):
                    if name not in weights:
                        out.append(f"goals.json: {setting} of kind {kind} names {name}, which is not one of its dimensions")
            for name, points in profile.get("curves", {}).items():
                if len(points) < 2 or any(a[0] >= b[0] or a[1] > b[1] for a, b in zip(points, points[1:])):
                    out.append(f"goals.json: the curve of {name} in kind {kind} must rise from left to right")
            if any(not 0 <= value <= 100 for value in profile.get("alone", {}).values()):
                out.append(f"goals.json: the alone values of kind {kind} must lie between 0 and 100")
            floor = profile.get("floor")
            if floor and floor.get("dimension") not in weights:
                out.append(f"goals.json: the floor of kind {kind} names {floor.get('dimension')}, which is not one of its dimensions")
        elif method == "marks":
            must, should = profile.get("must_marks"), profile.get("should_marks")
            if not isinstance(must, (int, float)) or not isinstance(should, (int, float)) or must <= 0 or must + should > 100:
                out.append(f"goals.json: kind {kind} needs must_marks and should_marks that add up to 100 or less")
        else:
            out.append(f"goals.json: kind {kind} has method {method}; it must be weighted or marks")

    cut = inputs.cutoffs
    if any(label not in cut for label in LABELS):
        out.append("goals.json: necessity_cutoffs needs MUST, SHOULD and COULD")
    elif not cut["MUST"] > cut["SHOULD"] > cut["COULD"] > 0:
        out.append("goals.json: necessity_cutoffs must fall from MUST to SHOULD to COULD")

    conf = inputs.confidence
    weights = conf.get("weights", {})
    if set(weights) != set(CONFIDENCE_PARTS):
        out.append(f"goals.json: confidence.weights needs exactly {', '.join(CONFIDENCE_PARTS)}")
    elif sum(weights.values()) != 100:
        out.append(f"goals.json: the confidence weights sum to {sum(weights.values())}, not 100")
    for cap in CONFIDENCE_CAPS:
        if cap not in conf.get("caps", {}):
            out.append(f"goals.json: confidence.caps has no {cap}")

    goal_ids, variant_ids = set(inputs.goal_ids), seen
    enums = inputs.registry_doc.get("enums", {})
    if len(inputs.sources) != len(inputs.registry_doc.get("sources", [])):
        out.append("source-registry.json: a source_id is used more than once")
    for s in inputs.sources.values():
        if enums.get("class") and s.cls not in enums["class"]:
            out.append(f"source-registry.json: {s.source_id} has an unknown class {s.cls}")
        if enums.get("access") and s.access not in enums["access"]:
            out.append(f"source-registry.json: {s.source_id} has an unknown access {s.access}")
        for g in s.goals:
            if g != "all" and g not in goal_ids:
                out.append(f"source-registry.json: {s.source_id} lists the goal {g}, which is not in goals.json")
        for v in s.variants:
            if v not in variant_ids:
                out.append(f"source-registry.json: {s.source_id} lists the variant {v}, which is not in goals.json")
        if s.tier is not None and s.tier not in TIERS:
            out.append(f"source-registry.json: {s.source_id} has tier {s.tier}; it must be core, specific or parked")

    for source_id in named_sources():
        if source_id not in inputs.sources:
            out.append(f"the engine's dimension rules name the source {source_id}, which is not in source-registry.json")
    return out
