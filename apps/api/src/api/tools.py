"""The chat model's tools.

Read tools answer from the database and the engine. Write tools never change anything: they build the
candidate roadmap with the engine, check it with `verify`, and store a *proposal*. The student sees the exact
preview as a card and accepts or rejects it (handoff F-078). If the change cannot work, the proposal is marked
impossible with the engine's reason and the best valid alternative.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from typing import Any

from psycopg.types.json import Jsonb
from api.roadmap.kb import KBError

from api import bank, engine
from api.engine import Conn, kb
from api.mastery import mastery, required_levels

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _fn(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {"type": "object", "properties": properties, "required": required}}}


READ_TOOLS = [
    _fn("get_plan", "The current roadmap: status, finish date, hours, and the work in the next few days.", {"days": {"type": "integer", "minimum": 1, "maximum": 14}}, []),
    _fn(
        "get_mastery",
        "Mastery at three levels. Per goal skill: its status, the four skill rules (coverage, prerequisites, retention, hands-on), and its topics by state "
        "(mastered, provisional, learning, stuck, needs refresh, unknown) with the reason. Also whether the student is ready for the goal and what evidence is missing.",
        {},
        [],
    ),
    _fn("explain_module", "Why a module is in the roadmap: its class (MUST/SHOULD/COULD), weight, topic, prerequisites, and dates.", {"module_id": {"type": "string"}}, ["module_id"]),
    _fn("find_topic", "Find topic ids by name or keyword (e.g. 'sql joins', 'graphs'). Use before add_test.", {"query": {"type": "string"}}, ["query"]),
    _fn("list_goals", "The goals a roadmap can be built for, with their main skills.", {}, []),
    _fn("list_electives", "Elective slots in the student's programme that are not taken yet, and their options.", {}, []),
    _fn(
        "get_record",
        "The student's academic record from the institute: CGPA, SGPA and courses per semester, credits earned, backlogs. "
        "Read-only: only an admin can correct it.",
        {"semester": {"type": "integer", "description": "only this semester's courses; omit for the summary of every semester"}},
        [],
    ),
    _fn("get_term_courses", "Courses the student takes this term and next (core plus chosen electives, open slots), with credits and the credit check.", {}, []),
    _fn("get_course", "One course from the catalogue: credits, L-T-P hours, type, slots, and which skills and topics it teaches. Accepts a code or part of the name.", {"course": {"type": "string"}}, ["course"]),
    _fn("get_calendar", "The academic calendar around today: current term, teaching days left, mid-sem and end-sem exam dates, recess, upcoming holidays.", {}, []),
    _fn("get_progress", "What the student did recently: modules and tests finished, test scores, missed planned work, pace.", {"days": {"type": "integer", "minimum": 1, "maximum": 60}}, []),
    _fn(
        "cgpa_what_if",
        "Exact CGPA arithmetic: the SGPA needed over the next N credits to reach a target CGPA (default: next term's credits), "
        "or the CGPA that a given SGPA would give.",
        {"target_cgpa": {"type": "number"}, "sgpa": {"type": "number"}, "credits": {"type": "integer", "minimum": 1}},
        [],
    ),
]

WRITE_TOOLS = [
    _fn("change_goal", "Propose switching the goal. Builds a preview roadmap for the new goal.", {"variant_id": {"type": "string"}}, ["variant_id"]),
    _fn(
        "change_deadline",
        "Propose a new target date. mode 'compress' keeps the date by trimming optional work; 'full' keeps everything.",
        {"date": {"type": "string", "description": "YYYY-MM-DD"}, "mode": {"type": "string", "enum": ["full", "compress"]}},
        ["date"],
    ),
    _fn(
        "set_hours",
        "Propose new self-study hours per weekday. Give only the days that change.",
        {d: {"type": "number", "minimum": 0, "maximum": 16, "description": f"hours on {d}"} for d in DAYS},
        [],
    ),
    _fn(
        "add_break",
        "Propose a break: no study on these dates (exams elsewhere, travel, illness, festival).",
        {"from": {"type": "string", "description": "YYYY-MM-DD"}, "to": {"type": "string", "description": "YYYY-MM-DD"}, "reason": {"type": "string"}},
        ["from", "to"],
    ),
    _fn("remove_break", "Propose removing a break, by its start date.", {"from": {"type": "string"}}, ["from"]),
    _fn(
        "add_test",
        "Propose adding a practice test (an MCQ quiz) on a topic to the roadmap. Use find_topic first for the id.",
        {"topic_id": {"type": "string"}, "count": {"type": "integer", "minimum": 3, "maximum": 10}, "after_module": {"type": "string"}},
        ["topic_id"],
    ),
    _fn("remove_test", "Propose removing an added test, by its task id.", {"task_id": {"type": "string"}}, ["task_id"]),
    _fn("set_college_courses", "Propose including (true) or leaving out (false) this semester's college courses in the roadmap.", {"include": {"type": "boolean"}}, ["include"]),
    _fn("choose_elective", "Propose picking a course for an elective slot not taken yet (see list_electives).", {"slot_id": {"type": "string"}, "course_id": {"type": "string"}}, ["slot_id", "course_id"]),
    _fn(
        "claim_known",
        "The student says they already know a topic. Do not skip it: propose a short verification quiz placed first. "
        "Its answers count as evidence like any others: the topic is mastered only when the estimate reaches the bar with the last three answers correct.",
        {"topic_id": {"type": "string"}},
        ["topic_id"],
    ),
    _fn(
        "change_several",
        "Propose two or more changes TOGETHER as one preview card, for example include the college courses AND move the target date, "
        "or add a break AND raise the hours. Use this whenever the student asks for more than one change at once, or wants a change that "
        "was impossible on its own made to fit by another change (a later date, more hours). Each change is one of the other write tools "
        "with its arguments. Not for replan_missed.",
        {
            "changes": {
                "type": "array",
                "minItems": 2,
                "maxItems": 5,
                "items": {"type": "object", "properties": {"tool": {"type": "string"}, "args": {"type": "object"}}, "required": ["tool", "args"]},
            }
        },
        ["changes"],
    ),
    _fn("replan_missed", "Propose a replan after missed work: 'shift' keeps all work and moves the finish date, 'compress' keeps the date and trims optional work.", {"option": {"type": "string", "enum": ["shift", "compress"]}}, ["option"]),
]

WRITE_NAMES = {t["function"]["name"] for t in WRITE_TOOLS}


class ToolError(ValueError):
    pass


# ---------------------------------------------------------------- read tools


def _upcoming(plan: dict[str, Any], today: str, days: int) -> list[dict[str, Any]]:
    out = []
    for d in plan["days"]:
        if d["date"] >= today and len(out) < days:
            out.append({"date": d["date"], "kind": d["kind"], "work": [f"{e['kind']}: {e['title']} ({e['minutes']} min)" for e in d["entries"]]})
    return out


def get_plan(db: Conn, uid: int, days: int = 5) -> dict[str, Any]:
    cur = engine.current_plan(db, uid)
    if cur is None:
        return {"error": "no roadmap yet"}
    s = engine.settings_row(db, uid)
    return {
        "version": cur["version"],
        "last_change": cur["reason"],
        "today": engine.today_for(db, uid).isoformat(),
        "goal": kb().variants[cur["plan"]["variant_id"]].name,
        "summary": engine.plan_summary(cur["plan"]),
        "hours_per_weekday": {d: round(m / 60, 2) for d, m in zip(DAYS, s["weekday_minutes"])},
        "college_courses_included": s["include_semester"],
        "breaks": s["breaks"],
        "added_tests": s["extra_tasks"],
        "next_days": _upcoming(cur["plan"], engine.today_for(db, uid).isoformat(), days),
    }


def get_mastery(db: Conn, uid: int) -> dict[str, Any]:
    m = mastery(db, uid)

    def by_state(s: dict[str, Any], state: str) -> list[str]:
        return [t["name"] for t in s["topics"] if t["state"] == state]

    return {
        "goal": m["goal"]["name"],
        "overall_gap": m["gap"],
        "gap_band": m["gap_band"],
        "skills_without_evidence": m["unknown_skills"],
        "ready_for_goal": m["ready"]["ready"],
        "ready_checks": [{"check": c["label"], "result": "passed" if c["pass"] else "evidence missing" if c["pass"] is None else "not yet", "detail": c["detail"]} for c in m["ready"]["checks"]],
        "how_mastery_works": "Only a first attempt at a question counts. A topic is mastered at an estimate of 0.95 (0.98 for gateway topics) with the last three counted answers correct, "
        "then re-checked 7, 14 and 28 days later. A strong grade or a skill-check pass is provisional: only the topic's first module is skipped. "
        "A skill needs four rules: coverage (every topic mastered), prerequisites, retention (re-checks passed), transfer (hands-on tasks or a timed quiz).",
        # kept short (the reply is capped): a rule is listed only while it is not passed, a list only when it has something in it
        "skills": [
            {
                "skill": s["name"],
                "importance": s["importance"],
                "status": s["status"],
                "gap_band": s["gap_band"],
                "topics_mastered": f"{s['topics_mastered']}/{len(s['topics'])}",
                "modules_finished": f"{s['modules_finished']}/{s['modules_total']}",
                "rules_not_passed": {r["id"]: "evidence missing" if r["pass"] is None else r["detail"] for r in s["rules"] if not r["pass"]},
                **{
                    k: v
                    for k, v in {
                        "provisional_topics": by_state(s, "provisional"),
                        "weak_topics": [t["name"] for t in s["topics"] if t["weak"] or t["band"] == "LOW"],
                        "stuck_topics": [t["name"] for t in s["topics"] if t["state"] == "stuck"],
                        "recheck_due": by_state(s, "refresh"),
                    }.items()
                    if v
                },
            }
            for s in m["skills"]
        ],
    }


def explain_module(db: Conn, uid: int, module_id: str) -> dict[str, Any]:
    mod = kb().modules.get(module_id)
    if mod is None:
        raise ToolError(f"unknown module {module_id}")
    cur = engine.current_plan(db, uid)
    entry = (cur["plan"].get("modules", {}) if cur else {}).get(module_id)
    topic = kb().topics[mod.topic_id]
    return {
        "module": mod.title,
        "topic": topic.name,
        "skill": kb().skills.get(topic.skill_id),
        "level": mod.level,
        "minutes": mod.minutes,
        "in_roadmap": entry,
        "needs_first": [kb().modules[p].title for p in kb().prereqs.get(module_id, ())],
        "weights_meaning": "MUST >= 0.75, SHOULD 0.50-0.74, COULD < 0.50: how necessary the skill is for the goal",
    }


def find_topic(db: Conn, uid: int, query: str) -> list[dict[str, Any]]:
    words = [w for w in re.split(r"\W+", query.lower()) if len(w) > 1]
    variant = engine.settings_row(db, uid)["goal_variant_id"]
    req = required_levels(variant) if variant else {}
    scored = []
    for t in kb().topics.values():
        hay = f"{t.topic_id} {t.name} {kb().skills.get(t.skill_id, '')}".lower()
        score = sum(w in hay for w in words)
        if score:
            scored.append((-score, t.topic_id not in req, t.topic_id))
    return [
        {"topic_id": tid, "name": kb().topics[tid].name, "in_goal": tid in req, "quiz_questions": len(bank.topic_questions(tid, "mcq"))}
        for _, _, tid in sorted(scored)[:8]
    ]


def list_goals(db: Conn, uid: int) -> list[dict[str, Any]]:
    return [
        {"variant_id": v.variant_id, "name": v.name, "must_skills": [kb().skills.get(g.skill_id) for g in v.skills.values() if g.importance == "MUST"]}
        for v in kb().variants.values()
    ]


def list_electives(db: Conn, uid: int) -> list[dict[str, Any]]:
    prof = engine.academic_profile(db, uid) or {}
    taken = prof.get("electives", {})
    sem = int(prof.get("semester") or 1)
    out = []
    for c in kb().courses.values():
        if c.kind == "slot" and c.programme == prof.get("programme") and c.semester >= sem and c.course_id not in taken:
            opts = [o for o in kb().courses.values() if o.kind == "option" and c.course_id in o.slots]
            if not opts:
                continue  # open electives have no option list in the catalogue
            out.append({"slot_id": c.course_id, "slot": c.name, "semester": c.semester, "credits": c.credits, "options": [{"course_id": o.course_id, "name": o.name} for o in opts]})
    return out


# ---------------------------------------------------------------- academic read tools


def _record(db: Conn, uid: int) -> dict[str, Any]:
    from api.profiles import load_profile

    prof = load_profile(db, uid)
    if prof is None or prof.get("record") is None:
        raise ToolError("no academic record on file yet")
    return prof


def get_record(db: Conn, uid: int, semester: int | None = None) -> dict[str, Any]:
    prof = _record(db, uid)
    rec = prof["record"]
    p = prof["profile"]
    sems = rec["semesters"]
    if semester is not None:
        match = [x for x in sems if x["semester"] == semester]
        if not match:
            raise ToolError(f"no semester {semester} in the record")
        x = match[0]
        return {
            "semester": x["semester"],
            "sgpa": x["sgpa"],
            "credits_registered": x["credits"],
            "courses": [
                {"code": c["course_id"], "name": c["name"], "credits": c["credits"], "grade": c["grade"], "status": c["status"], "attempt": c["attempt"],
                 **({"elective_slot": c["slot_name"]} if c["slot_name"] else {})}
                for c in x["courses"]
            ],
        }
    return {
        "programme": p["programme"]["name"],
        "roll_no": p["roll_no"],
        "batch": p["admission_year"],
        "current_semester": p["current_semester"],
        "year_of_study": rec["year"],
        "semesters_behind_batch": rec["semesters_behind"],
        "honours": p["honours"],
        "cgpa": rec["cgpa"],
        "credits_earned": rec["credits_earned"],
        "active_backlogs": rec["active_backlogs"],
        "cleared_backlogs": [b for b in rec["total_backlogs"] if b not in rec["active_backlogs"]],
        "ungraded_lines": rec["ungraded"],
        "sgpa_by_semester": [{"semester": x["semester"], "sgpa": x["sgpa"], "credits": x["credits"]} for x in sems if x["sgpa"] is not None or x["credits"]],
        "note": "Grades and CGPA come from the institute record. Ask an admin to correct anything wrong.",
    }


def _term_label(term_id: str, sem: int | None) -> str:
    return f"{term_id} (semester {sem})" if sem else term_id


def _course_type(cid: str, name: str) -> str:
    """core, elective (a chosen option), open elective slot (not chosen yet), honours, ..."""
    c = kb().courses.get(cid)
    if c is None or "not chosen" in name:
        return "elective slot, not chosen yet"
    if c.kind == "option":
        slots = sorted({kb().courses[x].name for x in c.slots if x in kb().courses})
        return f"elective (fills {', '.join(slots)})" if slots else "elective"
    return {"core": "core", "honours": "honours project", "conditional": "conditional", "activity": "activity", "summer": "summer term"}.get(c.kind, c.kind)


def get_term_courses(db: Conn, uid: int) -> dict[str, Any]:
    from api.roadmap.daycap import term_for
    from api.roadmap.enrol import credit_checks, enrolment, semester_by_term

    prof = engine.engine_profile(db, uid) if engine.settings_row(db, uid)["goal_variant_id"] else engine.academic_profile(db, uid)
    if prof is None:
        raise ToolError("no academic record on file yet")
    today = engine.today_for(db, uid)
    terms = enrolment(kb(), prof, today)
    sems = semester_by_term(kb(), prof, today)
    now = term_for(kb(), today)
    upcoming = [t for t in kb().terms if t.end >= today][:2]
    checks = {c["term_id"]: c for c in credit_checks(kb(), prof, today)}
    out = []
    for t in upcoming:
        courses = terms.get(t.term_id) or []
        out.append(
            {
                "term": _term_label(t.term_id, sems.get(t.term_id)),
                "current": now is not None and now.term_id == t.term_id,
                "teaching": f"{t.teaching_start.isoformat()} to {t.teaching_end.isoformat()}",
                "credits": sum(c for _, _, c in courses),
                "credit_check": checks.get(t.term_id, {}).get("status"),
                "courses": [{"code": cid or None, "name": name, "credits": cr, "type": _course_type(cid, name)} for cid, name, cr in courses],
            }
        )
    return {"today": today.isoformat(), "terms": out, "college_courses_in_roadmap": engine.settings_row(db, uid)["include_semester"]}


def get_course(db: Conn, uid: int, course: str) -> dict[str, Any]:
    q = course.strip().lower()
    cats = kb().courses
    hit = cats.get(course.strip().upper()) or next((c for c in cats.values() if q == c.course_id.lower()), None)
    if hit is None:
        matches = [c for c in cats.values() if q in c.name.lower()]
        if not matches:
            raise ToolError(f"no course matches {course!r}")
        if len(matches) > 1:
            return {"matches": [{"code": c.course_id, "name": c.name, "semester": c.semester} for c in matches[:10]], "note": "several match; ask which one"}
        hit = matches[0]
    variant = engine.settings_row(db, uid)["goal_variant_id"]
    goal_skills = set(kb().variants[variant].skills) if variant else set()
    covers = kb().course_topics.get(hit.course_id, {})
    options = [{"code": o.course_id, "name": o.name} for o in cats.values() if o.kind == "option" and hit.course_id in o.slots]
    return {
        "code": hit.course_id,
        "name": hit.name,
        "semester": hit.semester,
        "credits": hit.credits,
        "lecture_tutorial_practical": hit.ltp or None,
        "type": hit.kind,
        **({"fills_slots": list(hit.slots)} if hit.slots else {}),
        **({"options": options} if options else {}),
        "teaches": [
            {"topic": kb().topics[t].name, "skill": kb().skills.get(kb().topics[t].skill_id), "up_to_level": lvl, "in_your_goal": kb().topics[t].skill_id in goal_skills}
            for t, lvl in sorted(covers.items())
            if t in kb().topics
        ],
        "note": None if covers else "No topic mapping recorded for this course yet, so it does not count toward goal skills.",
    }


def get_calendar(db: Conn, uid: int) -> dict[str, Any]:
    from api.roadmap.daycap import term_for

    today = engine.today_for(db, uid)
    term = term_for(kb(), today)
    nxt = [t for t in kb().terms if t.teaching_start > today]

    def term_view(t) -> dict[str, Any]:
        return {
            "term": t.term_id,
            "teaching": f"{t.teaching_start.isoformat()} to {t.teaching_end.isoformat()}",
            "midsem_exams": f"{t.midsem[0].isoformat()} to {t.midsem[1].isoformat()}",
            "endsem_exams": f"{t.endsem[0].isoformat()} to {t.endsem[1].isoformat()}",
            "recess": [f"{a.isoformat()} to {b.isoformat()}" for a, b in t.recess],
        }

    events = []
    if term:
        for name, (a, b) in (("mid-sem exams", term.midsem), ("end-sem exams", term.endsem)):
            if b >= today:
                events.append({"what": name, "from": a.isoformat(), "to": b.isoformat(), "days_away": max(0, (a - today).days)})
        for a, b in term.recess:
            if b >= today:
                events.append({"what": "recess", "from": a.isoformat(), "to": b.isoformat(), "days_away": max(0, (a - today).days)})
    holidays = sorted(h for h in kb().holidays if h >= today)[:6]
    teaching_left = None
    if term and term.teaching_end >= today:
        d, n = today, 0
        while d <= term.teaching_end:
            if d.weekday() < 5 and d not in kb().holidays and d not in term.no_class_days and not any(a <= d <= b for a, b in term.recess):
                n += 1
            d = date.fromordinal(d.toordinal() + 1)
        teaching_left = n
    return {
        "today": today.isoformat(),
        "current_term": term_view(term) if term else None,
        "teaching_days_left": teaching_left,
        "coming_up": sorted(events, key=lambda e: e["from"]),
        "next_holidays": [h.isoformat() for h in holidays],
        "next_term": term_view(nxt[0]) if nxt else None,
        "note": "Dates come from the institute calendar on file (2025-26).",
    }


def get_progress(db: Conn, uid: int, days: int = 7) -> dict[str, Any]:
    from datetime import timedelta

    from api.roadmap.state import build_state

    today = engine.today_for(db, uid)
    since = (today - timedelta(days=days)).isoformat()
    evs = engine.events(db, uid)
    recent = [e for e in evs if e["at"][:10] >= since]
    finished = []
    for e in recent:
        if e["type"] != "finished":
            continue
        mid = e.get("module_id")
        title = kb().modules[mid].title if mid in kb().modules else e.get("task_id") or e.get("unit_id")
        finished.append({"date": e["at"][:10], "what": title, "minutes": e.get("spent_minutes")})
    # one row per sitting (a quiz, a check, a practical): the engine reads the answers, these are the history
    sittings = db.execute("SELECT payload, at FROM learner_events WHERE user_id = %s AND type = 'score' AND at >= %s ORDER BY id", (uid, since)).fetchall()
    scores = [
        {"date": r["at"].date().isoformat(), "topic": kb().topics[r["payload"]["topic_id"]].name if r["payload"]["topic_id"] in kb().topics else r["payload"]["topic_id"], "score": r["payload"]["score"], "from": r["payload"].get("source")}
        for r in sittings
    ]
    cur = engine.current_plan(db, uid)
    missed = []
    if cur:
        done = {e.get("module_id") or e.get("task_id") for e in evs if e["type"] == "finished"}
        for d in cur["plan"]["days"]:
            if d["date"] >= today.isoformat():
                break
            for en in d["entries"]:
                ident = en.get("module_id") or en.get("task_id")
                if en["kind"] != "semester" and ident and ident not in done:
                    missed.append({"planned_for": d["date"], "what": en["title"]})
    prof = engine.engine_profile(db, uid)
    st = build_state(kb(), prof, evs)
    runs = db.execute(
        "SELECT count(*) AS n FROM attempts WHERE user_id = %s AND created_at > now() - make_interval(days => %s)", (uid, days)
    ).fetchone()["n"]
    return {
        "window": f"{since} to {today.isoformat()}",
        "finished": finished,
        "minutes_logged": sum(f["minutes"] or 0 for f in finished),
        "test_scores": scores,
        "answers_and_runs_in_window": runs,
        "missed_planned_work": missed[:15],
        "missed_count": len(missed),
        "pace": {"ratio": st.pace / 1000, "meaning": "time taken vs planned. Time spent is not measured yet, so this stays 1.0"},
    }


def _cgpa_totals(db: Conn, uid: int) -> tuple[float, int]:
    """Grade points and credits behind the CGPA, by the same rules as the record."""
    from api.profiles import _COURSE_ROWS, grade_scale
    from api.record import _counts, _outcomes

    rows = db.execute(_COURSE_ROWS + " WHERE sc.student_id = %s", (uid,)).fetchall()
    scale = grade_scale(db)
    points = credits = 0
    for final, _ in _outcomes(rows):
        value = scale[final["grade"]]["points"]
        if value is not None and _counts(final["kind"]):
            points += value * final["credits"]
            credits += final["credits"]
    return points, credits


def cgpa_what_if(db: Conn, uid: int, target_cgpa: float | None = None, sgpa: float | None = None, credits: int | None = None) -> dict[str, Any]:
    if (target_cgpa is None) == (sgpa is None):
        raise ToolError("give exactly one of target_cgpa or sgpa")
    points, done = _cgpa_totals(db, uid)
    if done == 0:
        raise ToolError("no graded credits yet, so CGPA is not defined")
    cgpa = points / done
    if credits is None:
        upcoming = get_term_courses(db, uid)["terms"]
        nxt = next((t for t in upcoming if not t["current"]), upcoming[0] if upcoming else None)
        credits = nxt["credits"] if nxt and nxt["credits"] else 60
        basis = f"next term's {credits} registered credits" if nxt and nxt["credits"] else "an assumed 60 credits"
    else:
        basis = f"{credits} credits"
    top = max((g["points"] for g in grade_scale_rows(db) if g["points"] is not None), default=10)
    if sgpa is not None:
        new = (points + sgpa * credits) / (done + credits)
        return {"current_cgpa": round(cgpa, 2), "graded_credits": done, "sgpa": sgpa, "over": basis, "resulting_cgpa": round(new, 2)}
    need = (target_cgpa * (done + credits) - points) / credits
    out = {"current_cgpa": round(cgpa, 2), "graded_credits": done, "target_cgpa": target_cgpa, "over": basis, "sgpa_needed": round(need, 2)}
    if need > top:
        out["note"] = f"Not reachable in one term: it would need an SGPA above the maximum of {top}."
        # the same target spread over more terms of the same size
        for terms in range(2, 9):
            spread = (target_cgpa * (done + credits * terms) - points) / (credits * terms)
            if spread <= top:
                out["spread_over_terms"] = {"terms": terms, "sgpa_needed_each_term": round(spread, 2)}
                break
        else:
            out["spread_over_terms"] = None
    elif need <= 0:
        out["note"] = "Already above the target."
    return out


def grade_scale_rows(db: Conn) -> list[dict[str, Any]]:
    return db.execute("SELECT grade, points FROM grade_scale").fetchall()


READERS = {
    "get_plan": get_plan,
    "get_mastery": get_mastery,
    "explain_module": explain_module,
    "find_topic": find_topic,
    "list_goals": list_goals,
    "list_electives": list_electives,
    "get_record": get_record,
    "get_term_courses": get_term_courses,
    "get_course": get_course,
    "get_calendar": get_calendar,
    "get_progress": get_progress,
    "cgpa_what_if": cgpa_what_if,
}


# ---------------------------------------------------------------- write tools -> proposals


def _date(value: str, what: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ToolError(f"{what} must be YYYY-MM-DD, got {value!r}") from None


def overrides_for(db: Conn, uid: int, name: str, args: dict[str, Any], earlier: dict[str, Any] | None = None) -> tuple[dict[str, Any], str, list[dict] | None]:
    """The settings this change would write, a one-line description, and (for replans) a ready plan.
    `earlier` holds the settings written by changes that come before this one in the same preview."""
    if name == "change_several":
        changes = args.get("changes") or []
        if len(changes) < 2:
            raise ToolError("change_several needs two or more changes; for one change call its own tool")
        merged: dict[str, Any] = {}
        labels = []
        for c in changes:
            tool = c.get("tool")
            if tool not in WRITE_NAMES or tool in ("change_several", "replan_missed"):
                raise ToolError(f"{tool!r} cannot be part of change_several")
            ov, label, _ = overrides_for(db, uid, tool, c.get("args") or {}, merged)
            merged.update(ov)
            labels.append(label)
        return merged, " + ".join(labels), None
    s = {**engine.settings_row(db, uid), **(earlier or {})}
    today = engine.today_for(db, uid)
    if name == "change_goal":
        v = args.get("variant_id")
        if v not in kb().variants:
            raise ToolError(f"unknown goal {v!r}; call list_goals")
        if v == s["goal_variant_id"]:
            raise ToolError("that is already the goal")
        return {"goal_variant_id": v}, f"Switch goal to {kb().variants[v].name}", None
    if name == "change_deadline":
        d = _date(args.get("date"), "date")
        if d <= today:
            raise ToolError("the date must be after today")
        mode = args.get("mode") or s["mode"]
        return {"hard_date": d.isoformat(), "mode": mode}, f"Target date {d.isoformat()} ({'trim optional work to fit' if mode == 'compress' else 'keep all work'})", None
    if name == "set_hours":
        mins = list(s["weekday_minutes"])
        changed = []
        for i, d in enumerate(DAYS):
            if args.get(d) is not None:
                h = float(args[d])
                if not 0 <= h <= 16:
                    raise ToolError("hours must be between 0 and 16")
                mins[i] = int(round(h * 60 / 5) * 5)
                changed.append(f"{d.title()} {h:g}h")
        if not changed:
            raise ToolError("give at least one day")
        return {"weekday_minutes": mins}, "Study hours: " + ", ".join(changed), None
    if name == "add_break":
        a, b = _date(args.get("from"), "from"), _date(args.get("to"), "to")
        if b < a:
            raise ToolError("'to' is before 'from'")
        if b < today:
            raise ToolError("that break is already over")
        brk = {"from": a.isoformat(), "to": b.isoformat()}
        if args.get("reason"):
            brk["reason"] = str(args["reason"])[:80]
        return {"breaks": [*s["breaks"], brk]}, f"Break {a.isoformat()} to {b.isoformat()}" + (f" ({brk.get('reason')})" if brk.get("reason") else ""), None
    if name == "remove_break":
        keep = [x for x in s["breaks"] if x["from"] != args.get("from")]
        if len(keep) == len(s["breaks"]):
            raise ToolError("no break starts on that date")
        return {"breaks": keep}, f"Remove the break starting {args.get('from')}", None
    if name in ("add_test", "claim_known"):
        tid = args.get("topic_id")
        if tid not in kb().topics:
            raise ToolError(f"unknown topic {tid!r}; call find_topic")
        n_q = len(bank.topic_questions(tid, "mcq"))
        if n_q < 3:
            raise ToolError("the question bank has no quiz for that topic yet")
        count = 3 if name == "claim_known" else int(args.get("count") or 5)
        count = max(3, min(10, count, n_q))
        existing = {t["id"] for t in s["extra_tasks"]}
        i = 1
        while f"test-{tid}-{i}" in existing:
            i += 1
        task = {
            "id": f"test-{tid}-{i}",
            "topic_id": tid,
            "title": ("Check what you know: " if name == "claim_known" else "Test: ") + kb().topics[tid].name + f" ({count} questions)",
            "minutes": max(10, count * 3),
            "count": count,
        }
        if args.get("after_module"):
            if args["after_module"] not in kb().modules:
                raise ToolError("unknown after_module")
            task["after_module"] = args["after_module"]
        elif name == "claim_known":
            before = _module_before_topic(db, uid, tid)
            if before:
                task["after_module"] = before
        label = f"Verification quiz on {kb().topics[tid].name}, before its modules" if name == "claim_known" else f"Add a {count}-question test on {kb().topics[tid].name}"
        return {"extra_tasks": [*s["extra_tasks"], task]}, label, None
    if name == "remove_test":
        keep = [t for t in s["extra_tasks"] if t["id"] != args.get("task_id")]
        if len(keep) == len(s["extra_tasks"]):
            raise ToolError("no added test has that id")
        return {"extra_tasks": keep}, f"Remove test {args.get('task_id')}", None
    if name == "set_college_courses":
        inc = bool(args.get("include"))
        if inc == s["include_semester"]:
            raise ToolError("that is already the setting")
        return {"include_semester": inc}, "Include college courses in the roadmap" if inc else "Leave college courses out of the roadmap", None
    if name == "choose_elective":
        slot, course = args.get("slot_id"), args.get("course_id")
        options = {e["slot_id"]: e for e in list_electives(db, uid)}
        if slot not in options:
            raise ToolError("not an open elective slot; call list_electives")
        if course not in {o["course_id"] for o in options[slot]["options"]}:
            raise ToolError("not an option for that slot")
        picks = {**(s["elective_choices"] or {}), slot: course}
        return {"elective_choices": picks}, f"Choose {kb().courses[course].name} ({course}) for {options[slot]['slot']}", None
    if name == "replan_missed":
        opt = args.get("option")
        opts = engine.replan_options(db, uid)
        if opts is None:
            raise ToolError("no roadmap yet")
        choice = opts.get(opt)
        if choice is None:
            raise ToolError("option must be shift or compress")
        if not choice["offered"]:
            raise ToolError(f"{opt} is not possible: {choice['why_not']}. Other options: {opts.get('other_options')}")
        ov = {"mode": "compress"} if opt == "compress" else {}
        return ov, ("Replan: move everything later" if opt == "shift" else "Replan: keep the finish date, trim optional work"), [choice["plan"]]
    raise ToolError(f"unknown tool {name}")


def _module_before_topic(db: Conn, uid: int, topic_id: str) -> str | None:
    """The goal module placed just before the topic's first module, so a check quiz comes first."""
    cur = engine.current_plan(db, uid)
    if cur is None:
        return None
    prev = None
    for d in cur["plan"]["days"]:
        for e in d["entries"]:
            mid = e.get("module_id")
            if mid is None or e["kind"] == "semester":
                continue
            if kb().modules[mid].topic_id == topic_id:
                return prev
            prev = mid
    return None


