"""Load the closed taxonomy (skills, topics, goals, licences) and normalise licence wording to ids."""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .models import Goal, Licence, Skill, Topic

# ordered: first match wins. Patterns are matched against lower-cased free text from a page or an API.
_LICENCE_PATTERNS: list[tuple[str, str]] = [
    (r"openstax", "openstax-cc-by-nc-sa"),
    (r"cc0|public domain|creativecommons\.org/publicdomain", "public-domain"),
    (r"by[- ]?nc[- ]?nd", "cc-by-nc-nd-4.0"),
    (r"(by[- ]?nc[- ]?sa|attribution[- ]non[- ]?commercial[- ]share[- ]?alike).{0,40}3\.0", "cc-by-nc-sa-3.0"),
    (r"by[- ]?nc[- ]?sa|attribution[- ]non[- ]?commercial[- ]share[- ]?alike", "cc-by-nc-sa-4.0"),
    (r"by[- ]?nc\b|attribution[- ]non[- ]?commercial", "cc-by-nc-4.0"),
    (r"by[- ]?sa|attribution[- ]share[- ]?alike", "cc-by-sa-4.0"),
    (r"(cc[- ]by|creative commons attribution).{0,30}3\.0", "cc-by-3.0"),
    (r"cc[- ]by\b|creative commons attribution|\bcc by\b", "cc-by-4.0"),
    (r"\bmit licen[cs]e\b|\bmit\b.{0,10}licen", "mit"),
    (r"bsd", "bsd-3-clause"),
    (r"apache", "apache-2.0"),
    (r"gpl|gnu general public", "gpl-3.0"),
    (r"free to read|freely available online|free online", "free-to-read"),
]

PROVIDER_LICENCE = {"nptel": "nptel-terms", "mit_ocw": "cc-by-nc-sa-4.0"}


def licence_id_for(text: str | None, licences: dict[str, Licence], default: str = "unknown") -> str:
    t = (text or "").strip().lower()
    if not t:
        return default
    if t in licences:
        return t
    for pat, lid in _LICENCE_PATTERNS:
        if re.search(pat, t) and lid in licences:
            return lid
    return default


@dataclass
class Taxonomy:
    skills: dict[str, Skill]
    topics: dict[str, Topic]
    goals: dict[str, Goal]
    licences: dict[str, Licence]
    path: Path
    topics_by_skill: dict[str, list[Topic]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for t in self.topics.values():
            self.topics_by_skill.setdefault(t.skill_id, []).append(t)
        for lst in self.topics_by_skill.values():
            lst.sort(key=lambda t: t.order)

    def skills_for(self, goal_id: str | None) -> list[Skill]:
        if not goal_id:
            return list(self.skills.values())
        g = self.goals[goal_id]
        return [self.skills[s.skill_id] for s in g.skills if s.skill_id in self.skills]

    def goal_skill(self, goal_id: str | None, skill_id: str):
        if not goal_id:
            return None
        return next((s for s in self.goals[goal_id].skills if s.skill_id == skill_id), None)

    def usage_mode(self, licence_id: str) -> str:
        return self.licences[licence_id].usage_mode if licence_id in self.licences else "link_only"


def load_taxonomy(path: Path) -> Taxonomy:
    def rows(name: str) -> list[dict[str, str]]:
        p = path / name
        if not p.exists():
            raise FileNotFoundError(f"taxonomy file missing: {p}")
        with p.open(newline="", encoding="utf-8") as f:
            out = []
            for i, r in enumerate(csv.DictReader(f), start=2):
                if None in r or any(v is None for v in r.values()):
                    raise ValueError(f"{p}:{i}: column count does not match the header (quote fields that contain commas)")
                out.append({k.strip(): (v or "").strip() for k, v in r.items()})
            return out

    skills = {r["skill_id"]: Skill(**r) for r in rows("skills.csv")}
    topics = {r["topic_id"]: Topic(topic_id=r["topic_id"], skill_id=r["skill_id"], name=r["name"], level=int(r["level"]), order=int(r["order"] or 0)) for r in rows("topics.csv")}
    bad = [t.topic_id for t in topics.values() if t.skill_id not in skills]
    if bad:
        raise ValueError(f"topics.csv references unknown skills: {bad[:5]}")
    licences = {r["licence_id"]: Licence(**r) for r in rows("licences.csv")}
    if "unknown" not in licences:
        raise ValueError("licences.csv must contain an 'unknown' row")
    goals: dict[str, Goal] = {}
    gp = path / "goals.json"
    if gp.exists():
        data = json.loads(gp.read_text("utf-8"))
        for g in data.get("goals", data if isinstance(data, list) else []):
            goal = Goal(**g)
            missing = [s.skill_id for s in goal.skills if s.skill_id not in skills]
            if missing:
                raise ValueError(f"goal {goal.goal_id} references unknown skills: {missing}")
            goals[goal.goal_id] = goal
    return Taxonomy(skills=skills, topics=topics, goals=goals, licences=licences, path=path)
