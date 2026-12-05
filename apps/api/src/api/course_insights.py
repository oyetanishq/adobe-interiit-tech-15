"""What past students found in a course: Semester Planning's course details (the ranking pop-up's right side) and
the per-course summary its left side sorts by. Everything is worked out on each request from the records and the
reviews in the database (student_courses, course_reviews), never stored as a statistic, so a new review counts at
once. The seeded students (data/seed, api.seed) are records like any other.

A distribution is shown only from MIN_STUDENTS answers up, so no one student's grade or review can be singled out;
below that the section says how many there are. Comments are shown without names.

Grades: unlike the rest of the planner (api/fit.py), this view shows a course's grade distribution, at the product
owner's request (2026-12-04).

Pathways: the prerequisites are seed data (data/knowledge_base/course_links.json, assumed from the course names), checked
against the student's record; "unlocks" is the same list read the other way; "similar" is the courses on offer that
teach the most topics in common (course_topics.csv).
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from api.config import get_settings
from api.db import Db
from api.engine import kb

MIN_STUDENTS = 5
REASONS = {
    "interest": "Personal interest",
    "career": "Career relevance",
    "requirement": "Needed for my plan",
    "grading": "Good grades",
    "schedule": "Fit my timetable",
}
ATTENDANCE = {"none": "Not taken", "relaxed": "Taken, not enforced", "strict": "Minimum enforced"}
QUIZZES = {"none": "No quizzes", "announced": "Announced", "surprise": "Surprise quizzes"}
# independent study hours a week, as the review form asks for them
HOURS = [("Under 3 h", 0, 2), ("3–5 h", 3, 5), ("6–8 h", 6, 8), ("Over 8 h", 9, 99)]
COMMENTS = 30


@cache
def _links() -> dict[str, Any]:
    path = Path(get_settings().catalogue_dir) / "course_links.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    pre: dict[str, list[str]] = data.get("prerequisites", {})
    unlocks: dict[str, list[str]] = {}
    for course, needs in pre.items():
        for need in needs:
            unlocks.setdefault(need, []).append(course)
    return {"prerequisites": pre, "unlocks": unlocks, "status": data.get("status", "")}


def _name(course_id: str) -> str:
    c = kb().courses.get(course_id)
    return c.name if c else course_id


def _shares(counts: dict[str, int], labels: dict[str, str], n: int) -> list[dict[str, Any]]:
    return [{"key": k, "label": label, "count": counts.get(k, 0), "share": round(counts.get(k, 0) / n, 3) if n else 0} for k, label in labels.items()]


def summaries(db: Db, course_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Per course, what the left side sorts by: reviews and mean rating, median hours, the share who said attendance
    isn't taken, and the mean grade point. A value is None below MIN_STUDENTS."""
    if not course_ids:
        return {}
    reviews = {
        r["course_id"]: r
        for r in db.execute(
            """
            SELECT course_id, count(*) AS n, avg(rating)::float AS rating,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY hours)::float AS hours,
                   avg((attendance = 'none')::int)::float AS no_attendance
            FROM course_reviews WHERE course_id = ANY(%s) GROUP BY course_id
            """,
            (course_ids,),
        ).fetchall()
    }
    grades = {
        r["course_id"]: r
        for r in db.execute(
            """
            SELECT sc.course_id, count(*) AS n, avg(g.points)::float AS points
            FROM student_courses sc JOIN grade_scale g ON g.grade = sc.grade
            WHERE sc.course_id = ANY(%s) AND g.points IS NOT NULL GROUP BY sc.course_id
            """,
            (course_ids,),
        ).fetchall()
    }
    out = {}
    for cid in course_ids:
        r, g = reviews.get(cid), grades.get(cid)
        enough = bool(r) and r["n"] >= MIN_STUDENTS
        out[cid] = {
            "reviews": r["n"] if r else 0,
            "rating": round(r["rating"], 2) if enough else None,
            "hours": r["hours"] if enough else None,
            "no_attendance": round(r["no_attendance"], 3) if enough else None,
            "grade_points": round(g["points"], 2) if g and g["n"] >= MIN_STUDENTS else None,
            "graded": g["n"] if g else 0,
        }
    return out


