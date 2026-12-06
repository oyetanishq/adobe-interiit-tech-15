"""Re-processing after an edit to the data an admin can change (docs/data-control/README.md).

Every change to a watched table (the data_change trigger, migration 0050) is a `data_changes` row: who made it, the row
before and after, and whether what depends on it was redone. This module redoes it.

- An admin's route calls `process(db, this_tx=True)` inside the transaction that made the edit, so the answer it gives
  the admin is the student after re-processing, and nothing is left for the background.
- Everything else (an edit in Adminer or psql, the per-student work a course change fans out to, a retry) is picked
  up by a listener thread in every api process: it LISTENs on `data_changed` and sweeps every SWEEP_SECONDS for
  anything a lost notification left behind. Rows are claimed FOR UPDATE SKIP LOCKED, so two processes never redo
  the same change.

What "redo" means follows from the app's rule that facts are written once and worked out on read: the record,
mastery and what the chat is sent are recomputed on the next read anyway. What is left:

- per student: older update previews go stale (and their bell cards), the roadmap is rebuilt and, when it differs, offered
  as a preview with a bell card (handoff F-078: never replaced behind the student's back), the Study Circles skill
  cache is dropped, and users.data_version moves so an open page refetches;
- for answers: the cached item medians and difficulties are dropped;
- for the course catalogue: the new catalogue is checked (a broken one is refused, and the last good one stays
  served), its generation moves so every process reloads its knowledge base, and every student it touches gets the
  per-student work as a `fanout` row of their own.
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from typing import Any

from psycopg.types.json import Jsonb

from api import engine
from api.db import connect, redis_client
from api.engine import Conn
from api.roadmap.kb import KBError

log = logging.getLogger(__name__)

CHANNEL = "data_changed"
CATALOGUE_CHANNEL = "catalogue_changed"
SWEEP_SECONDS = 10
BATCH = 500
MAX_TRIES = 3

RECORD = {"students", "student_courses"}
EVIDENCE = {"attempts", "learner_events"}
STUDENT = RECORD | EVIDENCE | {"users", "learner_settings", "course_change"}
CATALOGUE = {"courses", "course_topics", "course_links"}
TOOLS = ["record_changed", "data_changed"]  # the previews this module makes

RECORD_LABEL = "Your academic record was updated"
LABELS = {
    "evidence": "Your test results were updated",
    "settings": "Your plan settings were updated",
    "catalogue": "Your courses were updated",
}
WHAT = {"evidence": "test results", "settings": "plan settings", "catalogue": "course catalogue"}


# ---------------------------------------------------------------- the catalogue's generation


def current_generation(db: Conn) -> int:
    return int(db.execute("SELECT generation FROM catalogue_meta WHERE id = 1").fetchone()["generation"])


def bump_generation(db: Conn) -> int:
    """A new catalogue: move its generation and tell every api process (delivered when the transaction commits)."""
    gen = int(db.execute("UPDATE catalogue_meta SET generation = generation + 1, changed_at = now() WHERE id = 1 RETURNING generation").fetchone()["generation"])
    db.execute("SELECT pg_notify(%s, %s)", (CATALOGUE_CHANNEL, str(gen)))
    return gen


def after_commit(out: dict[str, Any]) -> None:
    """Once the transaction `process` ran in has committed: serve the new catalogue in this process at once."""
    if out.get("generation") is not None:
        engine.want_generation(out["generation"])


# ---------------------------------------------------------------- processing


def process(db: Conn, this_tx: bool = False, limit: int = BATCH) -> dict[str, Any]:
    """Claim pending changes and redo what depends on them. Call inside a transaction, then `after_commit`.
    `this_tx`: only the changes this transaction made (an admin's route). Returns {claimed, done, failed, skipped,
    generation (when the catalogue moved), students (ids re-processed), fanout (students queued), results}."""
    own = "AND tx = pg_current_xact_id() " if this_tx else ""
    rows = db.execute(
        "SELECT * FROM data_changes WHERE (status = 'pending' "
        "OR (status = 'failed' AND attempts < %s AND processed_at < now() - make_interval(secs => 30 * attempts))) "
        f"{own}ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED",
        (MAX_TRIES, limit),
    ).fetchall()
    out: dict[str, Any] = {"claimed": len(rows), "done": 0, "failed": 0, "skipped": 0, "generation": None, "students": [], "fanout": 0, "results": {}}
    if not rows:
        return out
    # what this module writes (a proposal, a missing settings row) is the app's own work, not another admin edit
    db.execute("SELECT set_config('kibo.source', 'app', true)")

    catalogue = [r for r in rows if r["entity"] in CATALOGUE]
    by_student: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if r["entity"] in CATALOGUE:
            continue
        if r["student_id"] is None or r["entity"] not in STUDENT:
            _finish(db, [r], "skipped", {"note": "nothing depends on it"})
            out["skipped"] += 1
        else:
            by_student[r["student_id"]].append(r)

    if catalogue:
        _catalogue(db, catalogue, out)

    for uid, changes in sorted(by_student.items()):
        if db.execute("SELECT 1 FROM users WHERE id = %s AND role = 'student'", (uid,)).fetchone() is None:
            _finish(db, changes, "skipped", {"note": "the student no longer exists"})
            out["skipped"] += len(changes)
            continue
        try:
            with db.transaction():  # a savepoint: one student's failure leaves the others' work in place
                result = student(db, uid, {c["entity"] for c in changes})
        except Exception as exc:  # noqa: BLE001 - recorded on the change and retried; the edit itself stands
            log.exception("re-processing student %s failed", uid)
            _fail(db, changes, exc)
            out["failed"] += len(changes)
            continue
        _finish(db, changes, "done", result)
        out["done"] += len(changes)
        out["students"].append(uid)
        out["results"][uid] = result
    return out


def _finish(db: Conn, changes: list[dict[str, Any]], status: str, result: dict[str, Any]) -> None:
    db.execute(
        "UPDATE data_changes SET status = %s, result = %s, error = NULL, attempts = attempts + 1, processed_at = now() WHERE id = ANY(%s)",
        (status, Jsonb(engine.to_json(result)), [c["id"] for c in changes]),
    )


def _fail(db: Conn, changes: list[dict[str, Any]], exc: Exception) -> None:
    db.execute(
        "UPDATE data_changes SET status = 'failed', error = %s, attempts = attempts + 1, processed_at = now() WHERE id = ANY(%s)",
        (f"{type(exc).__name__}: {exc}"[:2000], [c["id"] for c in changes]),
    )


def _catalogue(db: Conn, changes: list[dict[str, Any]], out: dict[str, Any]) -> None:
    """A change to the course catalogue: check it, move its generation, and queue every student it touches."""
    try:
        engine.candidate_kb(db)
    except KBError as exc:
        # only an edit made outside the admin routes gets here (they refuse a broken catalogue before it commits):
        # every process keeps serving the last good one until the catalogue is fixed
        _fail(db, changes, exc)
        db.execute("UPDATE data_changes SET attempts = %s WHERE id = ANY(%s)", (MAX_TRIES, [c["id"] for c in changes]))  # retrying can't help
        out["failed"] += len(changes)
        return
    out["generation"] = bump_generation(db)
    courses = sorted({c["entity_id"] for c in changes if c["entity_id"]} | {(c["after"] or c["before"] or {}).get("needs_course_id") for c in changes if c["entity"] == "course_links"} - {None})
    programmes = sorted({p for c in changes if c["entity"] == "courses" for p in ((c["before"] or {}).get("programme_id"), (c["after"] or {}).get("programme_id")) if p})
    uids = affected_students(db, courses, programmes)
    reason = next((c["reason"] for c in changes if c["reason"]), None)  # the admin's own why, if they gave one
    for uid in uids:
        row = db.execute(
            "INSERT INTO data_changes (entity, entity_id, student_id, op, source, actor_id, reason) VALUES ('course_change', %s, %s, 'fanout', 'reprocess', %s, %s) RETURNING id",
            (",".join(courses), uid, changes[0]["actor_id"], reason),
        ).fetchone()
        db.execute("SELECT pg_notify(%s, %s)", (CHANNEL, str(row["id"])))
    _finish(db, changes, "done", {"generation": out["generation"], "courses": courses, "students_queued": len(uids)})
    out["done"] += len(changes)
    out["fanout"] += len(uids)


def affected_students(db: Conn, courses: list[str], programmes: list[str]) -> list[int]:
    """Students a change to these courses can touch: the course is in their record or their elective picks, or it is
    still ahead of them in their programme."""
    if not courses:
        return []
    rows = db.execute(
        """
        SELECT DISTINCT u.id FROM users u JOIN students s ON s.user_id = u.id
        LEFT JOIN learner_settings ls ON ls.user_id = u.id
        WHERE u.role = 'student' AND (
            EXISTS (SELECT 1 FROM student_courses sc WHERE sc.student_id = u.id AND sc.course_id = ANY(%(c)s))
            OR EXISTS (SELECT 1 FROM jsonb_each_text(coalesce(ls.elective_choices, '{}')) e WHERE e.value = ANY(%(c)s))
            OR EXISTS (SELECT 1 FROM courses k WHERE k.id = ANY(%(c)s) AND k.programme_id = s.programme_id AND k.semester >= s.current_semester)
            OR (s.programme_id = ANY(%(p)s) AND NOT EXISTS (SELECT 1 FROM courses k WHERE k.id = ANY(%(c)s)))
        )
        ORDER BY u.id
        """,
        {"c": courses, "p": programmes},
    ).fetchall()
    return [r["id"] for r in rows]


def _kind(entities: set[str]) -> str:
    if entities & (RECORD | {"users"}):
        return "record"
    if entities & EVIDENCE:
        return "evidence"
    if "course_change" in entities:
        return "catalogue"
    return "settings"


def student(db: Conn, uid: int, entities: set[str]) -> dict[str, Any]:
    """Redo what depends on one student's data after it changed. Returns what was done."""
    kind = _kind(entities)
    if entities & EVIDENCE:
        from api import answers, difficulty

        answers.forget_medians()
        difficulty.forget()
    result: dict[str, Any] = {"kind": kind, "proposal_id": None, "plan": "no roadmap yet"}
    from api import tools

    old = tools.supersede(db, uid, TOOLS)
    if old:  # their bell cards are out of date too
        db.execute("UPDATE buddy_notifications SET status = 'dismissed' WHERE user_id = %s AND proposal_id = ANY(%s)", (uid, old))
        result["stale_previews"] = old
    cur = engine.current_plan(db, uid)
    if cur is not None:
        result.update(_offer(db, uid, cur, kind))
    redis_client.delete(f"circles:skills:{uid}")
    db.execute("UPDATE users SET data_version = data_version + 1 WHERE id = %s", (uid,))
    return result


