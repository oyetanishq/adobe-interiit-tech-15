"""A small hand-made world: two goals, a few variants of different kinds, a dozen sources.
Every test builds on it, changing only what it needs."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from kb.evidence import Evidence
from kb.files import load_inputs

PROFILES = {
    "role": {
        "method": "weighted",
        "weights": {"task_criticality": 30, "explicit_requirement": 25, "tested_in_selection": 20, "market_prevalence": 15, "expert_rating": 10},
        "floor": {"dimension": "tested_in_selection", "at_least": 50, "necessity": 75},
    },
    "exam": {"method": "marks", "must_marks": 70, "should_marks": 20},
    "higher_studies": {
        "method": "weighted",
        "weights": {"tested_at_entrance": 35, "stated_requirement": 30, "expected_prior_coursework": 25, "expert_rating": 10},
        "floor": {"dimension": "tested_at_entrance", "at_least": 50, "necessity": 75},
    },
    "research": {"method": "weighted", "weights": {"core_in_graduate_syllabi": 40, "asked_for_in_research_calls": 35, "faculty_rating": 25}},
    "academic_track": {"method": "weighted", "weights": {"core_in_track_curriculum": 45, "assumed_by_graduate_courses": 35, "faculty_rating": 20}},
    "competition": {"method": "weighted", "weights": {"frequency_in_the_archive": 50, "in_the_official_syllabus": 35, "expert_rating": 15}},
    "venture": {"method": "weighted", "weights": {"selection_criteria": 40, "competence_framework": 30, "panel_rating": 30}},
}

GOALS = {
    "version": "t",
    "enums": {"kind": {k: "" for k in PROFILES}},
    "kind_profiles": PROFILES,
    "necessity_cutoffs": {"MUST": 75, "SHOULD": 50, "COULD": 30},
    "confidence": {
        "weights": {"stability": 40, "coverage": 20, "agreement": 20, "directness": 20},
        "caps": {"single_class": 49, "not_checked_by_a_person": 69, "estimated_level": 29},
        "bands": {"strong": 85, "good": 70, "moderate": 50, "weak": 30},
    },
    "goals": [
        {
            "goal_id": "dev",
            "variants": [
                {"variant_id": "dev_entry", "name": "Entry developer", "kind": "role"},
                {"variant_id": "dev_backend", "name": "Backend developer", "kind": "role", "depth": "full"},
                {"variant_id": "dev_exam", "name": "Entrance exam", "kind": "exam"},
                {"variant_id": "dev_research", "name": "Research", "kind": "research"},
                {"variant_id": "dev_contest", "name": "Contests", "kind": "competition"},
            ],
        },
        {"goal_id": "civil", "variants": [{"variant_id": "civil_exam", "name": "Civil service exam", "kind": "exam"}]},
    ],
}


def source(source_id: str, cls: str, **more) -> dict:
    return {"source_id": source_id, "name": more.pop("name", source_id.replace("_", " ").title()), "class": cls,
            "region": "IN", "url": f"https://example.org/{source_id}", "access": "open", "goals": ["dev"], "tier": "core", **more}


REGISTRY = {
    "version": "t",
    "enums": {
        "class": {c: "" for c in ("occupational_framework", "curriculum_standard", "professional_standard", "selection_standard",
                                  "job_postings", "labour_market_report", "expert_judgement", "assessment_evidence")},
        "access": {"open": "", "internal": "", "primary": ""},
    },
    "sources": [
        source("onet", "occupational_framework", region="US"),
        source("curric", "curriculum_standard", region="global"),
        source("guides", "selection_standard", url=None),
        source("postings", "job_postings"),
        source("report", "labour_market_report", region="global"),
        source("cert", "professional_standard", region="global", variants=["dev_backend"], tier="specific"),
        source("panel", "expert_judgement", region="institute", access="primary", url=None, goals=["all"], tier="parked"),
        source("gate_syllabus", "selection_standard", variants=["dev_exam"]),
        source("gate_past_papers", "assessment_evidence", variants=["dev_exam"]),
        source("upsc_syllabus", "selection_standard", goals=["civil"]),
        source("graduate_course_syllabi", "curriculum_standard", region="global", url=None, variants=["dev_research"]),
        source("graduate_admissions", "selection_standard", region="global", url=None, variants=["dev_research"]),
        source("ioi_syllabus", "selection_standard", region="global", variants=["dev_contest"]),
        source("gsoc", "selection_standard", region="global", variants=["dev_contest"]),
        source("archive", "assessment_evidence", region="global", variants=["dev_contest"]),
    ],
}

SCALES = {"kb": {"identity": True}, "bloom": {"map": {"apply": 2, "analyse": 3, "create": 4}}, "seven": {"bands": [[0, 2, 1], [2, 4, 2], [4, 5, 3], [5, 6, 4], [6, 7, 5]]}}


def write_taxonomy(folder: Path, goals: dict | None = None, registry: dict | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "goals.json").write_text(json.dumps(goals or GOALS))
    (folder / "source-registry.json").write_text(json.dumps(registry or REGISTRY))
    return folder


@pytest.fixture
def goals():
    return copy.deepcopy(GOALS)


@pytest.fixture
def registry():
    return copy.deepcopy(REGISTRY)


@pytest.fixture
def inputs(tmp_path):
    return load_inputs(write_taxonomy(tmp_path / "taxonomy"))


def ev(evidence_id: str, source_id: str, skill: str | None, stance: str = "requires", **more) -> Evidence:
    """A verified record about the goal "dev" unless told otherwise."""
    more.setdefault("verified", True)
    more["variants"] = tuple(more.get("variants", ()))
    return Evidence(evidence_id=evidence_id, source_id=source_id, goal_id=more.pop("goal_id", "dev"), skill_id=skill, stance=stance, **more)


def variant(doc: dict, variant_id: str) -> dict:
    return next(v for g in doc["goals"] for v in g["variants"] if v["variant_id"] == variant_id)


def skill(doc: dict, variant_id: str, skill_id: str) -> dict:
    return next(s for s in variant(doc, variant_id)["skills"] if s["skill_id"] == skill_id)
