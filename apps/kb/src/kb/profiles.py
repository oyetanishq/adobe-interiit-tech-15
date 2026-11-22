"""What each dimension of a kind is computed from (plan section 8).

The weights are not here: they are read from goals.json. This file only says which evidence
feeds a dimension and how its 0 to 100 score is measured, which is the definition of the
dimension. It names a few sources by id where a class is too broad; `kb check` fails if one
of those ids leaves the registry.

Measures:
    stance   the strongest stance in the evidence: requires 100, prefers 50, otherwise 0
    voices   share of voices in which the skill appears, where a voice is one document or one
             lineage; a "prefers" counts half
    counts   count / total, summed over the records
    low      the same, at the lower end of its 95% interval
    scaled   count / total, scaled so that the largest skill is 100
    entrance scaled where the records carry marks, voices otherwise
"""

from __future__ import annotations

from dataclasses import dataclass

STANCES = ("requires", "prefers", "mentions", "absent")
STANCE_ORDER = {"requires": 3, "prefers": 2, "mentions": 1, "absent": 0}
RANK_ORDER = {"defining": 3, "strong": 2, "supporting": 1}


@dataclass(frozen=True)
class Dimension:
    measure: str
    classes: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()  # only these sources, whatever their class
    not_sources: tuple[str, ...] = ()
    tagged: bool = False  # fed only by records that an adapter tagged with this dimension

    def takes(self, name: str, record, source) -> bool:
        if record.dimension is not None:
            return record.dimension == name
        if self.tagged or source.source_id in self.not_sources:
            return False
        if self.sources:
            return source.source_id in self.sources
        return source.cls in self.classes


EXPERT = ("expert_judgement",)

DIMENSIONS: dict[str, dict[str, Dimension]] = {
    "role": {
        "task_criticality": Dimension("counts", tagged=True),
        "explicit_requirement": Dimension("stance", classes=("occupational_framework", "curriculum_standard", "professional_standard")),
        "tested_in_selection": Dimension("voices", classes=("selection_standard", "assessment_evidence")),
        "market_prevalence": Dimension("low", classes=("job_postings",)),
        "expert_rating": Dimension("counts", classes=EXPERT),
    },
    "higher_studies": {
        "tested_at_entrance": Dimension("entrance", classes=("selection_standard", "assessment_evidence"), not_sources=("graduate_admissions",)),
        "stated_requirement": Dimension("stance", sources=("graduate_admissions",)),
        "expected_prior_coursework": Dimension("voices", classes=("curriculum_standard",)),
        "expert_rating": Dimension("counts", classes=EXPERT),
    },
    "research": {
        "core_in_graduate_syllabi": Dimension("voices", sources=("graduate_course_syllabi",)),
        "asked_for_in_research_calls": Dimension("voices", classes=("selection_standard",)),
        "faculty_rating": Dimension("counts", classes=EXPERT),
    },
    "academic_track": {
        "core_in_track_curriculum": Dimension("stance", classes=("curriculum_standard",), not_sources=("graduate_course_syllabi",)),
        "assumed_by_graduate_courses": Dimension("voices", sources=("graduate_course_syllabi",)),
        "faculty_rating": Dimension("counts", classes=EXPERT),
    },
    "competition": {
        "frequency_in_the_archive": Dimension("scaled", classes=("assessment_evidence",)),
        "in_the_official_syllabus": Dimension("stance", sources=("ioi_syllabus", "gsoc")),
        "expert_rating": Dimension("counts", classes=EXPERT),
    },
    "venture": {
        "selection_criteria": Dimension("voices", classes=("selection_standard",)),
        "competence_framework": Dimension("stance", classes=("professional_standard", "occupational_framework")),
        "panel_rating": Dimension("counts", classes=EXPERT),
    },
}


@dataclass(frozen=True)
class Authority:
    """How much a source counts for a kind: defining, strong, or (everything else) supporting."""

    defining_sources: tuple[str, ...] = ()
    strong_sources: tuple[str, ...] = ()
    strong_classes: tuple[str, ...] = ()


AUTHORITY: dict[str, Authority] = {
    "role": Authority(strong_classes=("occupational_framework", "job_postings", "selection_standard", "expert_judgement")),
    "exam": Authority(defining_sources=("gate_syllabus", "upsc_syllabus"), strong_classes=("assessment_evidence",)),
    "higher_studies": Authority(defining_sources=("graduate_admissions",), strong_classes=("selection_standard", "expert_judgement")),
    "research": Authority(strong_sources=("graduate_course_syllabi",), strong_classes=("selection_standard", "expert_judgement")),
    "academic_track": Authority(strong_classes=("curriculum_standard", "expert_judgement")),
    "competition": Authority(defining_sources=("ioi_syllabus", "gsoc"), strong_classes=("assessment_evidence",)),
    "venture": Authority(strong_classes=("expert_judgement", "selection_standard")),
}

# the source classes a kind's profile expects; coverage is counted against these
EXPECTED: dict[str, tuple[str, ...]] = {
    "role": ("occupational_framework", "job_postings", "selection_standard", "expert_judgement"),
    "exam": ("selection_standard", "assessment_evidence"),
    "higher_studies": ("selection_standard", "curriculum_standard", "expert_judgement"),
    "research": ("curriculum_standard", "selection_standard", "expert_judgement"),
    "academic_track": ("curriculum_standard", "expert_judgement"),
    "competition": ("selection_standard", "assessment_evidence", "expert_judgement"),
    "venture": ("professional_standard", "selection_standard", "expert_judgement"),
}

TOP_LEVEL_KINDS = ("research", "competition")  # level 5 means original work, so only these may reach it


def rank(kind: str, source) -> str:
    a = AUTHORITY[kind]
    if source.source_id in a.defining_sources:
        return "defining"
    if source.source_id in a.strong_sources or source.cls in a.strong_classes:
        return "strong"
    return "supporting"


def named_sources() -> list[str]:
    """Every source id this file names, so that `kb check` can confirm each is still in the registry."""
    ids: set[str] = set()
    for dims in DIMENSIONS.values():
        for d in dims.values():
            ids.update(d.sources)
            ids.update(d.not_sources)
    for a in AUTHORITY.values():
        ids.update(a.defining_sources)
        ids.update(a.strong_sources)
    return sorted(ids)