def _offer(db: Conn, uid: int, cur: dict[str, Any], kind: str) -> dict[str, Any]:
    """Rebuild the roadmap from the data as it is now; when it differs, store it as a preview with a bell card."""
    from api import tools

    plan = engine.build(db, uid)
    if plan.get("fingerprint") == cur["plan"].get("fingerprint") or not plan.get("changes"):
        return {"plan": "unchanged"}
    tool = "record_changed" if kind == "record" else "data_changed"
    label = RECORD_LABEL if kind == "record" else LABELS[kind]
    stored = tools.store_proposal(db, uid, cur, {"tool": tool, "args": {"kind": kind}, "overrides": {}}, label, plan)
    what = "academic record" if kind == "record" else WHAT[kind]
    body = (
        f"Your {what} was updated, so I worked out what that means for your roadmap. Have a look and apply it, or keep your current plan."
        if stored["status"] == "pending"
        else f"Your {what} was updated, and your roadmap no longer fits it as it is. Your current plan stays for now: ask me about the options."
    )
    family = "record" if kind == "record" else "data"
    db.execute(
        "INSERT INTO buddy_notifications (user_id, family, kind, trigger_key, body, chips, proposal_id) VALUES (%s, %s, 'suggestion', %s, %s, '[]', %s) "
        "ON CONFLICT (user_id, trigger_key) DO NOTHING",
        (uid, family, f"{family}:{stored['id']}", body, stored["id"]),
    )
    return {"plan": "update offered" if stored["status"] == "pending" else "no longer fits", "proposal_id": stored["id"], "changes": stored["changes_total"]}


