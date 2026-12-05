"""Read the knowledge base files that also fill database tables (api.seed): the course catalogue and the grade scale
are the roadmap engine's files in CATALOGUE_DIR (data/knowledge_base), so there is one copy of each. Every reader returns rows
shaped like the table they go into. Everything else in the database seed is one CSV per table in data/seed.
"""

import csv
import json
from pathlib import Path
from typing import Any

from api.config import get_settings


def read_csv(path: Path) -> list[dict[str, str]]:
    """Rows of a CSV as dicts. Cells are stripped, so a file padded into aligned columns reads the same."""
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f, skipinitialspace=True)
        header = [cell.strip() for cell in next(reader)]
        return [dict(zip(header, (cell.strip() for cell in row))) for row in reader if any(cell.strip() for cell in row)]


def _catalogue(name: str) -> Path:
    return Path(get_settings().catalogue_dir) / name


def _list(value: str) -> list[str]:
    return [item.strip() for item in value.split(";") if item.strip()]


def courses() -> list[dict[str, Any]]:
    return [
        {
            "id": r["course_id"],
            "programme_id": r["programme"],
            "semester": int(r["semester"]),
            "name": r["name"],
            "ltp": r.get("ltp", ""),
            "credits": int(r["credits"]),
            "kind": r.get("kind") or "core",
            "slots": _list(r.get("slots", "")),
            "streams": _list(r.get("streams", "")),
        }
        for r in read_csv(_catalogue("courses.csv"))
    ]


def grade_scale() -> list[dict[str, Any]]:
    """Letter grades with their points, then the pass/fail grades, which carry no points."""
    scale = json.loads(_catalogue("rules.json").read_text(encoding="utf-8"))["grades"]
    rows = [{"grade": grade, "points": points, "passes": points > 0} for grade, points in scale["points"].items()]
    rows += [{"grade": grade, "points": None, "passes": passes} for grade, passes in scale.get("pass_fail", {}).items()]
    return [{**row, "position": position} for position, row in enumerate(rows, start=1)]


def open_elective_courses() -> list[dict[str, Any]]:
    """The open electives (open_electives.json) as rows of the courses table: the roadmap engine counts each as an
    option of the programme of its first slot (roadmap/kb.py), offered from the earliest of its slots' semesters."""
    oe = json.loads(_catalogue("open_electives.json").read_text(encoding="utf-8"))
    slots = {c["id"]: c for c in courses() if c["kind"] == "slot"}
    out = []
    for c in oe.get("courses", []):
        known = [slots[s] for s in c.get("slots", []) if s in slots]
        if not known:
            continue
        out.append({
            "id": c["course_id"], "programme_id": known[0]["programme_id"], "semester": min(s["semester"] for s in known),
            "name": c["name"], "ltp": c.get("ltp", ""), "credits": int(c["credits"]), "kind": "option", "slots": [s["id"] for s in known], "streams": [],
        })
    return out