def _record(db: Db, uid: int) -> dict[str, str]:
    """The student's standing in each course on record: passed, taking (no grade yet) or failed."""
    rows = db.execute(
        "SELECT sc.course_id, sc.grade, g.passes FROM student_courses sc LEFT JOIN grade_scale g ON g.grade = sc.grade WHERE sc.student_id = %s",
        (uid,),
    ).fetchall()
    out: dict[str, str] = {}
    for r in rows:
        state = "taking" if r["grade"] is None else "passed" if r["passes"] else "failed"
        if out.get(r["course_id"]) != "passed":
            out[r["course_id"]] = state
    return out


def _grades(db: Db, course_id: str) -> dict[str, Any]:
    scale = db.execute("SELECT grade, points FROM grade_scale WHERE points IS NOT NULL ORDER BY position").fetchall()
    counts = {
        r["grade"]: r["n"]
        for r in db.execute(
            "SELECT sc.grade, count(*) AS n FROM student_courses sc JOIN grade_scale g ON g.grade = sc.grade "
            "WHERE sc.course_id = %s AND g.points IS NOT NULL GROUP BY sc.grade",
            (course_id,),
        ).fetchall()
    }
    n = sum(counts.values())
    if n < MIN_STUDENTS:
        return {"n": n, "bins": [], "mean_points": None}
    points = sum(counts.get(s["grade"], 0) * s["points"] for s in scale) / n
    return {"n": n, "mean_points": round(points, 2), "bins": [{"grade": s["grade"], "count": counts.get(s["grade"], 0), "share": round(counts.get(s["grade"], 0) / n, 3)} for s in scale]}


def _reviews(db: Db, course_id: str) -> dict[str, Any]:
    rows = db.execute(
        "SELECT rating, hours, reasons, attendance, quizzes, comment, updated_at FROM course_reviews WHERE course_id = %s ORDER BY updated_at DESC, id DESC",
        (course_id,),
    ).fetchall()
    n = len(rows)
    comments = [{"text": r["comment"], "rating": r["rating"], "hours": r["hours"], "year": r["updated_at"].year} for r in rows if r["comment"].strip()]
    if n < MIN_STUDENTS:
        return {"n": n, "enough": False, "comments": comments[:COMMENTS]}

    def count(field: str) -> dict[str, int]:
        out: dict[str, int] = {}
        for r in rows:
            for v in r[field] if isinstance(r[field], list) else [r[field]]:
                out[v] = out.get(v, 0) + 1
        return out

    ratings = count("rating")
    hours = [{"label": label, "count": c, "share": round(c / n, 3)} for label, lo, hi in HOURS for c in [sum(lo <= r["hours"] <= hi for r in rows)]]
    ordered = sorted(r["hours"] for r in rows)
    return {
        "n": n,
        "enough": True,
        "rating": {
            "mean": round(sum(r["rating"] for r in rows) / n, 2),
            "bins": [{"stars": s, "count": ratings.get(s, 0), "share": round(ratings.get(s, 0) / n, 3)} for s in range(5, 0, -1)],
        },
        "hours": {"bins": hours, "most": max(hours, key=lambda b: b["count"])["label"], "median": ordered[n // 2]},
        "reasons": sorted(_shares(count("reasons"), REASONS, n), key=lambda x: -x["share"]),
        "attendance": _shares(count("attendance"), ATTENDANCE, n),
        "quizzes": _shares(count("quizzes"), QUIZZES, n),
        "comments": comments[:COMMENTS],
        "comments_total": len(comments),
    }


def _similar(course_id: str, among: list[str]) -> list[dict[str, Any]]:
    mine = set(kb().course_topics.get(course_id, {}))
    if not mine:
        return []
    scored = []
    for other in among:
        if other == course_id:
            continue
        shared = len(mine & set(kb().course_topics.get(other, {})))
        if shared:
            scored.append((-shared, other))
    return [{"course_id": c, "name": _name(c), "shared_topics": -s} for s, c in sorted(scored)[:3]]


def insights(db: Db, uid: int, course_id: str) -> dict[str, Any]:
    """Everything the course details panel shows for one course."""
    links = _links()
    record = _record(db, uid)
    options = [c.course_id for c in kb().courses.values() if c.kind == "option"]
    return {
        "course_id": course_id,
        "grades": _grades(db, course_id),
        "reviews": _reviews(db, course_id),
        "pathways": {
            "prerequisites": [{"course_id": p, "name": _name(p), "status": record.get(p, "missing")} for p in links["prerequisites"].get(course_id, [])],
            "unlocks": [{"course_id": u, "name": _name(u)} for u in links["unlocks"].get(course_id, [])],
            "similar": _similar(course_id, options),
            "source": links["status"],
        },
        "min_students": MIN_STUDENTS,
    }