def drain() -> int:
    """Process everything pending, batch by batch, each in its own transaction. Returns how many changes were claimed."""
    total = 0
    with connect() as db:
        while True:
            with db.transaction():
                out = process(db)
            after_commit(out)
            total += out["claimed"]
            if out["claimed"] == 0:  # a course change queues its students as new rows: go round until none are left
                return total


# ---------------------------------------------------------------- the listener


_stop = threading.Event()


def start_listener() -> None:
    """In every api process: LISTEN for changes and new catalogues, and sweep for anything a notification missed."""

    def run() -> None:
        while not _stop.is_set():
            try:
                with connect() as conn:
                    conn.execute(f"LISTEN {CHANNEL}")
                    conn.execute(f"LISTEN {CATALOGUE_CHANNEL}")
                    while not _stop.is_set():
                        engine.want_generation(current_generation(conn))
                        drain()
                        for n in conn.notifies(timeout=SWEEP_SECONDS, stop_after=1):
                            if n.channel == CATALOGUE_CHANNEL:
                                engine.want_generation(int(n.payload))
            except Exception:  # noqa: BLE001 - the database may be restarting: try again shortly
                log.exception("the data-change listener failed; retrying")
                _stop.wait(5)

    _stop.clear()
    threading.Thread(target=run, name="data-changes", daemon=True).start()


def stop_listener() -> None:
    _stop.set()


