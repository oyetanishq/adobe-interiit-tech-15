"""Shared test data: the seed files themselves, read the way the seed migrations read them. No database needed."""

import os
from pathlib import Path
from typing import Any

import pytest

API = Path(__file__).resolve().parents[1]

# Absolute paths, so the tests pass from any working directory (set before api.config is first read)
os.environ.setdefault("SEED_DIR", str(API.parents[1] / "data" / "seed"))
os.environ.setdefault("CATALOGUE_DIR", str(API.parents[1] / "data" / "seed" / "roadmap"))

from api import seedfiles  # noqa: E402


@pytest.fixture(scope="session")
def catalogue() -> list[dict[str, Any]]:
    return seedfiles.courses()


@pytest.fixture(scope="session")
def scale() -> dict[str, dict[str, Any]]:
    return {row["grade"]: row for row in seedfiles.grade_scale()}


@pytest.fixture(scope="session")
def seeded(catalogue: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each seeded student by roll number: {"student": ..., "rows": ...}, shaped as build_record takes them."""
    courses = {c["id"]: c for c in catalogue}
    semesters = {p["id"]: p["semesters"] for p in seedfiles.programmes()}
    out = {p["roll_no"]: {"student": {**p, "semesters": semesters[p["programme_id"]]}, "rows": []} for p in seedfiles.student_profiles()}
    for row_id, row in enumerate(seedfiles.student_courses(), start=1):
        course = courses[row["course_id"]]
        out[row["roll_no"]]["rows"].append({**row, "id": row_id, "source": "institute", "name": course["name"], "credits": course["credits"], "kind": course["kind"]})
    return out
