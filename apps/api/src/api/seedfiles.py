"""Read the seed files that the seed migrations load into Postgres.

Accounts and student records are in SEED_DIR (apps/api/seed). The course catalogue and the grade scale are
the roadmap engine's seed files in CATALOGUE_DIR, so there is one copy of each.
Every reader returns rows shaped like the table they go into.
"""

import csv
import json
from pathlib import Path
from typing import Any

from pydantic.networks import validate_email

from api.config import get_settings


def read_csv(path: Path) -> list[dict[str, str]]:
    """Rows of a CSV as dicts. Cells are stripped, so a file padded into aligned columns reads the same."""
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f, skipinitialspace=True)
        header = [cell.strip() for cell in next(reader)]
        return [dict(zip(header, (cell.strip() for cell in row))) for row in reader if any(cell.strip() for cell in row)]


def _seed(name: str) -> Path:
    return Path(get_settings().seed_dir) / name


def _catalogue(name: str) -> Path:
    return Path(get_settings().catalogue_dir) / name


def _list(value: str) -> list[str]:
    return [item.strip() for item in value.split(";") if item.strip()]


def departments() -> list[dict[str, Any]]:
    return [{"id": r["department_id"], "name": r["name"]} for r in read_csv(_seed("departments.csv"))]


def programmes() -> list[dict[str, Any]]:
    return [
        {"id": r["programme_id"], "name": r["name"], "degree": r["degree"], "department_id": r["department_id"], "semesters": int(r["semesters"])}
        for r in read_csv(_seed("programmes.csv"))
    ]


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


def student_profiles() -> list[dict[str, Any]]:
    """The academic profile of each seeded student; rows of students.csv without a roll number have none."""
    return [
        {
            # the same normalisation as the API and migration 0002, so the row finds its account
            "email": validate_email(r["email"])[1].lower(),
            "roll_no": r["roll_no"].upper(),
            "programme_id": r["programme"],
            "admission_year": int(r["admission_year"]),
            "current_semester": int(r["semester"]),
            "honours": r.get("honours", "").lower() == "true",
        }
        for r in read_csv(_seed("students.csv"))
        if r.get("roll_no")
    ]


def student_courses() -> list[dict[str, Any]]:
    """One row per attempt at a course. An empty grade means the course is still in progress."""
    return [
        {
            "roll_no": r["roll_no"].upper(),
            "course_id": r["course_id"],
            "semester": int(r["semester"]),
            "attempt": int(r.get("attempt") or 1),
            "slot_id": r.get("slot") or None,
            "grade": r.get("grade") or None,
        }
        for r in read_csv(_seed("student_courses.csv"))
    ]
