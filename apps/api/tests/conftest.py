"""Shared test data: the knowledge base's catalogue, and the hand-written student records in fixtures/students
(tests/seeded.py). No database needed.

Tests that need Postgres and Redis use the `api_client` fixture, and are skipped unless TEST_DATABASE_URL and
TEST_REDIS_URL point at throwaway servers (never the dev database: the migrations run and accounts are made):

    docker run -d --rm --name kibo-test-pg -p 55432:5432 -e POSTGRES_PASSWORD=x postgres:18-alpine
    docker run -d --rm --name kibo-test-redis -p 56379:6379 redis:8-alpine
    TEST_DATABASE_URL=postgresql://postgres:x@127.0.0.1:55432/postgres TEST_REDIS_URL=redis://127.0.0.1:56379/0 uv run pytest -q
"""

import os
from pathlib import Path
from typing import Any

import pytest

API = Path(__file__).resolve().parents[1]

# Absolute paths, so the tests pass from any working directory (set before api.config is first read)
os.environ.setdefault("SEED_DIR", str(API.parents[1] / "data" / "seed"))
# The engine tests run on the old goal catalogue plus the four domains (tests/fixtures/old-catalogue/README.md)
FIXTURE_CATALOGUE = API / "tests" / "fixtures" / "old-catalogue"
os.environ.setdefault("CATALOGUE_DIR", str(FIXTURE_CATALOGUE))
os.environ.setdefault("ENGINE_SEED_DIR", str(FIXTURE_CATALOGUE))
# ... and on questions for those old topics: a trimmed copy of the old bank as question seed JSON
# (tests/fixtures/old-questions/README.md), which the app syncs into its table like the real seed
# The app runs on the real date; the tests pin one inside the test calendar (fixtures/old-catalogue/calendar.json)
os.environ.setdefault("APP_TODAY", "2025-08-04")
os.environ.setdefault("QUESTIONS_DIR", str(API / "tests" / "fixtures" / "old-questions"))
# Interview Studio's seed is the real one (data/knowledge_base/questions/interview): it has no older copy to pin
os.environ.setdefault("INTERVIEW_DIR", str(API.parents[1] / "data" / "knowledge_base" / "questions" / "interview"))
TEST_DB = os.environ.get("TEST_DATABASE_URL")
if not TEST_DB:  # no database: the bank reads the seed files directly
    os.environ.setdefault("QUESTIONS_SOURCE", "seed")
if TEST_DB:  # before api.config is first read: point the app at the throwaway servers only
    os.environ["DATABASE_URL"] = TEST_DB
    os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:56379/0")
    os.environ["BUDDY_LOOP"] = "false"
    os.environ["DATA_CHANGES_LOOP"] = "false"  # the tests run api.reprocess.drain() themselves
    os.environ["LLM_MODEL"] = ""

from api import seedfiles  # noqa: E402


@pytest.fixture(scope="session")
def catalogue() -> list[dict[str, Any]]:
    return seedfiles.courses()


@pytest.fixture(scope="session")
def scale() -> dict[str, dict[str, Any]]:
    return {row["grade"]: row for row in seedfiles.grade_scale()}


@pytest.fixture(scope="session")
def seeded(catalogue: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each hand-written test record (tests/seeded.py) by roll number: {"student": ..., "rows": ...}, shaped as
    build_record takes them."""
    from tests.seeded import programmes, record_courses, record_students

    courses = {c["id"]: c for c in catalogue}
    semesters = programmes()
    out = {p["roll_no"]: {"student": {**p, "semesters": semesters[p["programme_id"]]}, "rows": []} for p in record_students()}
    for row_id, row in enumerate(record_courses(), start=1):
        course = courses[row["course_id"]]
        out[row["roll_no"]]["rows"].append({**row, "id": row_id, "source": "institute", "name": course["name"], "credits": course["credits"], "kind": course["kind"]})
    return out


@pytest.fixture(scope="session")
def api_client() -> Any:
    """The whole app against the throwaway database (migrated, and the seed in data/seed loaded, on start). Skipped
    without one."""
    if not TEST_DB:
        pytest.skip("set TEST_DATABASE_URL and TEST_REDIS_URL to run the database tests")
    from fastapi.testclient import TestClient

    from api.main import app

    with TestClient(app) as client:
        yield client
