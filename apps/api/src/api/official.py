"""Where each official fact comes from, with its freshness, validity and whether it may be stated as fact
(strategy B16). Shared by the buddy's academic read tools (api/tools.py) and "What Kibo knows".

Each source is eligibility.provenance(...) of a seed file's status/source block and its optional valid_from /
valid_to / checked / version fields (api/freshness.py). The student's academic record is the institute's, read from
the database: verified, dated by its last update, and valid from then on.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from api import eligibility, freshness
from api.engine import Conn, kb

# What each rule is, in plain words, for "What Kibo knows"
RULES: dict[str, str] = {
    "calendar": "Academic calendar (terms, exams, holidays)",
    "credit_limit": "Credit limit a semester",
    "grades": "Grade scale (points for each grade)",
    "overload": "Overload rule (taking a backlog again)",
    "catalogue": "Course list (credits, semesters)",
    "open_electives": "Open electives on offer",
    "timetable": "Class timetable",
    "minors": "Minors and double majors",
}


def credit_row(programme_id: str | None, profile: dict[str, Any] | None) -> dict[str, Any]:
    """The credit-limit row the roadmap's credit check reads (roadmap/enrol.credit_checks)."""
    table = kb().rules.get("programmes", {}).get(programme_id or "", {}).get("credits_per_semester", [])
    prof = profile or {}
    return next((r for r in table if all(prof.get(k, False) == v for k, v in r.get("if", {}).items())), {})


def source(key: str, *, programme_id: str | None = None, profile: dict[str, Any] | None = None, target: date | None = None, today: date | None = None) -> dict[str, Any]:
    """The provenance of one official rule set (a key of RULES). `target` is the day the answer is about."""
    k = kb()
    if key == "calendar":
        return eligibility.provenance(k.sources.get("calendar"), meta=k.source_meta.get("calendar"), today=today, target=target)
    if key in ("open_electives", "timetable", "minors"):
        return eligibility.provenance(k.sources.get(key), meta=k.source_meta.get(key), today=today, target=target)
    if key == "grades":
        g = k.rules.get("grades") or {}
        return eligibility.provenance(g.get("status"), g.get("source"), meta=g, today=today, target=target)
    if key == "credit_limit":
        row = credit_row(programme_id, profile)
        return eligibility.provenance(row.get("source"), meta=row, today=today, target=target)
    if key == "overload":
        rule = k.rules.get("programmes", {}).get(programme_id or "", {}).get("overload")
        if not rule:
            return {**eligibility.provenance(today=today, target=target), "label": "missing", "note": "No overload rule on file.", "state": "UNKNOWN"}
        return eligibility.provenance(rule.get("status"), rule.get("source"), meta=rule, today=today, target=target)
    if key == "catalogue":
        # courses.csv carries no status line of its own
        return eligibility.provenance(today=today, target=target)
    raise KeyError(key)


def brief(p: dict[str, Any]) -> dict[str, Any]:
    """The few fields the chat model needs from a provenance: can it state this, and if not, why."""
    return {
        "official_status": p.get("official_status", "ASSUMED"),
        "can_assert": bool(p.get("can_assert")),
        "freshness": (p.get("freshness") or {}).get("band", "UNDATED"),
        "checked": (p.get("freshness") or {}).get("checked"),
        "validity": (p.get("validity") or {}).get("status", "UNKNOWN"),
        "source_note": p.get("note"),
        **({"validity_note": p["validity"]["note"]} if (p.get("validity") or {}).get("note") else {}),
    }


def record_source(db: Conn, uid: int, today: date | None = None) -> dict[str, Any]:
    """The academic record: the institute's (verified), dated by its last update and valid from then."""
    row = db.execute("SELECT max(updated_at) AS at, bool_or(source <> 'institute') AS edited FROM student_courses WHERE student_id = %s", (uid,)).fetchone()
    when = freshness.as_date(row["at"]) if row and row["at"] else None
    note = "Institute record" + (", corrected by an admin" if row and row["edited"] else "") + (f", last updated {when.isoformat()}." if when else ", no course lines yet.")
    # undated (no course lines yet): still the institute's, but with no date its validity is unknown
    return {"label": "verified", "note": note, **freshness.describe("verified", {"checked": when, "valid_from": when}, today=today)}


def tool_sources(sources: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Top-level official_status / can_assert for a tool result (as sure as its weakest source) and each source."""
    return {**freshness.weakest(list(sources.values())), "sources": {name: brief(p) for name, p in sources.items()}}
