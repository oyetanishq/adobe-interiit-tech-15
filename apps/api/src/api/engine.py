"""The bridge to the roadmap engine (api.roadmap).

The engine is pure: profile + events + today -> roadmap. This module builds those three inputs from
Postgres, and stores the roadmap versions the student accepts. Nothing the engine can work out is stored.
"""

from __future__ import annotations

import json
import logging
import threading
from collections import Counter
from datetime import date, datetime
from functools import lru_cache
from typing import Any

import psycopg
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from api import clock
from api.config import get_settings
from api.roadmap.build import TESTOUT_MIN_MCQ, build_plan
from api.roadmap.daycap import PAUSE_DEFAULT
from api.roadmap.kb import KB, KBError, load_kb
from api.roadmap.replan import fit_options, replan
from api.roadmap.state import build_state
from api.roadmap.verify import verify

Conn = psycopg.Connection[DictRow]
log = logging.getLogger(__name__)


# The knowledge base this process serves. Its course catalogue comes from Postgres (courses, course_topics,
# course_links), which an admin can edit (docs/data-control/README.md); everything else from the seed folder. Each
# catalogue change moves catalogue_meta.generation, and api.reprocess tells every process (want_generation): the next
# kb() call loads it again. With no generation set (offline tools, the tests without a database) the seed files alone
# are read, as before.
_kb_lock = threading.Lock()
_kb: dict[str, Any] = {"want": None, "kb": None, "failed": None}


def want_generation(generation: int | None) -> None:
    """Serve this catalogue generation from the next kb() call on (None: the seed files only)."""
    _kb["want"] = generation


def kb() -> KB:
    k, want = _kb["kb"], _kb["want"]
    if k is not None and (k.generation == want or _kb["failed"] == want):
        return k
    with _kb_lock:
        k, want = _kb["kb"], _kb["want"]
        if k is not None and (k.generation == want or _kb["failed"] == want):
            return k
        try:
            fresh = _load_kb(want)
        except KBError:
            if want is None:
                raise
            # an edit made outside the admin routes (Adminer) broke the catalogue: keep serving the last good one, or
            # the seed's at startup. The change is marked failed on /admin/changes (api/reprocess.py).
            log.exception("the catalogue of generation %s does not load; keeping the last good one", want)
            _kb["failed"] = want
            if k is None:
                k = _kb["kb"] = _load_kb(None)
            return k
        _kb["kb"] = fresh
        return fresh


def _load_kb(generation: int | None) -> KB:
    catalogue = None
    if generation is not None:
        from api.db import connect

        with connect() as db:
            catalogue = catalogue_rows(db)
    return _with_bank(load_kb(get_settings().engine_seed_dir, catalogue))


def catalogue_rows(db: Conn) -> dict[str, Any]:
    """The course catalogue as the database holds it now (inside a transaction: as it would be after it commits)."""
    return {
        "generation": db.execute("SELECT generation FROM catalogue_meta WHERE id = 1").fetchone()["generation"],
        "courses": db.execute("SELECT * FROM courses ORDER BY id").fetchall(),
        "course_topics": db.execute("SELECT course_id, topic_id, level FROM course_topics ORDER BY course_id, topic_id").fetchall(),
        "course_links": db.execute("SELECT course_id, needs_course_id FROM course_links ORDER BY course_id, needs_course_id").fetchall(),
    }


def candidate_kb(db: Conn) -> KB:
    """The knowledge base the catalogue in this transaction would give. Raises KBError when it would not load, so an
    admin's edit can be refused before it commits."""
    return load_kb(get_settings().engine_seed_dir, catalogue_rows(db))


@lru_cache
def _bank_topics() -> dict[str, frozenset[str]]:
    # the roadmap seed does not know the question bank: tell the engine which topics have a hands-on task. Read
    # from the question seed itself (the questions table mirrors it), so the engine stays free of the database.
    from api import questions

    records = questions.records()
    mcq = Counter(r["topic_id"] for r in records if r["kind"] == "mcq")
    produce = frozenset(r["topic_id"] for r in records if r["kind"] in ("practical", "written"))
    return {
        "hands_on": frozenset(r["topic_id"] for r in records if r["kind"] == "practical"),
        "produce": produce,
        "mcq_only": frozenset(r["topic_id"] for r in records) - produce,
        "checkable": frozenset(t for t, n in mcq.items() if n >= TESTOUT_MIN_MCQ),  # a test-out check needs a few questions
    }


def _with_bank(k: KB) -> KB:
    for name, topics in _bank_topics().items():
        setattr(k, name, topics)
    return k


# ---------------------------------------------------------------- clock


