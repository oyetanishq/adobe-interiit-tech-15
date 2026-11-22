"""Row models for the seed files in report Appendix B (catalogue/ and provenance/) plus the taxonomy inputs."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

Level = Literal[1, 2, 3, 4]           # report §4.5: 1 aware, 2 apply, 3 analyse, 4 create
Kind = Literal["video_course", "book", "notes", "practice", "project"]
UsageMode = Literal["link_only", "describe", "adapt"]
Provider = Literal["nptel", "mit_ocw", "ossu", "web"]
HoursBasis = Literal["source_stated", "lesson_count_estimate", "weeks_x_hours_per_week", "llm_estimate"]
Priority = Literal["MUST", "SHOULD", "COULD"]


# ----------------------------------------------------------------------------- taxonomy (inputs)

class Skill(BaseModel):
    skill_id: str
    domain: str = ""
    name: str
    level_descriptors: str = ""
    crosswalk_ids: str = ""
    source_id: str = ""


class Topic(BaseModel):
    topic_id: str
    skill_id: str
    name: str
    level: Level = 2
    order: int = 0


class GoalSkill(BaseModel):
    skill_id: str
    target_level: Level
    priority: Priority = "SHOULD"
    weight: float = 1.0
    sources: list[str] = Field(default_factory=list)


class Goal(BaseModel):
    goal_id: str
    family: str
    variant: str = ""
    deadline_rule: str = ""
    gates: list[str] = Field(default_factory=list)
    skills: list[GoalSkill]


class Licence(BaseModel):
    licence_id: str
    name: str
    url: str = ""
    quoted_wording: str = ""
    checked_on: str = ""
    usage_mode: UsageMode = "link_only"


# ----------------------------------------------------------------------------- catalogue (outputs)

class Resource(BaseModel):
    """catalogue/resources.csv. Goal-independent: skills are reached only through module_topics."""
    resource_id: str
    title: str
    provider: Provider
    url: str
    kind: Kind
    language: str = "en"
    licence_id: str = "unknown"
    usage_mode: UsageMode = "link_only"
    credit_eligible: bool = False
    source_id: str
    # extra columns the report lists under "fields that matter" / provenance
    institution: str = ""
    instructors: str = ""          # "; " joined
    description: str = ""          # own words or source abstract, never content
    total_hours: float = 0.0
    hours_basis: HoursBasis = "llm_estimate"
    fetched_at: date
    needs_review: bool = True      # report §4.9 item 5: true until a named person signs off
    verified_by: str = ""
    verified_on: str = ""
    discovery: str = ""


class Module(BaseModel):
    """catalogue/modules.csv. The smallest scheduled unit, 1-3 hours (report §7.1)."""
    module_id: str
    resource_id: str
    position: int
    title: str
    hours: float
    hours_basis: HoursBasis
    level: Level
    objectives: list[str] = Field(default_factory=list)
    key_terms: list[str] = Field(default_factory=list)
    abstract: str = ""
    url: str = ""
    source_id: str = ""
    descriptor_status: Literal["draft", "verified"] = "draft"


class ModuleTopic(BaseModel):
    """catalogue/module_topics.csv. The only hand-tagged primitive; everything else derives from it."""
    module_id: str
    topic_id: str
    level_reached: Level
    quoted_span: str               # substring of the source outline that justifies the edge
    status: Literal["proposed", "verified", "rejected"] = "proposed"
    annotators: str = ""


class SourceRecord(BaseModel):
    """provenance/sources.csv (public tier)."""
    source_id: str
    document_type: str             # api_json | html | pdf | markdown
    version_date: str              # fetched date (sources rarely state a version)
    section: str                   # url or locator
    sha256: str