def _hash(base_version: int, change: dict[str, Any], fingerprint: str) -> str:
    return hashlib.sha256(json.dumps([base_version, change, fingerprint], sort_keys=True, default=str).encode()).hexdigest()


def propose(db: Conn, uid: int, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Build and store a proposal. Returns what the model should tell the student."""
    cur = engine.current_plan(db, uid)
    if cur is None:
        raise ToolError("no roadmap yet: the student has to finish onboarding")
    overrides, label, ready = overrides_for(db, uid, name, args)
    try:
        plan = ready[0] if ready else engine.build(db, uid, overrides=overrides)
    except (KBError, ValueError, LookupError) as exc:
        raise ToolError(str(exc)) from None
    problems = engine.check(db, uid, plan, overrides)
    status = "pending"
    alternatives = None
    note = None
    if plan["status"] != "fits":
        status = "impossible"
        note = f"With this change the goal no longer fits before {plan['hard_date']}: short by {round(plan['summary']['shortfall_minutes'] / 60, 1)} h."
        alternatives = {"fit_options": engine.fit_choices(db, uid, overrides)}
        if (overrides.get("mode") or engine.settings_row(db, uid)["mode"]) == "full":
            comp = engine.build(db, uid, overrides={**overrides, "mode": "compress"})
            alternatives["compress"] = {**engine.plan_summary(comp), "dropped": sum(c["action"] == "dropped" for c in comp["cuts"]), "shortened": sum(c["action"] == "shortened" for c in comp["cuts"]), "note": comp.get("note")}
    if problems:
        status = "impossible"
        note = "The engine's checker rejected the result: " + "; ".join(problems[:3])
    changes = plan.get("changes", [])
    preview = engine.to_json(
        {
            "label": label,
            "before": engine.plan_summary(cur["plan"]),
            "after": engine.plan_summary(plan),
            "changes": [c for c in changes if c["change"] != "moved"][:25],
            "moved": sum(c["change"] == "moved" for c in changes),
            "note": note,
            "alternatives": alternatives,
            "plan": plan if status == "pending" else None,
        }
    )
    change = {"tool": name, "args": args, "overrides": overrides}
    h = _hash(cur["version"], change, plan.get("fingerprint", ""))
    row = db.execute(
        "INSERT INTO proposals (user_id, base_plan_version, change, preview, hash, status) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (uid, cur["version"], Jsonb(change), Jsonb(preview), h, status),
    ).fetchone()
    out = {k: v for k, v in preview.items() if k not in ("plan", "changes")}
    out["proposal_id"] = row["id"]
    out["status"] = status
    out["changes_count"] = len(changes)
    out["this_card_contains_only"] = label
    out["instruction"] = (
        "A preview card is shown to the student. Tell them briefly what would change and ask them to accept or reject it on the card. Do not say it is done. "
        "The card contains ONLY what this_card_contains_only says: do not say it includes anything else."
        if status == "pending"
        else "Not possible as asked. Explain why in one or two sentences and offer the alternatives. No card can be accepted."
    )
    return out


def public_proposal(row: dict[str, Any]) -> dict[str, Any]:
    p = dict(row["preview"])
    p.pop("plan", None)
    return engine.to_json({"id": row["id"], "status": row["status"], "created_at": row["created_at"], "base_plan_version": row["base_plan_version"], **p})


def decide(db: Conn, uid: int, proposal_id: int, accept: bool) -> dict[str, Any]:
    engine.lock_student(db, uid)
    row = db.execute("SELECT * FROM proposals WHERE id = %s AND user_id = %s FOR UPDATE", (proposal_id, uid)).fetchone()
    if row is None:
        raise LookupError("no such proposal")
    if row["status"] != "pending":
        raise ToolError(f"this proposal is {row['status']}")
    if not accept:
        db.execute("UPDATE proposals SET status = 'rejected', decided_at = now() WHERE id = %s", (proposal_id,))
        return {"status": "rejected"}
    cur = engine.current_plan(db, uid)
    plan = row["preview"].get("plan")
    if cur is None or cur["version"] != row["base_plan_version"] or plan is None:
        db.execute("UPDATE proposals SET status = 'stale', decided_at = now() WHERE id = %s", (proposal_id,))
        raise ToolError("the roadmap changed since this preview; ask again for a fresh one")
    if _hash(row["base_plan_version"], row["change"], plan.get("fingerprint", "")) != row["hash"]:
        raise ToolError("the preview does not match what was proposed")
    overrides = row["change"]["overrides"]
    if engine.check(db, uid, plan, overrides):  # the rules may have changed (an admin edit, new events)
        db.execute("UPDATE proposals SET status = 'stale', decided_at = now() WHERE id = %s", (proposal_id,))
        raise ToolError("this preview no longer passes the checks; ask again for a fresh one")
    if overrides:
        engine.update_settings(db, uid, **overrides)
    version = engine.save_plan(db, uid, plan, row["preview"]["label"])
    db.execute("UPDATE proposals SET status = 'accepted', decided_at = now() WHERE id = %s", (proposal_id,))
    return {"status": "accepted", "version": version, "summary": engine.plan_summary(plan)}