def base_today() -> date:
    """Today: the real date on the app's clock (api/clock.py, not the server's UTC). APP_TODAY pins it, for the tests
    only (they run on the test calendar's dates)."""
    return clock.today()


def today_for(db: Conn, user_id: int) -> date:
    """Today for this student: the same date for everyone (one clock). Kept per student so callers need not change."""
    return base_today()


def engine_now(db: Conn, user_id: int) -> str:
    """An event time on the engine's clock: the student's today, at the real time of day."""
    t = clock.now().time().replace(microsecond=0, tzinfo=None)
    return datetime.combine(today_for(db, user_id), t).isoformat()


# ---------------------------------------------------------------- inputs


def settings_row(db: Conn, user_id: int) -> dict[str, Any]:
    row = db.execute("SELECT * FROM learner_settings WHERE user_id = %s", (user_id,)).fetchone()
    if row is None:
        row = db.execute("INSERT INTO learner_settings (user_id) VALUES (%s) RETURNING *", (user_id,)).fetchone()
    return row


def update_settings(db: Conn, user_id: int, **fields: Any) -> None:
    settings_row(db, user_id)
    cols = []
    vals: list[Any] = []
    for k, v in fields.items():
        cols.append(f"{k} = %s")
        vals.append(Jsonb(v) if k in ("breaks", "extra_tasks", "self_rating", "onboarding_draft", "elective_choices", "skill_confidence", "practice_style", "preference_notes", "routine", "goals", "exam_pause", "focus", "course_halves") else v)
    db.execute(f"UPDATE learner_settings SET {', '.join(cols)}, updated_at = now() WHERE user_id = %s", (*vals, user_id))


def academic_profile(db: Conn, user_id: int) -> dict[str, Any] | None:
    """The engine's view of the academic record: programme, semester, electives chosen, latest grades."""
    s = db.execute("SELECT * FROM students WHERE user_id = %s", (user_id,)).fetchone()
    if s is None:
        return None
    rows = db.execute(
        "SELECT course_id, slot_id, grade, attempt, semester FROM student_courses WHERE student_id = %s ORDER BY attempt, semester",
        (user_id,),
    ).fetchall()
    grades: dict[str, str] = {}
    electives: dict[str, str] = {}
    for r in rows:  # later attempts overwrite earlier ones
        if r["grade"] is not None:
            grades[r["course_id"]] = r["grade"]
        if r["slot_id"]:
            electives[r["slot_id"]] = r["course_id"]
    # the engine knows only catalogue courses
    known = kb().courses
    # registered this semester, with no grade yet, though the catalogue puts it in another one: a backlog taken again
    # (an overload). B12: it got no study time and its credits weren't counted.
    sem = s["current_semester"]
    retakes = sorted({
        r["course_id"] for r in rows
        if r["semester"] == sem and r["grade"] is None and not r["slot_id"] and r["course_id"] in known and known[r["course_id"]].semester != sem
    })
    return {
        "student_id": str(user_id),
        "programme": s["programme_id"],
        "semester": sem,
        "honours": s["honours"],
        "electives": {k: v for k, v in electives.items() if k in known and v in known},
        "grades": {k: v for k, v in grades.items() if k in known},
        **({"retakes": retakes} if retakes else {}),
    }


def term_profile(db: Conn, user_id: int) -> dict[str, Any]:
    """The profile for what the student takes each term (enrolment, classes, minors): the engine's profile when there
    is a goal, else the academic record with the electives picked so far. A student with only a guidance goal
    (docs/guidance-goals/README.md) has no roadmap but still has a semester. Raises LookupError with no record."""
    try:
        return engine_profile(db, user_id)
    except LookupError:
        prof = academic_profile(db, user_id)
        if prof is None:
            raise
        picks = {k: v for k, v in (settings_row(db, user_id).get("elective_choices") or {}).items() if k not in prof["electives"]}
        prof["electives"] = {**prof["electives"], **picks}
        return prof


