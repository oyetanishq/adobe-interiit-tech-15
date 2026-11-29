"""Project Studio (docs/fork-redesign, Phase 6): projects professors offer, funded institutional projects, the
professors themselves, and internship and research openings elsewhere.

Everything comes from `data/seed/studio.json` (placeholder data for now: made-up people with example.edu
addresses). Applying is an email the student sends themselves, so nothing is stored: this route only lists the
catalogue, each item with the student's goal skills it uses and whether its prerequisite courses are passed, and
the details the page puts into the email draft.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter

from api import engine
from api.config import get_settings
from api.db import Db
from api.engine import kb
from api.profiles import load_profile
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/studio", tags=["studio"])


@cache
def _catalogue() -> dict[str, Any]:
    """The seed file, read once per process (restart the API after changing it)."""
    path = Path(get_settings().seed_dir) / "studio.json"
    if not path.exists():
        return {"status": "", "professors": [], "projects": [], "openings": []}
    return json.loads(path.read_text())


def _skills(ids: list[str], goal: set[str]) -> list[dict[str, Any]]:
    """Each skill an item uses, the student's goal skills first."""
    rows = [{"skill_id": s, "name": kb().skills.get(s, s), "in_goal": s in goal} for s in ids]
    return sorted(rows, key=lambda r: not r["in_goal"])


def _prerequisites(ids: list[str], passed: set[str]) -> list[dict[str, Any]]:
    return [{"course_id": c, "name": kb().courses[c].name if c in kb().courses else c, "passed": c in passed} for c in ids]


def _by_goal(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Most goal skills first; the catalogue's order otherwise (the sort is stable)."""
    return sorted(items, key=lambda x: -x["goal_skills"])


@router.get("")
def studio(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    data = _catalogue()
    student = load_profile(db, uid) or {}
    profile, record = student.get("profile"), student.get("record")
    s = engine.settings_row(db, uid)
    variant = kb().variants.get(s["goal_variant_id"]) if s["goal_variant_id"] else None
    goal = set(variant.skills) if variant else set()
    passed = {line["course_id"] for sem in (record or {}).get("semesters", []) for line in sem["courses"] if line["status"] == "passed"}

    people = {p["id"]: p for p in data["professors"]}

    def person(pid: str) -> dict[str, Any] | None:
        p = people.get(pid)
        return {"id": p["id"], "name": p["name"], "role": p["role"], "department": p["department"], "email": p["email"]} if p else None

    def item(x: dict[str, Any]) -> dict[str, Any]:
        skills = _skills(x.get("skills", []), goal)
        return {**x, "skills": skills, "goal_skills": sum(r["in_goal"] for r in skills), "prerequisites": _prerequisites(x.get("prerequisites", []), passed)}

    projects = [{**item(p), "professors": [q for q in map(person, p.get("professors", [])) if q]} for p in data["projects"]]
    professors = [{**item(p), "projects": [x["id"] for x in data["projects"] if p["id"] in x.get("professors", [])]} for p in data["professors"]]
    openings = [item(o) for o in data["openings"]]

    return {
        "student": {
            "name": user["name"],
            "email": user["email"],
            "programme": profile["programme"]["name"] if profile else None,
            "semester": profile["current_semester"] if profile else None,
            "roll_no": profile["roll_no"] if profile else None,
        },
        "goal": variant.name if variant else None,
        "projects": _by_goal(projects),
        "professors": _by_goal(professors),
        "openings": _by_goal(openings),
        "placeholder": bool(data.get("status")),
    }
