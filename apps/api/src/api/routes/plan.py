"""The student's roadmap: current version, today's work, marking work done, missed-work replans,
version history, and the demo clock."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from api import answers as evidence
from api import bank, capacity, engine, resources, semester, tools
from api.db import Db
from api.engine import kb
from api.roadmap.state import clamp_minutes
from api.routes.practice import _attempted, _score_event
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me", tags=["plan"])


def _require_plan(db: Db, uid: int) -> dict[str, Any]:
    cur = engine.current_plan(db, uid)
    if cur is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No roadmap yet: finish onboarding first")
    return cur


def _skill_of(module_id: str | None) -> str | None:
    m = kb().modules.get(module_id or "")
    return kb().topics[m.topic_id].skill_id if m else None


def _done_ids(db: Db, uid: int) -> set[str]:
    out = set()
    for e in engine.events(db, uid):
        if e["type"] == "finished":
            out.add(e.get("module_id") or e.get("task_id") or e.get("unit_id") or "")
    return out


def _decorate(day: dict[str, Any], done: set[str], blocks: dict[str, Any] | None = None) -> dict[str, Any]:
    entries = []
    for e, bid in zip(day["entries"], semester.block_ids(day)):
        if bid is not None:
            entries.append({**e, "block_id": bid, "done": bid in (blocks or {}), "topic_id": None, "skill_id": None})
            continue
        ident = e.get("module_id") or e.get("task_id") or e.get("unit_id")
        members = e.get("modules") or ([ident] if ident else [])
        topic = e.get("topic_id") or (kb().modules[members[0]].topic_id if members and members[0] in kb().modules else None)
        # a module's title as the catalogue has it now: a saved roadmap keeps the title it was built with. A course's
        # module keeps its course in front ("Heat Transfer Operations · Heat exchanger design")
        title = {}
        if not e.get("modules") and e.get("module_id") in kb().modules:
            name = kb().modules[e["module_id"]].title
            title = {"title": f"{e['course']} · {name}" if e.get("course") else name}
        entries.append({**e, **title, "done": bool(members) and all(m in done for m in members), "topic_id": topic, "skill_id": _skill_of(members[0] if members else None)})
    return {**day, "entries": entries}


@router.get("/plan")
def get_plan(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    cur = _require_plan(db, uid)
    done = _done_ids(db, uid)
    blocks = semester.blocks_done(db, uid)
    plan = cur["plan"]
    goal = kb().variants[plan["variant_id"]]
    return {
        "version": cur["version"],
        "reason": cur["reason"],
        "created_at": cur["created_at"].isoformat(),
        "today": engine.today_for(db, uid).isoformat(),
        "goal": {"variant_id": goal.variant_id, "name": goal.name},
        "summary": engine.plan_summary(plan),
        "plan": {**plan, "days": [_decorate(d, done, blocks) for d in plan["days"]]},
        "skills": {s: kb().skills.get(s, s) for s in goal.skills},
        "topics": {t.topic_id: {"name": t.name, "skill_id": t.skill_id} for t in kb().topics.values()},
        "settings": engine.to_json({k: v for k, v in engine.settings_row(db, uid).items() if k in ("hard_date", "mode", "include_semester", "weekday_minutes", "breaks", "extra_tasks")}),
        "capacity": capacity.capacity(db, uid),
    }


@router.get("/plan/history")
def history(user: CurrentStudent, db: Db) -> list[dict[str, Any]]:
    return engine.to_json(engine.plan_history(db, user["id"]))


@router.get("/today")
def today(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    cur = _require_plan(db, uid)
    plan = cur["plan"]
    t = engine.today_for(db, uid).isoformat()
    done = _done_ids(db, uid)
    days = [_decorate(d, done, semester.blocks_done(db, uid)) for d in plan["days"]]
    todays = next((d for d in days if d["date"] == t), None)
    upcoming = [d for d in days if d["date"] > t][:3]
    missed = [
        {**e, "date": d["date"]}
        for d in days
        if d["date"] < t
        for e in d["entries"]
        if e["kind"] != "semester" and not e["done"]
    ]
    return {
        "today": t,
        "version": cur["version"],
        "summary": engine.plan_summary(plan),
        "day": todays,
        "upcoming": upcoming,
        "missed": missed[:20],
        "missed_count": len(missed),
    }


class DoneIn(BaseModel):
    module_id: str | None = None
    task_id: str | None = None
    unit_id: str | None = None
    spent_minutes: float | None = Field(default=None, ge=0, le=24 * 60)  # active minutes the client measured


def needs_check(module_id: str) -> bool:
    """A learning module is completed by passing a short check when its topic has quiz questions;
    otherwise (and for course self-study) the student's word is enough."""
    m = kb().modules.get(module_id)
    return bool(m and bank.topic_questions(m.topic_id, "mcq"))