# ---------------------------------------------------------------- in words


SKIP_KEYS = {"updated_at", "created_at", "password_hash", "tx"}


def _diff(before: dict[str, Any] | None, after: dict[str, Any] | None) -> list[str]:
    b, a = before or {}, after or {}
    return [k for k in sorted(set(a) | set(b)) if k not in SKIP_KEYS and a.get(k) != b.get(k)]


def _v(value: Any) -> str:
    if value is None or value == "":
        return "none"
    if isinstance(value, list):
        return ", ".join(map(str, value)) or "none"
    return str(value)


def describe(change: dict[str, Any]) -> str:
    """One change in a line a person can read: for the admin's change log and the buddy's learner_state."""
    e, op, b, a = change["entity"], change["op"], change.get("before") or {}, change.get("after") or {}
    row = a or b
    if op == "fanout":
        courses = [c for c in (change.get("entity_id") or "").split(",") if c]
        return ("Course " + ", ".join(courses[:5]) + (" and more" if len(courses) > 5 else "") + " changed") if courses else "Course catalogue changed"
    if e == "student_courses":
        course = row.get("course_id")
        if op == "insert":
            return f"{course} recorded for semester {row.get('semester')}" + (f", grade {row['grade']}" if row.get("grade") else "")
        if op == "delete":
            return f"{course} attempt {row.get('attempt')} removed"
        if "grade" in _diff(b, a):
            return f"{course} grade {_v(b.get('grade'))} → {_v(a.get('grade'))}"
    if e == "attempts":
        q = row.get("question_id")
        if op == "insert":
            return f"Answer to {q} added ({'correct' if row.get('correct') else 'wrong'})"
        if op == "delete":
            return f"Answer to {q} deleted"
        if b.get("voided_at") is None and a.get("voided_at") is not None:
            return f"Answer to {q} voided" + (f": {a['void_reason']}" if a.get("void_reason") else "")
        if b.get("voided_at") is not None and a.get("voided_at") is None:
            return f"Answer to {q} restored"
        if "score" in _diff(b, a) or "correct" in _diff(b, a):
            return f"Answer to {q} rescored {_v(b.get('score'))} → {_v(a.get('score'))}"
    if e == "learner_events" and row.get("type") == "score":
        p = row.get("payload") or {}
        verb = {"insert": "added", "delete": "removed"}.get(op, "changed")
        return f"Test result {verb}: {p.get('topic_id')} {round(100 * float(p.get('score') or 0))}%"
    if e == "course_topics":
        if op == "insert":
            return f"{row.get('course_id')} now teaches {row.get('topic_id')} (level {row.get('level')})"
        if op == "delete":
            return f"{row.get('course_id')} no longer teaches {row.get('topic_id')}"
        return f"{row.get('course_id')}: {row.get('topic_id')} level {_v(b.get('level'))} → {_v(a.get('level'))}"
    if e == "course_links":
        if op == "insert":
            return f"{row.get('course_id')} now needs {row.get('needs_course_id')}"
        return f"{row.get('course_id')} no longer needs {row.get('needs_course_id')}"
    if e == "courses":
        if op == "insert":
            return f"Course {row.get('id')} added: {row.get('name')}"
        if op == "delete":
            return f"Course {row.get('id')} removed"
    noun = {"students": "Profile", "learner_settings": "Plan settings", "courses": f"Course {row.get('id')}", "learner_events": "Activity", "users": "Account"}.get(e, e)
    if op != "update":
        return f"{noun} {op}d" if op != "insert" else f"{noun} added"
    fields = _diff(b, a)
    if len(fields) <= 3 and all(not isinstance(a.get(k), (dict, list)) or len(str(a.get(k))) < 40 for k in fields):
        return f"{noun}: " + "; ".join(f"{k.replace('_', ' ')} {_v(b.get(k))} → {_v(a.get(k))}" for k in fields)
    return f"{noun}: " + ", ".join(k.replace("_", " ") for k in fields) + " changed"


def recent_for_student(db: Conn, uid: int, days: int = 14, limit: int = 8) -> list[str]:
    """What an admin changed about this student lately, in words, newest first (for the buddy's learner_state)."""
    rows = db.execute(
        "SELECT entity, entity_id, op, before, after, reason, created_at FROM data_changes WHERE student_id = %s AND status IN ('done', 'pending', 'processing') "
        "AND created_at > now() - make_interval(days => %s) ORDER BY id DESC LIMIT %s",
        (uid, days, limit),
    ).fetchall()
    return [f"{r['created_at'].date().isoformat()} {describe(r)}" + (f" (reason: {r['reason']})" if r["reason"] else "") for r in rows]
