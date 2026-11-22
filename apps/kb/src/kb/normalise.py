"""Step 3: map a phrase to a canonical skill (plan section 6).

Order: the skill's own name or id, then the alias table. The model shortlist of the plan is
not built, so a phrase that matches neither waits in the candidate queue.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

IGNORE = "ignore"  # an alias to this means the phrase is not a skill ("development", "team player")


def clean(phrase: str) -> str:
    return re.sub(r"\s+", " ", phrase.strip().lower())


def load_skills(path: Path) -> dict[str, str]:
    """skill_id -> name"""
    with path.open(newline="") as f:
        return {row["skill_id"].strip(): row["name"].strip() for row in csv.DictReader(f)}


def load_aliases(path: Path) -> dict[tuple[str, str], tuple[str, ...]]:
    """(goal_id, phrase) -> skill ids. goal_id "*" holds for every goal. A phrase may stand for
    more than one skill ("full stack"), written with a semicolon between them."""
    out: dict[tuple[str, str], tuple[str, ...]] = {}
    if not path.exists():
        return out
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            out[(row["goal_id"].strip(), clean(row["phrase"]))] = tuple(s.strip() for s in row["skill_id"].split(";") if s.strip())
    return out


class Matcher:
    def __init__(self, skills: dict[str, str], aliases: dict[tuple[str, str], tuple[str, ...]]):
        self.aliases = aliases
        self.by_name: dict[str, str] = {}
        for skill_id, name in skills.items():
            self.by_name[clean(name)] = skill_id
            self.by_name[clean(skill_id.replace("_", " "))] = skill_id

    def match(self, goal_id: str, phrase: str) -> tuple[str, ...] | None:
        """The skills a phrase stands for; () when it is marked as not a skill; None when unknown."""
        phrase = clean(phrase)
        for key in ((goal_id, phrase), ("*", phrase)):
            if key in self.aliases:
                found = self.aliases[key]
                return () if found == (IGNORE,) else found
        if phrase in self.by_name:
            return (self.by_name[phrase],)
        return None


def alias_problems(skills: dict[str, str], aliases: dict[tuple[str, str], tuple[str, ...]], goal_ids: list[str]) -> list[str]:
    out = []
    for (goal_id, phrase), found in aliases.items():
        if goal_id != "*" and goal_id not in goal_ids:
            out.append(f"aliases.csv: {phrase} is listed for the goal {goal_id}, which is not in goals.json")
        for skill_id in found:
            if skill_id != IGNORE and skill_id not in skills:
                out.append(f"aliases.csv: {phrase} points to the skill {skill_id}, which is not in the skill list")
    return out
