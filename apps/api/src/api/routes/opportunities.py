"""Opportunities catalogue (docs/fork-redesign): programmes, competitions, projects and virtual labs a student
can do beyond their courses.

The list comes from `data/knowledge_base/opportunities.json`. The only thing stored per student is which items they saved:
bookmarks live in saved_opportunities (migration 0025). Each item gets its domain's display name and its saved flag.

For the Window timeline the response also carries the student's goal domain (matched from their roadmap goal, e.g.
sde_backend is "sde") and the exam periods from the academic calendar (knowledge_base/calendar.json).

Each item also carries `match`: how well it fits this student (api/opportunity_fit.py), or null when the student has
no goal or academic record yet. The seed's `required`, `exercises` and `effort` feed it.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, status

from api import opportunity_fit
from api.config import get_settings
from api.db import Db
from api.engine import kb
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/opportunities", tags=["opportunities"])


@cache
def _catalogue() -> dict[str, Any]:
    """The seed file, read once per process (restart the API after changing it)."""
    path = Path(get_settings().kb_dir) / "opportunities.json"
    if not path.exists():
        return {"domains": {}, "opportunities": []}
    return json.loads(path.read_text())


def _seed_items() -> list[dict[str, Any]]:
    return _catalogue().get("opportunities", [])


def _goal_domain(db: Db, user_id: int, domains: dict[str, str]) -> str | None:
    """The catalogue domain the student's goal belongs to: the goal id starts with it (sde_backend and
    sde:foundations+backend are sde)."""
    row = db.execute("SELECT goal_variant_id FROM learner_settings WHERE user_id = %s", (user_id,)).fetchone()
    goal = (row or {}).get("goal_variant_id") or ""
    return next((key for key in domains if goal == key or goal.startswith((f"{key}_", f"{key}:"))), None)


def _exams() -> list[dict[str, str]]:
    """Each term's mid- and end-semester exams from the academic calendar, oldest first."""
    out = []
    for term in kb().terms:
        for name, (start, end) in (("Mid-semester exams", term.midsem), ("End-semester exams", term.endsem)):
            out.append({"name": name, "start": start.isoformat(), "end": end.isoformat()})
    return sorted(out, key=lambda exam: exam["start"])


@router.get("")
def catalogue(user: CurrentStudent, db: Db) -> dict[str, Any]:
    data = _catalogue()
    saved = {
        row["opportunity_id"]
        for row in db.execute("SELECT opportunity_id FROM saved_opportunities WHERE user_id = %s", (user["id"],))
    }
    domains: dict[str, str] = data.get("domains", {})
    goal_domain = _goal_domain(db, user["id"], domains)
    exams = _exams()
    student = opportunity_fit.student(db, user["id"], goal_domain, exams)
    items = [
        {
            **item,
            "domain_label": domains.get(item.get("domain", ""), item.get("domain", "")),
            "saved": item["id"] in saved,
            "match": opportunity_fit.score(item, student) if student else None,
        }
        for item in data.get("opportunities", [])
    ]
    return {"domains": domains, "items": items, "goal_domain": goal_domain, "exams": exams}


def _known(opportunity_id: str) -> None:
    if not any(item["id"] == opportunity_id for item in _seed_items()):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="That opportunity isn't in the catalogue.")


@router.post("/{opportunity_id}/saved", status_code=status.HTTP_204_NO_CONTENT)
def save(opportunity_id: str, user: CurrentStudent, db: Db) -> None:
    """Bookmark an item. Saving twice is the same as saving once."""
    _known(opportunity_id)
    db.execute(
        """
        INSERT INTO saved_opportunities (user_id, opportunity_id)
        VALUES (%s, %s)
        ON CONFLICT (user_id, opportunity_id) DO NOTHING
        """,
        (user["id"], opportunity_id),
    )


@router.delete("/{opportunity_id}/saved", status_code=status.HTTP_204_NO_CONTENT)
def unsave(opportunity_id: str, user: CurrentStudent, db: Db) -> None:
    """Remove a bookmark. Removing one that isn't there is not an error."""
    db.execute(
        "DELETE FROM saved_opportunities WHERE user_id = %s AND opportunity_id = %s",
        (user["id"], opportunity_id),
    )