@router.post("/plan/done")
def mark_done(body: DoneIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    uid = user["id"]
    ids = [x for x in (body.module_id, body.task_id, body.unit_id) if x]
    if len(ids) != 1:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Give exactly one of module_id, task_id, unit_id")
    if body.module_id and body.module_id not in kb().modules:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown module")
    if body.module_id and needs_check(body.module_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Pass the short check to complete this module")
    if body.task_id:
        # roadmap tasks are practice tests: done when their quiz is finished (routes/practice.py)
        raise HTTPException(status.HTTP_409_CONFLICT, "Take the test to complete it")
    payload: dict[str, Any] = {k: v for k, v in body.model_dump(exclude_none=True).items() if k != "spent_minutes"}
    spent = clamp_minutes(body.spent_minutes)  # active minutes, capped 1-180 (strategy B7)
    if spent is not None:
        payload["spent_minutes"] = spent
    cur = engine.current_plan(db, uid)
    if body.module_id and cur:
        m = cur["plan"].get("modules", {}).get(body.module_id)
        if m and m.get("form") == "one_shot":
            payload["form"] = "one_shot"
            payload["base_minutes"] = m.get("minutes")
    engine.add_event(db, uid, "finished", payload, "student")
    return {"status": "recorded"}


# ---------------------------------------------------------------- changes the student previews, then accepts
#
# Every route below that changes the roadmap works in two steps, bound to the exact preview (handoff F-078):
# the preview call stores each option as a proposal (tools.store_proposal: built, checked by the verifier,
# hashed with the plan version it was built on), and the apply call takes that proposal's id and goes through
# tools.decide. A preview made before the roadmap changed is refused with 412 (make a fresh one); an option
# that is not possible, or not this route's kind, with 409 or 404.


class ProposalIn(BaseModel):
    proposal_id: int


def apply_preview(db: Db, uid: int, proposal_id: int, kinds: set[str]) -> dict[str, Any]:
    """Accept one stored preview of these kinds, inside a transaction. Returns tools.decide's result plus the row."""
    try:
        with db.transaction():
            out = tools.decide(db, uid, proposal_id, True, kinds)
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such preview") from None
    except tools.Stale as exc:
        raise HTTPException(status.HTTP_412_PRECONDITION_FAILED, f"Your roadmap changed since this preview: {exc}. Make a fresh preview.") from None
    except tools.ToolError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    row = db.execute("SELECT change, preview FROM proposals WHERE id = %s", (proposal_id,)).fetchone()
    return {**out, "change": row["change"], "preview": row["preview"]}


def option_view(stored: dict[str, Any]) -> dict[str, Any]:
    """What a stored option adds to a route's preview: its id, status, and why it cannot be applied."""
    return {"proposal_id": stored["id"], "status": stored["status"], "note": stored["note"], "alternatives": stored["alternatives"]}


REPLAN_LABEL = {"shift": "Missed work: moved everything later", "compress": "Missed work: kept the finish date, trimmed optional work"}


@router.post("/plan/replan/preview")
def replan_options(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Shift (keep everything, move the finish) or compress (keep the finish, cut optional work), each stored as
    a proposal to accept with POST /plan/replan."""
    uid = user["id"]
    cur = _require_plan(db, uid)
    opts = engine.replan_options(db, uid)
    assert opts is not None
    tools.supersede(db, uid, ["replan_missed"])
    for k in ("shift", "compress"):
        p = opts[k].pop("plan")
        stored = tools.store_proposal(db, uid, cur, {"tool": "replan_missed", "args": {"option": k}, "overrides": {"mode": "compress"} if k == "compress" else {}}, REPLAN_LABEL[k], p)
        opts[k].update(option_view(stored))
        if stored["status"] != "pending" and opts[k]["offered"]:  # the verifier rejected it
            opts[k].update(offered=False, why_not=stored["note"])
        opts[k]["summary"] = engine.plan_summary(p)
        opts[k]["changes"] = p.get("changes", [])[:40]
    return engine.to_json(opts)


@router.post("/plan/replan")
def accept_replan(body: ProposalIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    out = apply_preview(db, user["id"], body.proposal_id, {"replan_missed"})
    return {"summary": out["summary"], "version": out["version"]}


def _update_view(db: Db, uid: int, cur: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    new_events = db.execute(
        "SELECT count(*) AS n FROM learner_events WHERE user_id = %s AND created_at > %s AND type = 'score'", (uid, cur["created_at"])
    ).fetchone()["n"]
    same = plan.get("fingerprint") == cur["plan"].get("fingerprint")
    changes = [c for c in plan.get("changes", []) if c.get("change") != "moved"] or plan.get("changes", [])
    return {
        "new_scores": new_events,
        "changed": not same and bool(plan.get("changes")),
        "current": engine.plan_summary(cur["plan"]),
        "proposed": engine.plan_summary(plan),
        "changes": changes[:40],
        "changes_total": len(plan.get("changes", [])),
    }


@router.get("/plan/update")
def update_check(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Would a rebuild with everything recorded since this version (scores, finished work, admin edits to grades)
    change the roadmap? Read-only: Home asks on every visit, to offer "Update my roadmap"."""
    uid = user["id"]
    cur = _require_plan(db, uid)
    return engine.to_json(_update_view(db, uid, cur, engine.build(db, uid)))


@router.post("/plan/update/preview")
def update_preview(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The update as a preview to accept with POST /plan/update: nothing changes until the student accepts it.
    No proposal is made when nothing would change (proposal_id is null)."""
    uid = user["id"]
    cur = _require_plan(db, uid)
    plan = engine.build(db, uid)
    view = _update_view(db, uid, cur, plan)
    tools.supersede(db, uid, ["update"])
    opt: dict[str, Any] = {"proposal_id": None, "status": None, "note": None, "alternatives": None}
    if view["changed"]:
        opt = option_view(tools.store_proposal(db, uid, cur, {"tool": "update", "args": {}, "overrides": {}}, "Updated with new evidence", plan))
    return engine.to_json({**view, **opt})


@router.post("/plan/update")
def apply_update(body: ProposalIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    out = apply_preview(db, user["id"], body.proposal_id, {"update"})
    return {"summary": out["summary"], "version": out["version"]}


@router.get("/plan/map")
def plan_map(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The current roadmap in the island map's shape: goal -> skills -> topics -> stops.

    Built live from the accepted roadmap and the event log, so it moves as the student works: finished
    modules and tests are done (in the order they were finished), the first unfinished stop is "you are
    here", and the rest follow in the roadmap's own order. Tests added to the roadmap are stops too.

    What the student's evidence already covers, so the roadmap skips it, is drawn too, as "known" stops done when it
    was shown: the goal's foundations stay on the map.

    Only the goal's skills are drawn (decided 2026-11-29): course-topic tests and the reviews a course-topic
    score adds from other skills stay in the daily plan (the dashboard) and are left off My Journey."""
    from api.roadmap.state import build_state

    uid = user["id"]
    cur = _require_plan(db, uid)
    plan = cur["plan"]
    variant = kb().variants[plan["variant_id"]]
    evs = engine.events(db, uid)
    state = build_state(kb(), engine.engine_profile(db, uid), evs)
    s = engine.settings_row(db, uid)
    picks, avoid = s.get("learning_formats") or [], (s.get("preference_notes") or {}).get("avoid") or []
    req_levels = {}
    for t in kb().topics.values():
        level = variant.required(t)
        if level is not None:
            req_levels[t.topic_id] = level
    tasks_done = {e["task_id"]: e["at"] for e in evs if e["type"] == "finished" and e.get("task_id")}
    today_iso = engine.today_for(db, uid).isoformat()
    task_defs = {t["id"]: t for t in engine.settings_row(db, uid)["extra_tasks"]}

    # where each stop first appears in the roadmap's days: the study order
    position: dict[str, int] = {}
    for d in plan["days"]:
        for e in d["entries"]:
            for ident in e.get("modules") or [e.get("module_id") or e.get("task_id")]:
                if ident and ident not in position:
                    position[ident] = len(position)

    rows: list[dict[str, Any]] = []
    for mid, m in plan.get("modules", {}).items():
        mod = kb().modules.get(mid)
        if mod is None:  # a saved roadmap can name a module the catalogue has since replaced: the next rebuild drops it
            continue
        done_at = state.finished_at.get(mid)
        rows.append({"id": mid, "kind": "module", "topic_id": mod.topic_id, "title": mod.title, "level": mod.level, "minutes": m["minutes"],
                     "first_day": m.get("first_day"), "last_day": m.get("last_day"), "done_at": done_at.isoformat() if done_at else None})
    for tid, t in (plan.get("extra_tasks") or {}).items():
        rows.append({"id": tid, "kind": "test", "topic_id": t["topic_id"], "title": t["title"], "level": kb().topics[t["topic_id"]].level,
                     "minutes": t["minutes"], "first_day": t.get("first_day"), "last_day": t.get("last_day"), "done_at": tasks_done.get(tid)})
    # finished work drops out of later versions: keep it on the map as done
    seen = {r["id"] for r in rows}
    for mid, when in state.finished_at.items():
        mod = kb().modules.get(mid)
        if mod and mid not in seen and mod.level <= req_levels.get(mod.topic_id, 0):
            day = when.date().isoformat()
            rows.append({"id": mid, "kind": "module", "topic_id": mod.topic_id, "title": mod.title, "level": mod.level, "minutes": mod.minutes,
                         "first_day": day, "last_day": day, "done_at": when.isoformat()})
    for tid, at in tasks_done.items():
        t = task_defs.get(tid)
        if t and tid not in seen and t["topic_id"] in kb().topics:
            rows.append({"id": tid, "kind": "test", "topic_id": t["topic_id"], "title": t["title"], "level": kb().topics[t["topic_id"]].level,
                         "minutes": t["minutes"], "first_day": at[:10], "last_day": at[:10], "done_at": at})

    # what the student showed they know: the goal's modules their evidence covers, so the roadmap never scheduled
    # them (a mastered topic, up to the level shown; the first module of one a passed skill check made provisional).
    # They stay on the map as "known", done when it was shown, so the goal's foundations don't vanish from it.
    for tid, req in req_levels.items():
        ts = state.topics.get(tid)
        shown = min(state.level(tid), req)
        chain = kb().chain.get(tid, [])
        known = [m for m in chain if m.level <= shown] or (chain[:1] if tid in state.skip_first else [])
        if not known or ts is None:
            continue
        when = ts.mastered_at if shown else ts.last_at
        if when is None:
            continue
        day = when.date().isoformat()
        note = (
            f"Not scheduled: your answers show level {state.level(tid)} on this topic (see Mastery)"
            if shown
            else f"Not scheduled: {state.skip_first[tid]}"
        )
        # they follow what the student finished of the topic that day: the module whose check showed it comes first
        that_day = [t for m in chain if (t := state.finished_at.get(m.module_id)) is not None and t.date() == when.date()]
        after = max([when, *that_day])
        for mod in known:
            if mod.module_id not in seen and mod.module_id not in state.finished_at:
                rows.append({"id": mod.module_id, "kind": "known", "topic_id": tid, "title": mod.title, "level": mod.level, "minutes": mod.minutes,
                             "first_day": day, "last_day": day, "done_at": after.isoformat(), "note": note})

    # what a passed course's grade vouches for on a topic the bank can't check (state.trusted): never scheduled, so
    # drawn as known, before anything done in the app, with the grade behind it
    drawn = {r["id"] for r in rows}
    for tid, lvl in sorted(state.trusted.items()):
        for mod in kb().chain.get(tid, []):
            if mod.level <= min(lvl, req_levels.get(tid, 0)) and mod.module_id not in drawn and mod.module_id not in state.finished_at:
                grade = state.grade_of.get(tid, "a passed course")
                rows.append({"id": mod.module_id, "kind": "known", "topic_id": tid, "title": mod.title, "level": mod.level, "minutes": mod.minutes,
                             "first_day": today_iso, "last_day": today_iso, "done_at": "0001-01-01T00:00:00", "grade": grade,
                             "note": f"Not scheduled: {grade} vouches for level {lvl} of this topic, and there are no questions yet to check it"})

    # what a course of this term or a later one teaches before the goal's date (docs/roadmap/semester-and-roadmap.md): part of
    # the goal but not goal work, so drawn in its place, "in your course", with the course and the exams it is due before
    drawn = {r["id"] for r in rows}
    for mid, b in (plan.get("booked") or {}).items():
        mod = kb().modules.get(mid)
        if mod is None or mid in drawn:
            continue
        when = "this term" if b.get("placed") else f"in semester {b['semester']}"
        exams = "mid-sem" if b["half"] == "before" and not b.get("catch_up") else "end-sem"
        rows.append({"id": mid, "kind": "course", "topic_id": mod.topic_id, "title": mod.title, "level": mod.level, "minutes": b["minutes"],
                     "first_day": b["release"], "last_day": b["due"], "done_at": None, "course": b["course"],
                     "note": f"Taught in {b['course']} {when}: study it there, before the {exams} exams. It isn't goal work, so it's not counted twice."})

    rows = [r for r in rows if r["topic_id"] in kb().topics and kb().topics[r["topic_id"]].skill_id in variant.skills]
    def study(r: dict[str, Any]) -> tuple:  # the catalogue's order: what was done (or shown) at one moment, in study order
        mod = kb().modules.get(r["id"])
        return (kb().topics[r["topic_id"]].order, mod.order if mod else 0, r["id"])

    rows.sort(key=lambda r: (0, r["done_at"], r["kind"] == "known", *study(r)) if r["done_at"] else (1, position.get(r["id"], 10**6), r["first_day"] or "", r["id"]))
    current_set = False
    skills: dict[str, dict[str, Any]] = {}
    for i, r in enumerate(rows, 1):
        topic = kb().topics[r["topic_id"]]
        status_ = "done" if r["done_at"] else ("upcoming" if current_set else "current")
        current_set = current_set or status_ == "current"
        gs = variant.skills.get(topic.skill_id)
        sk = skills.setdefault(
            topic.skill_id,
            {
                "skill_id": topic.skill_id,
                "name": kb().skills.get(topic.skill_id, topic.skill_id),
                # only the goal's skills reach here (see above); the fallback is defensive
                "importance": gs.importance if gs else "COULD",
                "required_level": gs.required_level if gs else 1,
                "topics": {},
            },
        )
        tp = sk["topics"].setdefault(topic.topic_id, {"topic_id": topic.topic_id, "name": topic.name, "level": topic.level, "modules": []})
        tp["modules"].append(
            {
                "module_id": r["id"],
                "kind": r["kind"],
                "title": r["title"],
                "order": i,
                "status": status_,
                "level": r["level"],
                "minutes": r["minutes"],
                "first_day": r["first_day"],
                "last_day": r["last_day"],
                # where to learn it, the student's formats first (api/resources.py): to revise a known one too
                **({"resources": resources.for_module(r["id"], picks, avoid, resources.domain_of(s))} if r["kind"] in ("module", "known", "course") else {}),
                **({"course": r["course"]} if r.get("course") else {}),
                **({"grade": r["grade"]} if r.get("grade") else {}),
                **({"note": r["note"]} if r.get("note") else {}),
            }
        )
    out_skills = []
    for sk in sorted(skills.values(), key=lambda s: min(m["order"] for t in s["topics"].values() for m in t["modules"])):
        sk["topics"] = sorted(sk["topics"].values(), key=lambda t: min(m["order"] for m in t["modules"]))
        out_skills.append(sk)
    return {
        "version": cur["version"],
        "student_id": str(uid),
        "today": engine.today_for(db, uid).isoformat(),
        "hard_date": plan.get("hard_date"),
        "finish_date": plan["summary"].get("finish_date"),
        "fingerprint": f"{cur['version']}:{len(evs)}",
        # the topic the student chose to study first, while some of it is still to do
        "focus": (
            {"topic_id": plan["focus"]["topic_id"], "name": kb().topics[plan["focus"]["topic_id"]].name}
            if (plan.get("focus") or {}).get("topic_id") in kb().topics and not plan["focus"].get("done")
            else None
        ),
        "kind": "goal",
        "island_id": "goal",
        "label": variant.name,
        # the semester islands, drawn as their own maps (switch with the chips at the top)
        "islands": semester.islands(db, uid),
        "goal": {
            "goal_id": variant.variant_id,
            "name": variant.name,
            "description": f"Roadmap version {cur['version']}: {cur['reason']}",
            "variant": {"variant_id": variant.variant_id, "name": f"Roadmap v{cur['version']}", "description": cur["reason"], "skills": out_skills},
        },
    }


class BlockIn(BaseModel):
    block_id: str
    done: bool = True


@router.post("/plan/course-block")
def course_block(body: BlockIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    """Mark a semester self-study block done (or not). It is the student's own record and never touches grades."""
    try:
        semester.mark_block(db, user["id"], body.block_id, body.done)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return {"status": "recorded"}


@router.get("/practice/suggestions")
def practice_suggestions(user: CurrentStudent, db: Db, limit: int = 2) -> dict[str, Any]:
    """Optional practice on this term's course topics. Not scheduled: the student picks, or adds one to the plan."""
    if not engine.settings_row(db, user["id"])["include_semester"]:
        return {"enabled": False, "items": []}
    return {"enabled": True, "items": semester.suggestions(db, user["id"], limit=max(1, min(limit, 10)))}


# ---------------------------------------------------------------- the short check that completes a module

CHECK_QUESTIONS = 3


def _module_entry(plan: dict[str, Any], module_id: str) -> dict[str, Any] | None:
    """The roadmap entry that holds a module (an entry can group several modules)."""
    for d in plan["days"]:
        for e in d["entries"]:
            if e.get("module_id") == module_id or module_id in (e.get("modules") or []):
                return e
    return None


def verified(db: Db, uid: int) -> dict[str, Any]:
    row = db.execute("SELECT data->'verified' AS v FROM dashboard_state WHERE user_id = %s", (uid,)).fetchone()
    return (row and row["v"]) or {}


def complete_module(db: Db, uid: int, module_id: str, spent_minutes: float | None, correct: int, total: int) -> None:
    """A module's check is passed: finish it (with the others of its one-shot, when it is merged into one), with
    the activity's measured minutes, and remember the result for the dashboard. Used by the old short check and by
    a module's check (routes/checks.py)."""
    cur = engine.current_plan(db, uid)
    entry = _module_entry(cur["plan"], module_id) if cur else None
    done = _done_ids(db, uid)
    members = (entry.get("modules") or [entry["module_id"]]) if entry else [module_id]
    spent = clamp_minutes(spent_minutes)  # measured active minutes; planned minutes are not a measurement
    for mid in members:
        if mid in done:
            continue
        payload: dict[str, Any] = {"module_id": mid}
        if spent is not None:  # once: a merged one-shot's time goes on its first module
            payload["spent_minutes"], spent = spent, None
        planned = (cur or {}).get("plan", {}).get("modules", {}).get(mid) or {}
        if planned.get("form") == "one_shot":
            payload |= {"form": "one_shot", "base_minutes": planned.get("minutes")}
        engine.add_event(db, uid, "finished", payload, "student")
    record = {"correct": correct, "total": total, "at": engine.engine_now(db, uid)}
    db.execute(
        "INSERT INTO dashboard_state (user_id, data) VALUES (%s, jsonb_build_object('verified', jsonb_build_object(%s::text, %s::jsonb))) "
        "ON CONFLICT (user_id) DO UPDATE SET data = jsonb_set(dashboard_state.data, '{verified}', COALESCE(dashboard_state.data->'verified', '{}') || jsonb_build_object(%s::text, %s::jsonb))",
        (uid, module_id, Jsonb(record), module_id, Jsonb(record)),
    )


@router.get("/plan/check/{module_id}")
def check_questions(module_id: str, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Three questions on the module's topic: ones never met first (only those count as evidence), then ones
    answered wrong."""
    uid = user["id"]
    m = kb().modules.get(module_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown module")
    pool = bank.topic_questions(m.topic_id, "mcq")
    if not pool:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No check for this module: mark it complete yourself")
    seen = _attempted(db, uid)
    met = evidence.met(db, uid)
    pool.sort(key=lambda q: (q.id in met, bool(seen.get(q.id, {}).get("correct")), q.id))
    return {"module_id": module_id, "title": m.title, "topic": kb().topics[m.topic_id].name, "pass": _pass_mark(min(CHECK_QUESTIONS, len(pool))), "questions": [bank.public(q) for q in pool[:CHECK_QUESTIONS]]}


def _pass_mark(total: int) -> int:
    return -(-2 * total // 3)  # two thirds, rounded up: 2 of 3, 2 of 2, 1 of 1


class CheckAnswer(BaseModel):
    question_id: str
    option_id: str
    response_ms: int | None = Field(default=None, ge=0)  # from the question shown to this answer


class CheckIn(BaseModel):
    answers: list[CheckAnswer] = Field(min_length=1, max_length=CHECK_QUESTIONS)
    spent_minutes: float | None = Field(default=None, ge=0, le=24 * 60)  # active minutes on the activity, check included


@router.post("/plan/check/{module_id}")
def check_answer(module_id: str, body: CheckIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Grade the check. Passing completes this module (with the others of its one-shot, when it is merged
    into one) and nothing more: it never skips later modules by itself. Each answer is saved, and a first
    attempt at a question moves the topic's mastery estimate like any other counted answer."""
    uid = user["id"]
    m = kb().modules.get(module_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown module")
    pool = {q.id: q for q in bank.topic_questions(m.topic_id, "mcq")}
    answers = []
    for a in body.answers:
        q = pool.get(a.question_id)
        if q is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Not a question of this module's topic")
        graded = evidence.save_mcq(db, uid, q, a.option_id, "checkpoint", engine.engine_now(db, uid), a.response_ms)
        public = bank.public(q)
        answers.append({"question_id": q.id, "prompt": public["statement_md"] or q.title, "options": public["options"], "chosen": a.option_id, "answer": graded["correct_option_id"], "correct": graded["correct"], "why": graded["explanation"] or "", "counted": graded["counted"]})
    correct = sum(1 for a in answers if a["correct"])
    total = len(answers)
    passed = correct >= _pass_mark(total)
    _score_event(db, uid, m.topic_id, correct / total, "module check")
    if passed:
        complete_module(db, uid, module_id, body.spent_minutes, correct, total)
    return {"passed": passed, "correct": correct, "total": total, "pass": _pass_mark(total), "answers": answers}
