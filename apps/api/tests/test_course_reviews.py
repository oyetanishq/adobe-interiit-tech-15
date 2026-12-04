"""Course reviews and course details (Semester Planning's ranking pop-up). Needs the throwaway database.

A student reviews only a course they passed, and the review counts at once in the course's details. The details are
worked out from the records and reviews in the database: the seeded students (data/seed, api.seed) give the electives
of the semesters they have finished some.
"""

from __future__ import annotations

from typing import Any

from api import course_insights
from tests.test_plan_consent import _db, student  # noqa: F401 - the fixture is used by name

REVIEW = {"rating": 4, "hours": 6, "reasons": ["interest", "career"], "attendance": "none", "quizzes": "surprise", "comment": "  Start the labs early.  "}


def _passed_and_not(uid: int) -> tuple[str, str | None]:
    with _db() as db:
        passed = db.execute(
            "SELECT sc.course_id FROM student_courses sc JOIN grade_scale g ON g.grade = sc.grade WHERE sc.student_id = %s AND g.passes LIMIT 1", (uid,)
        ).fetchone()["course_id"]
        other = db.execute(
            "SELECT id FROM courses WHERE id NOT IN (SELECT course_id FROM student_courses WHERE student_id = %s AND grade IS NOT NULL) AND kind = 'option' LIMIT 1", (uid,)
        ).fetchone()
    return passed, other and other["id"]


def test_a_passed_course_can_be_reviewed_once_and_counts_at_once(student: dict[str, Any]) -> None:
    c, uid = student["client"], student["id"]
    course, never = _passed_and_not(uid)
    c.delete(f"/api/me/reviews/{course}")
    before = c.get(f"/api/me/acads/courses/{course}/insights").json()["reviews"]["n"]

    listed = c.get("/api/me/reviews").json()
    row = next(x for x in listed["courses"] if x["course_id"] == course)
    assert row["review"] is None and row["grade"]
    assert set(listed["options"]["reasons"]) == set(course_insights.REASONS)

    saved = c.put(f"/api/me/reviews/{course}", json=REVIEW)
    assert saved.status_code == 200, saved.text
    assert saved.json()["review"]["comment"] == "Start the labs early."
    assert c.get(f"/api/me/acads/courses/{course}/insights").json()["reviews"]["n"] == before + 1

    # saving again replaces it: still one review
    assert c.put(f"/api/me/reviews/{course}", json={**REVIEW, "rating": 2}).status_code == 200
    assert c.get(f"/api/me/acads/courses/{course}/insights").json()["reviews"]["n"] == before + 1
    assert next(x for x in c.get("/api/me/reviews").json()["courses"] if x["course_id"] == course)["review"]["rating"] == 2

    assert c.delete(f"/api/me/reviews/{course}").status_code == 204
    assert c.get(f"/api/me/acads/courses/{course}/insights").json()["reviews"]["n"] == before

    if never:
        refused = c.put(f"/api/me/reviews/{never}", json=REVIEW)
        assert refused.status_code == 403 and "passed" in refused.json()["detail"]


def test_a_review_is_checked(student: dict[str, Any]) -> None:
    c = student["client"]
    course, _ = _passed_and_not(student["id"])
    for bad in ({"rating": 6}, {"hours": -1}, {"attendance": "sometimes"}, {"quizzes": "daily"}, {"reasons": ["boredom"]}, {"comment": "x" * 601}):
        assert c.put(f"/api/me/reviews/{course}", json={**REVIEW, **bad}).status_code == 422, bad


def test_course_details_come_from_the_records(student: dict[str, Any]) -> None:
    c = student["client"]
    with _db() as db:
        course = db.execute(
            "SELECT course_id FROM student_courses WHERE course_id LIKE 'OE-%%' GROUP BY 1 ORDER BY count(*) DESC LIMIT 1"
        ).fetchone()["course_id"]
        graded = db.execute(
            "SELECT count(*) AS n FROM student_courses sc JOIN grade_scale g ON g.grade = sc.grade WHERE course_id = %s AND g.points IS NOT NULL", (course,)
        ).fetchone()["n"]
        reviews = db.execute("SELECT count(*) AS n FROM course_reviews WHERE course_id = %s", (course,)).fetchone()["n"]
    d = c.get(f"/api/me/acads/courses/{course}/insights").json()
    assert d["grades"]["n"] == graded and abs(sum(b["share"] for b in d["grades"]["bins"]) - 1) < 0.02
    r = d["reviews"]
    assert r["n"] == reviews and r["enough"]
    assert sum(b["count"] for b in r["hours"]["bins"]) == reviews
    assert sum(b["count"] for b in r["rating"]["bins"]) == reviews
    assert sum(a["count"] for a in r["attendance"]) == reviews
    assert all(0 <= x["share"] <= 1 for x in r["reasons"])
    assert {"prerequisites", "unlocks", "similar"} <= set(d["pathways"])
    assert c.get("/api/me/acads/courses/NOPE-1/insights").status_code == 404


def test_too_few_answers_show_no_distribution() -> None:
    with _db() as db:
        course = db.execute("SELECT id FROM courses WHERE id NOT IN (SELECT course_id FROM student_courses) AND kind = 'option' LIMIT 1").fetchone()
        if course is None:
            return
        d = course_insights.insights(db, 0, course["id"])
    assert d["grades"]["bins"] == [] and d["grades"]["mean_points"] is None
    assert d["reviews"]["enough"] is False


def test_every_seeded_student_reviewed_courses_they_passed(student: dict[str, Any]) -> None:
    """The seeded students (data/seed/public) are students like any other: they log in with the seed password, each
    has reviewed some of the courses they took, and only courses they passed."""
    from fastapi.testclient import TestClient

    from api.config import get_settings
    from api.main import app

    with _db() as db:
        seeded = db.execute("SELECT count(*) AS n FROM students WHERE roll_no LIKE 'S1%%'").fetchone()["n"]
        assert seeded >= 150
        silent = db.execute(
            "SELECT count(*) AS n FROM students s WHERE s.roll_no LIKE 'S1%%' AND s.current_semester > 1 AND NOT EXISTS (SELECT 1 FROM course_reviews r WHERE r.user_id = s.user_id)"
        ).fetchone()["n"]
        assert silent == 0
        email = db.execute("SELECT email FROM users u JOIN students s ON s.user_id = u.id WHERE s.roll_no = 'S1050'").fetchone()["email"]
        unpassed = db.execute(
            "SELECT count(*) AS n FROM course_reviews r WHERE NOT EXISTS (SELECT 1 FROM student_courses sc JOIN grade_scale g ON g.grade = sc.grade "
            "WHERE sc.student_id = r.user_id AND sc.course_id = r.course_id AND g.passes)"
        ).fetchone()["n"]
    assert unpassed == 0
    r = TestClient(app).post("/api/auth/login", json={"email": email, "password": get_settings().seed_student_password})
    assert r.status_code == 200