def engine_profile(db: Conn, user_id: int, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Academic record + the student's choices, in the engine's profile shape.

    `overrides` replaces learner_settings fields, for previews that are not saved yet.
    """
    prof = academic_profile(db, user_id)
    if prof is None:
        raise LookupError("no academic profile")
    s = dict(settings_row(db, user_id))
    s.update(overrides or {})
    if not s.get("goal_variant_id") or not s.get("hard_date"):
        raise LookupError("no goal yet")
    hard = s["hard_date"]
    picks = {k: v for k, v in (s.get("elective_choices") or {}).items() if k not in prof["electives"]}
    prof["electives"] = {**prof["electives"], **picks}
    prof.update(
        {
            "hours": {"weekday_minutes": [int(m) for m in s["weekday_minutes"]]},
            "breaks": s["breaks"],
            "exam_pause": s.get("exam_pause") or dict(PAUSE_DEFAULT),  # the column's default (B9), not "off"
            "include_semester": bool(s["include_semester"]),
            "extra_tasks": s["extra_tasks"],
            "goal": {"variant_id": s["goal_variant_id"], "hard_date": hard if isinstance(hard, str) else hard.isoformat()},
        }
    )
    # the student's other goals (strategy B15): only when there are some, so a one-goal profile is unchanged
    goals = [g for g in s.get("goals") or [] if g.get("variant_id") != s["goal_variant_id"]]
    if goals:
        prof["goals"] = goals
    if (s.get("focus") or {}).get("topic_id"):
        prof["focus"] = s["focus"]["topic_id"]  # only when set, so a profile without one is unchanged
    if s.get("course_halves"):  # modules the student moved to the other half of their course's term
        prof["course_halves"] = s["course_halves"]
    return prof


def events(db: Conn, user_id: int) -> list[dict[str, Any]]:
    """The engine's event log: what the student started and finished, plus one `answer` event per
    counted answer (api/answers.py decides which count). `score` rows (one per sitting) stay in the table for
    the history pages and the streak; mastery no longer reads them. course_block is the api's own. `test_out` is a
    test-out check's result after a strongly passed course (roadmap/state.py)."""
    from api import answers  # imported here: answers imports this module

    rows = db.execute(
        "SELECT type, payload, at, source FROM learner_events WHERE user_id = %s AND type IN ('started', 'finished', 'test_out') ORDER BY id",
        (user_id,),
    ).fetchall()
    log = [{**r["payload"], "type": r["type"], "at": r["at"].isoformat(), "source": r["payload"].get("source", r["source"])} for r in rows]
    return log + answers.events(db, user_id)


def add_event(db: Conn, user_id: int, type_: str, payload: dict[str, Any], source: str) -> None:
    db.execute(
        "INSERT INTO learner_events (user_id, type, payload, at, source) VALUES (%s, %s, %s, %s, %s)",
        (user_id, type_, Jsonb(payload), engine_now(db, user_id), source),
    )


# ---------------------------------------------------------------- plans


def current_plan(db: Conn, user_id: int) -> dict[str, Any] | None:
    row = db.execute(
        "SELECT version, plan, reason, created_at FROM plans WHERE user_id = %s ORDER BY version DESC LIMIT 1", (user_id,)
    ).fetchone()
    return row


def plan_history(db: Conn, user_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        "SELECT version, reason, created_at, plan->'summary' AS summary, plan->'status' AS status, plan->'changes' AS changes "
        "FROM plans WHERE user_id = %s ORDER BY version DESC",
        (user_id,),
    ).fetchall()
    return rows


def build(db: Conn, user_id: int, overrides: dict[str, Any] | None = None, mode: str | None = None, extra_events: list[dict] | None = None) -> dict[str, Any]:
    """A fresh roadmap from today. Not saved."""
    profile = engine_profile(db, user_id, overrides)
    s = settings_row(db, user_id)
    chosen = mode or (overrides or {}).get("mode") or s["mode"]
    cur = current_plan(db, user_id)
    version = (cur["version"] + 1) if cur else 1
    evs = events(db, user_id) + (extra_events or [])
    today = today_for(db, user_id)
    # compress keeps each module's form from the plan the student accepted, where it can (minimal repair, F-087)
    plan = build_plan(kb(), profile, evs, today, mode=chosen, version=version, previous=cur["plan"] if cur else None)
    if cur is not None:
        from api.roadmap.replan import diff, disruption

        plan["changes"] = diff(kb(), cur["plan"], plan, build_state(kb(), profile, evs))
        plan["disruption"] = disruption(cur["plan"], plan, today)
    return plan


def fit_choices(db: Conn, user_id: int, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    profile = engine_profile(db, user_id, overrides)
    return fit_options(kb(), profile, events(db, user_id), today_for(db, user_id))


def replan_options(db: Conn, user_id: int) -> dict[str, Any] | None:
    cur = current_plan(db, user_id)
    if cur is None:
        return None
    profile = engine_profile(db, user_id)
    return replan(kb(), profile, events(db, user_id), today_for(db, user_id), cur["plan"])


def locks(db: Conn, user_id: int) -> list[dict[str, Any]]:
    """What the student ruled out and every preview must respect (plan_locks, strategy B2)."""
    return db.execute(
        "SELECT id, kind, target, reason, created_at FROM plan_locks WHERE user_id = %s AND released_at IS NULL ORDER BY id", (user_id,)
    ).fetchall()


def ruled_out_courses(db: Conn, user_id: int) -> dict[str, dict[str, Any]]:
    return {lk["target"]["course_id"]: lk for lk in locks(db, user_id) if lk["kind"] == "elective_out"}


def check(db: Conn, user_id: int, plan: dict[str, Any], overrides: dict[str, Any] | None = None) -> list[str]:
    """The verifier's rules, plus the student's locks: a choice they ruled out is a broken rule like any other.
    Only the student's own picks are checked; a course the institute already allotted is a fact, not a choice."""
    problems = verify(kb(), engine_profile(db, user_id, overrides), events(db, user_id), plan)
    picks = (overrides or {}).get("elective_choices")
    if picks is None:
        picks = settings_row(db, user_id).get("elective_choices") or {}
    out = ruled_out_courses(db, user_id)
    problems += [f"chooses {course} for {slot}, which the student ruled out" for slot, course in sorted(picks.items()) if course in out]
    return problems


def lock_student(db: Conn, user_id: int) -> None:
    """Serialise plan writes for one student (two tabs, a double click). Only holds inside a transaction."""
    db.execute("SELECT 1 FROM users WHERE id = %s FOR UPDATE", (user_id,))


def save_plan(db: Conn, user_id: int, plan: dict[str, Any], reason: str) -> int:
    with db.transaction():
        lock_student(db, user_id)
        cur = current_plan(db, user_id)
        version = (cur["version"] + 1) if cur else 1
        plan = {**plan, "version": version}
        db.execute(
            "INSERT INTO plans (user_id, version, plan, fingerprint, reason) VALUES (%s, %s, %s, %s, %s)",
            (user_id, version, Jsonb(plan), plan.get("fingerprint", ""), reason),
        )
        if (plan.get("focus") or {}).get("done"):
            # the focus topic is done: the roadmap goes back to its usual order from the next build
            db.execute("UPDATE learner_settings SET focus = NULL, updated_at = now() WHERE user_id = %s", (user_id,))
    return version


def rebuild_and_save(db: Conn, user_id: int, reason: str) -> dict[str, Any]:
    plan = build(db, user_id)
    save_plan(db, user_id, plan, reason)
    return plan


def plan_summary(plan: dict[str, Any]) -> dict[str, Any]:
    """The few numbers a person (or the chat model) needs, without the day list."""
    s = plan.get("summary", {})
    return {
        "status": plan.get("status"),
        "mode": plan.get("mode"),
        "hard_date": plan.get("hard_date"),
        "finish_date": s.get("finish_date"),
        "goal_hours": round(s.get("goal_minutes", 0) / 60, 1),
        "shortfall_hours": round(s.get("shortfall_minutes", 0) / 60, 1),
        "slack_hours": round(s.get("slack_minutes", 0) / 60, 1),
        "modules": len(plan.get("modules", {})),
        "cuts": len(plan.get("cuts", [])),
        # the goal's modules a course teaches before its date: part of the goal, studied in the course
        **({"in_courses_hours": round(sum(b["minutes"] for b in plan["booked"].values()) / 60, 1), "in_courses_modules": len(plan["booked"])} if plan.get("booked") else {}),
        # several goals (B15): each goal's own date and status
        **(
            {"goals": [{k: g[k] for k in ("variant_id", "name", "primary", "share", "hard_date", "status", "finish_date")} for g in plan["goals"]]}
            if plan.get("goals")
            else {}
        ),
        # course units the roadmap can't fit before their exam (B24: computed, but never shown), hours per course
        **({"semester_behind": behind} if (behind := _semester_behind(plan)) else {}),
    }


def _semester_behind(plan: dict[str, Any]) -> list[dict[str, Any]]:
    left: dict[str, int] = {}
    for x in plan.get("semester_shortfall", []):
        if x.get("reason") == "does not fit before its exam":
            left[x["course_id"]] = left.get(x["course_id"], 0) + x["minutes"]
    courses = kb().courses
    return [{"course_id": c, "name": courses[c].name if c in courses else c, "hours": round(m / 60, 1)} for c, m in left.items()]


# ---------------------------------------------------------------- capacity (handoff F-026, api/capacity.py)


def capacity(db: Conn, user_id: int) -> dict[str, Any]:
    """Observed weekly capacity against the declared week: see api.capacity.capacity for the contract."""
    from api import capacity as cap

    return cap.capacity(db, user_id)


def to_json(obj: Any) -> Any:
    return json.loads(json.dumps(obj, default=str))
