"""The chat model's tools.

Read tools answer from the database and the engine. Write tools never change anything: they build the
candidate roadmap with the engine, check it with `verify`, and store a *proposal*. The student sees the exact
preview as a card and accepts or rejects it (handoff F-078). If the change cannot work, the proposal is marked
impossible with the engine's reason and the best valid alternative.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from datetime import date, datetime, timezone
from typing import Any

from psycopg.types.json import Jsonb
from api.roadmap.kb import KBError

from api import bank, engine, fit
from api.hours import week_problem
from api.engine import Conn, kb
from api.mastery import mastery, required_levels

log = logging.getLogger(__name__)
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
    _fn("list_goals", "The goals a roadmap can be built for: per domain its career goals (for example Data scientist) and Just the basics, with hours and main skills.", {}, []),
    _fn(
        "list_tracks",
        "The student's domain (for example Software engineering), their career goal (for example Data scientist, with why each of its "
        "topics is there) and the tracks they can add on top: which are in the roadmap and at what depth (Basics, Working, Full), how "
        "much of each the goal already covers, the hours each depth adds or removing it would take out, the domain's other goals, and "
        "single topics added or taken out. Use before add_track, remove_track, add_topic, remove_topic or change_goal.",
        {},
        [],
    ),
    _fn(
        "find_resources",
        "Where the student can learn a module or topic: books, courses, videos, problems, with links, their own formats first. "
        "ref = a module id, a topic id, or words from its name; leave it empty for the module they are on now. "
        "The full list appears as a card under your reply. Use it for 'where can I learn X', 'any videos for this', 'a better resource'.",
        {"ref": {"type": "string"}},
        [],
    ),
    _fn("list_electives", "Elective slots in the student's programme that are not taken yet, and their options.", {}, []),
    _fn(
        "compare_goals",
        "For a goal conversation: every goal's gap (0 = ready, LARGE >= 0.5) computed from the student's SAME evidence, "
        "with its largest gaps, the skills it shares with the current goal, and the later date that would make the current goal fit. "
        "Show the student both the alternatives and 'keep this goal, later date'; never recommend switching on their behalf.",
        {},
        [],
    ),
    _fn(
        "get_guidance",
        "A goal we GUIDE but do not track (UPSC civil services, a startup, MS abroad / PhD, MBA / CAT): what can and cannot be "
        "verified, the few areas with real evidence, related courses with whether the student can still take them, dated "
        "milestones with their sources, and starting links. goal = an id from list_goals (kind 'guidance') or words from its "
        "name; empty = the student's own guided goal. Call it before saying anything about such a goal.",
        {"goal": {"type": "string"}},
        [],
    ),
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
    _fn(
        "change_goal",
        "Propose switching the goal (a variant_id from list_goals). Builds a preview roadmap for the new goal. Within the same domain the "
        "tracks added on top, and topics added or taken out, are kept.",
        {"variant_id": {"type": "string"}},
        ["variant_id"],
    ),
    _fn(
        "change_deadline",
        "Propose a new target date. mode 'compress' keeps the date by trimming optional work; 'full' keeps everything.",
        {"date": {"type": "string", "description": "YYYY-MM-DD"}, "mode": {"type": "string", "enum": ["full", "compress"]}},
        ["date"],
    ),
    _fn(
        "set_hours",
        "Propose new self-study hours per weekday. Give only the days that change.",
        {d: {"type": "number", "minimum": 0, "maximum": 8, "description": f"hours on {d}"} for d in DAYS},
        [],
    ),
    _fn(
        "add_break",
        "Propose a break: no roadmap tasks on these dates. kind 'exam' for the student's own exam or test outside the "
        "institute calendar (a class test, GATE, an entrance exam): with the exam pause on, tasks also stop the days "
        "before and come back gradually after. kind 'break' (default) for a vacation, travel, illness or a festival: "
        "tasks come back gradually after a break of 3 days or more. The institute's mid-sem and end-sem exams are "
        "paused already; don't add them.",
        {
            "from": {"type": "string", "description": "YYYY-MM-DD"},
            "to": {"type": "string", "description": "YYYY-MM-DD"},
            "kind": {"type": "string", "enum": ["break", "exam"]},
            "reason": {"type": "string"},
        },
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
    _fn(
        "add_track",
        "Propose adding a track of the student's domain on top of their goal (for example Backend), at a depth: basics (its first "
        "topics), working (a tier more) or full (default). What it needs first comes with it; topics already planned are not "
        "repeated. It is learned after the goal and the tracks already added, and when time is short it is trimmed before the "
        "goal's own topics. On a track already added, it changes the depth ('go deeper in NLP'). See list_tracks for the hours.",
        {"track_id": {"type": "string"}, "depth": {"type": "string", "enum": ["basics", "working", "full"]}},
        ["track_id"],
    ),
    _fn("remove_track", "Propose taking a track out of the roadmap. Finished work stays finished. The base track can't be removed.", {"track_id": {"type": "string"}}, ["track_id"]),
    _fn(
        "add_topic",
        "Propose adding one topic of the student's domain (use find_topic for the id), with what it needs first. For a whole area use add_track.",
        {"topic_id": {"type": "string"}},
        ["topic_id"],
    ),
    _fn(
        "remove_topic",
        "Propose taking one topic out of the roadmap. Refused when another planned topic needs it first; the reason names it.",
        {"topic_id": {"type": "string"}},
        ["topic_id"],
    ),
    _fn(
        "focus_topic",
        "Propose studying one topic NOW ('I just want to study graphs'): it and what it needs first move to the front of the "
        "roadmap, the rest keeps its order behind it, and trimming to keep a date never cuts it. It ends on its own when the "
        "topic is done. A topic not in a domain goal yet is added on the same card. An empty topic_id stops the focus. "
        "Use this, not add_topic, when they want to study something first.",
        {"topic_id": {"type": "string", "description": "the topic's id (find_topic), or empty to stop the focus"}},
        ["topic_id"],
    ),
    _fn(
        "move_course_module",
        "Propose studying one of a college course's modules (Today lists them as 'Course · Module') in the other half of its term: "
        "'before' or 'after' the mid-sem. The term's courses keep running side by side; the module is due the day before that "
        "half's exams. Moving it back to where the roadmap first put it undoes an earlier move.",
        {"module_id": {"type": "string"}, "half": {"type": "string", "enum": ["before", "after"]}},
        ["module_id", "half"],
    ),
    _fn("replan_missed", "Propose a replan after missed work: 'shift' keeps all work and moves the finish date, 'compress' keeps the date and trims optional work.", {"option": {"type": "string", "enum": ["shift", "compress"]}}, ["option"]),
    _fn(
        "set_goals",
        "Propose the student's OTHER goals besides the primary one, best first (several goals at once). Each gets a share of the weekly "
        "goal time (default 0.3, 0.2, 0.1 by rank; together at most 0.8, so the primary keeps 20%) and its own date (default: the "
        "primary's). Skills two goals share are planned once. An empty list removes the other goals. To change the primary use change_goal.",
        {
            "goals": {
                "type": "array",
                "maxItems": 3,
                "items": {
                    "type": "object",
                    "properties": {"variant_id": {"type": "string"}, "hard_date": {"type": "string", "description": "YYYY-MM-DD"}, "share": {"type": "number", "minimum": 0.05, "maximum": 0.8}},
                    "required": ["variant_id"],
                },
            }
        },
        ["goals"],
    ),
]

WRITE_NAMES = {t["function"]["name"] for t in WRITE_TOOLS}


class ToolError(ValueError):
    pass


class Stale(ToolError):
    """The preview no longer applies: the roadmap moved on since it was made, or it no longer passes the checks."""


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
        "exam_pause": {**(s.get("exam_pause") or {}), "note": "Set in Profile: no roadmap tasks `before` days ahead of an exam and during it, none for `rest` days after, then back gradually over `ramp` days."},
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


def list_tracks(db: Conn, uid: int) -> dict[str, Any]:
    from api import domain_goal

    out = domain_goal.summary(engine.settings_row(db, uid)["goal_variant_id"])
    return out or {"note": "The student's goal is not a domain goal, so it has no tracks."}


def _next_module(db: Conn, uid: int) -> str | None:
    """The first roadmap module planned for today or later: the one the student is on."""
    cur = engine.current_plan(db, uid)
    if cur is None:
        return None
    today = engine.today_for(db, uid).isoformat()
    for d in cur["plan"]["days"]:
        if d["date"] >= today:
            for e in d["entries"]:
                if e.get("module_id") in kb().modules:
                    return e["module_id"]
    return None


def find_resources(db: Conn, uid: int, ref: str = "") -> dict[str, Any]:
    """Where to learn a module or topic: every resource, the student's formats first (api/resources.py).
    `ref` is a module id, a topic id, or words from a module or topic name; empty means the module the student is on.
    The chat shows the full list as a card; this returns the top few for the reply."""
    from api import resources

    s = engine.settings_row(db, uid)
    picks = s.get("learning_formats") or []
    avoid = (s.get("preference_notes") or {}).get("avoid") or []
    ref = (ref or "").strip()
    k = kb()
    module_id = topic_id = None
    if not ref:
        module_id = _next_module(db, uid)
        if module_id is None:
            raise ToolError("the student has no module planned; ask which topic they mean")
    elif ref in k.modules:
        module_id = ref
    elif ref in k.topics:
        topic_id = ref
    else:
        words = [w for w in re.split(r"\W+", ref.lower()) if len(w) > 1]
        variant = s["goal_variant_id"]
        req = required_levels(variant) if variant else {}
        domain = k.topic_domain.get(next(iter(req), ""), None)
        best: tuple | None = None
        for m in k.modules.values():
            if not k.resources.get(m.module_id):
                continue
            t = k.topics[m.topic_id]
            hay = f"{m.title} {t.name}".lower()
            score = sum(w in hay for w in words)
            if not score:
                continue
            key = (-score, m.topic_id not in req, k.topic_domain.get(m.topic_id) != domain, m.order, m.module_id)
            if best is None or key < best:
                best = key
        if best is None:
            raise ToolError(f"no module or topic matches {ref!r}; try find_topic first")
        module_id = best[-1]
    if topic_id is not None:
        # a topic: every module's resources, each resource once, ranked as one list
        seen: set[tuple[str, str]] = set()
        items: list[dict[str, Any]] = []
        for mid in sorted((m.module_id for m in k.modules.values() if m.topic_id == topic_id), key=lambda x: (k.modules[x].level, k.modules[x].order, x)):
            for r in resources.for_module(mid, picks, avoid, resources.domain_of(s)):
                if (r["name"], r["section"]) not in seen:
                    seen.add((r["name"], r["section"]))
                    items.append(r)
        items.sort(key=lambda r: not r["preferred"])  # stable: the student's formats first, ranking kept within
        title, subtitle = k.topics[topic_id].name, "Topic"
    else:
        items = resources.for_module(module_id, picks, avoid, resources.domain_of(s))
        mod = k.modules[module_id]
        title, subtitle = mod.title, k.topics[mod.topic_id].name
    if not items:
        return {"title": title, "resources": [], "note": "no resources are listed for this yet"}
    return {
        "card": {"title": title, "subtitle": subtitle, "resources": items},
        "title": title,
        "count": len(items),
        "top": [{"name": r["name"], "section": r["section"], "format": r["format_label"], "url": r["url"], "minutes": r["minutes"], "student_format": r["preferred"]} for r in items[:4]],
        "note": "The student sees every resource as a card under your reply, with format tabs. Name one or two to start with; don't list them all or teach the topic.",
    }


def list_goals(db: Conn, uid: int) -> list[dict[str, Any]]:
    from api.roadmap import tracks as T

    out = []
    for v in kb().variants.values():
        row: dict[str, Any] = {"variant_id": v.variant_id, "name": v.name, "must_skills": [kb().skills.get(g.skill_id) for g in v.skills.values() if g.importance == "MUST"]}
        if T.is_domain_goal(v.variant_id):
            s = T.spec(v.variant_id)
            d = kb().domains[s.domain]
            row["domain"] = d.name
            row["kind"] = "goal" if s.goal else "basics"
            if s.goal:
                row["description"] = d.goals[s.goal].description
            else:
                row["name"] = f"{d.name}: Just the basics"
            row["hours"] = round(sum(m.minutes for m in kb().modules.values() if m.topic_id in (v.only_topics or ())) / 60)
        out.append(row)
    # goals we guide but don't track (docs/guidance-goals/README.md): no roadmap is built for them
    for g in kb().guidance.values():
        out.append({
            "guidance_goal": g.goal_id, "name": g.name, "kind": "guidance",
            "description": g.description, "note": "Guided, not tracked: no roadmap or mastery for it. Call get_guidance.",
        })
    return out


def get_guidance(db: Conn, uid: int, goal: str = "") -> dict[str, Any]:
    """A guidance-only goal for the buddy (api/guidance.py): the student's own when `goal` is empty."""
    from api import guidance

    gid = None
    if goal:
        q = goal.strip().lower()
        gid = q if q in kb().guidance else next(
            (g.goal_id for g in kb().guidance.values() if q in g.name.lower() or q in g.goal_id.split(":", 1)[1].replace("_", " ")),
            None,
        )
        if gid is None:
            return {
                "found": False,
                "guided_goals": [{"goal": g.goal_id, "name": g.name} for g in kb().guidance.values()],
                "instruction": "We neither track nor guide this goal. Say so plainly, ask ONE question about what they want from it, "
                "and offer the closest tracked or guided goal if one is close. Never make up a plan for it.",
            }
    try:
        return guidance.for_buddy(db, uid, gid)
    except guidance.GuidanceError:
        return {
            "found": False,
            "guided_goals": [{"goal": g.goal_id, "name": g.name} for g in kb().guidance.values()],
            "instruction": "The student has no guided goal. If they asked about one of these, call get_guidance with its name.",
        }


def compare_goals(db: Conn, uid: int) -> dict[str, Any]:
    """Each goal's gap from the same evidence, the current one marked, and the later date that keeps it (B3)."""
    from api.mastery import goal_gap, student_state

    state = student_state(db, uid)
    current = engine.settings_row(db, uid)["goal_variant_id"]
    mine = set(kb().variants[current].skills) if current in kb().variants else set()
    goals = []
    for v in kb().variants.values():
        g = goal_gap(state, v.variant_id)
        g["current"] = v.variant_id == current
        g["shares_skills_with_current"] = round(len(mine & set(v.skills)) / len(v.skills), 2) if mine and v.skills else None
        goals.append(g)
    goals.sort(key=lambda g: (not g["current"], g["gap"] if g["gap"] is not None else 9, g["variant_id"]))
    keep = None
    if current in kb().variants and engine.current_plan(db, uid) is not None:
        try:
            keep = engine.fit_choices(db, uid)
        except (KBError, ValueError, LookupError):
            keep = None
    return {
        "goals": goals,
        # guided goals have no gap to compare: they are listed so the buddy can say what they are and aren't
        "guided_goals": [{"goal": g.goal_id, "name": g.name, "gap": None, "note": "guided, not tracked"} for g in kb().guidance.values()],
        "keep_current_goal": keep,
        "how_to_use": "Mastery is per topic, so evidence carries over to any goal. A switch is a change_goal preview the student accepts; offer it, never push it.",
    }


def list_electives(db: Conn, uid: int) -> list[dict[str, Any]]:
    prof = engine.academic_profile(db, uid) or {}
    taken = prof.get("electives", {})
    sem = int(prof.get("semester") or 1)
    ruled = engine.ruled_out_courses(db, uid)
    out = []
    for c in kb().courses.values():
        if c.kind == "slot" and c.programme == prof.get("programme") and c.semester >= sem and c.course_id not in taken:
            opts = [o for o in kb().courses.values() if o.kind == "option" and c.course_id in o.slots]
            if not opts:
                continue  # a slot with no option in the catalogue: nothing to choose
            out.append(
                {
                    "slot_id": c.course_id,
                    "slot": c.name,
                    "semester": c.semester,
                    "credits": c.credits,
                    "options": [{"course_id": o.course_id, "name": o.name, **({"ruled_out": True} if o.course_id in ruled else {})} for o in opts],
                }
            )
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
            **_record_sources(db, uid),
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
        **_record_sources(db, uid),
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


def _record_sources(db: Conn, uid: int) -> dict[str, Any]:
    """Strategy B16 (F-083): the record is the institute's, so its own official_status / can_assert lead; SGPA and
    CGPA are worked out with the grade scale on file, which has its own (assumed today)."""
    from api import official

    rec = official.record_source(db, uid)
    scale = official.source("grades")
    out: dict[str, Any] = {"official_status": rec["official_status"], "can_assert": rec["can_assert"], "sources": {"record": official.brief(rec), "grade_scale": official.brief(scale)}}
    if not scale["can_assert"]:
        out["gpa_note"] = "SGPA and CGPA are worked out with a grade scale that is not verified: say so if you quote them, and point to the academic office for the official figure."
    return out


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
    from api import official

    srcs = {
        "catalogue": official.source("catalogue", target=today),
        "credit_limit": official.source("credit_limit", programme_id=prof.get("programme"), profile=prof, target=today),
        "calendar": official.source("calendar", target=today),
    }
    return {**official.tool_sources(srcs), "today": today.isoformat(), "terms": out, "college_courses_in_roadmap": engine.settings_row(db, uid)["include_semester"]}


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
    from api import official

    placeholder = (kb().course_meta.get(hit.course_id) or {}).get("placeholder")
    srcs = {"open_electives" if placeholder else "catalogue": official.source("open_electives" if placeholder else "catalogue", target=engine.today_for(db, uid))}
    return {
        **official.tool_sources(srcs),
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
        # how much of the student's remaining goal gap it closes (F-041) and its weekly self-study estimate (F-042)
        "goal_fit": fit.course_fit(hit.course_id, variant, fit.student_skills(db, uid, variant)) if variant else None,
        "weekly_hours_estimate": fit.weekly_hours(hit.ltp),
    }


def _holiday(d: date) -> dict[str, Any]:
    """A holiday for get_calendar: its date, and its name and whether the date may still move (moon sighting, or not
    settled) when the calendar gives them. Two holidays on one day are named together."""
    named = kb().holiday_names.get(d)
    if not named:
        return {"date": d.isoformat()}
    return {"date": d.isoformat(), "name": " and ".join(h["name"] for h in named), "tentative": any(h["tentative"] for h in named)}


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
    from api import official

    return {
        **official.tool_sources({"calendar": official.source("calendar", target=today)}),
        "today": today.isoformat(),
        "current_term": term_view(term) if term else None,
        "teaching_days_left": teaching_left,
        "coming_up": sorted(events, key=lambda e: e["from"]),
        "next_holidays": [_holiday(h) for h in holidays],
        "next_term": term_view(nxt[0]) if nxt else None,
        "note": "Dates come from the institute calendar on file. Terms after 2025-26 are drafted from it, and holidays after 2027 are projected, so say so when a date matters.",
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
        "SELECT count(*) AS n FROM live_attempts WHERE user_id = %s AND created_at > now() - make_interval(days => %s)", (uid, days)
    ).fetchone()["n"]
    return {
        "window": f"{since} to {today.isoformat()}",
        "finished": finished,
        "minutes_logged": sum(f["minutes"] or 0 for f in finished),
        "test_scores": scores,
        "answers_and_runs_in_window": runs,
        "missed_planned_work": missed[:15],
        "missed_count": len(missed),
        "pace": {"ratio": st.pace / 1000, "meaning": "time taken vs planned, from the active minutes measured on finished modules (1.0 until five are timed)"},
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
    from api.record import two_places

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
        return {"current_cgpa": two_places(cgpa), "graded_credits": done, "sgpa": sgpa, "over": basis, "resulting_cgpa": round(new, 2)}
    need = (target_cgpa * (done + credits) - points) / credits
    out = {"current_cgpa": two_places(cgpa), "graded_credits": done, "target_cgpa": target_cgpa, "over": basis, "sgpa_needed": round(need, 2)}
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
    "list_tracks": list_tracks,
    "find_resources": find_resources,
    "list_electives": list_electives,
    "compare_goals": compare_goals,
    "get_guidance": get_guidance,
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


def _last_goal_in_domain(db: Conn, uid: int, picked: str, current: str | None) -> str | None:
    """Switching back into a domain at its bare base track (the goal picker offers one per domain): the last goal
    the student had in that domain, from their roadmap history, so the tracks they had added come back. None when
    the pick is more than the base, the student is already in that domain, or they never had more there."""
    from api.roadmap import tracks as T

    if not T.is_domain_goal(picked):
        return None
    domain, tracks, add, drop = T.parse(picked)
    d = kb().domains.get(domain)
    if d is None or tracks != [d.base] or add or drop or (T.is_domain_goal(current) and T.parse(current)[0] == domain):
        return None
    for r in db.execute(
        "SELECT plan->>'variant_id' AS v FROM plans WHERE user_id = %s AND plan->>'variant_id' LIKE %s ORDER BY version DESC",
        (uid, f"{domain}{T.SEP_DOMAIN}%"),
    ).fetchall():
        try:
            v = T.upgrade(kb(), r["v"])
        except Exception:  # noqa: BLE001 - a goal id this catalogue no longer builds
            continue
        if v != picked and v in kb().variants:  # a bare base plan (an earlier switch like this one) is skipped
            return v
    return None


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
        others = s.get("goals") or []
        if any(g["variant_id"] == v for g in others):  # an other goal becomes the primary: it leaves the other goals
            kept = [g for g in others if g["variant_id"] != v]
            return {"goal_variant_id": v, "goals": [{**g, "rank": i} for i, g in enumerate(kept, 1)]}, f"Switch goal to {kb().variants[v].name}", None
        from api import domain_goal
        from api.roadmap import tracks as T

        cur = s["goal_variant_id"]
        if T.is_domain_goal(v) and T.is_domain_goal(cur) and cur in kb().variants and T.spec(cur).domain == T.spec(v).domain:
            try:  # the same domain: keep the tracks added on top (docs/roadmap/career-goals.md, decision 8)
                new, label = domain_goal.switch(cur, v)
            except domain_goal.Refused as exc:
                raise ToolError(str(exc)) from None
            return {"goal_variant_id": new}, label, None
        back = _last_goal_in_domain(db, uid, v, s["goal_variant_id"])
        if back:
            return {"goal_variant_id": back}, f"Switch goal back to {kb().variants[back].name}, with the tracks you had", None
        return {"goal_variant_id": v}, f"Switch goal to {kb().variants[v].name}", None
    if name == "set_goals":
        return _goals_overrides(s, args, today)
    if name == "focus_topic":
        return _focus_overrides(s, str(args.get("topic_id") or "").strip(), today)
    if name == "move_course_module":
        return _halves_overrides(db, uid, s, str(args.get("module_id") or "").strip(), str(args.get("half") or "").strip(), today)
    if name in ("add_track", "remove_track", "add_topic", "remove_topic"):
        from api import domain_goal
        from api.roadmap import tracks as T

        try:
            depth = T.DEPTHS.get(str(args.get("depth") or "full").lower()) if name == "add_track" else None
            if name == "add_track" and depth is None:
                raise ToolError("depth is basics, working or full")
            new, label = domain_goal.edit(s["goal_variant_id"], name, str(args.get("track_id") or args.get("topic_id") or ""), depth)
        except domain_goal.Refused as exc:
            raise ToolError(str(exc)) from None
        return {"goal_variant_id": new}, label, None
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
                mins[i] = int(round(h * 60 / 5) * 5)
                changed.append(f"{d.title()} {h:g}h")
        if not changed:
            raise ToolError("give at least one day")
        if problem := week_problem(mins):
            raise ToolError(problem.lower())
        return {"weekday_minutes": mins}, "Study hours: " + ", ".join(changed), None
    if name == "add_break":
        a, b = _date(args.get("from"), "from"), _date(args.get("to"), "to")
        if b < a:
            raise ToolError("'to' is before 'from'")
        if b < today:
            raise ToolError("that break is already over")
        for x in s["breaks"]:
            if a <= date.fromisoformat(x["to"]) and date.fromisoformat(x["from"]) <= b:
                same = x["from"] == x["to"] == a.isoformat() == b.isoformat()
                raise ToolError("that day is already a day off" if same else f"it overlaps the break from {x['from']} to {x['to']}")
        brk = {"from": a.isoformat(), "to": b.isoformat()}
        if args.get("kind") == "exam":
            brk["kind"] = "exam"
        if args.get("reason"):
            brk["reason"] = str(args["reason"])[:80]
        what = "Exam" if brk.get("kind") == "exam" else "Break"
        return {"breaks": [*s["breaks"], brk]}, f"{what} {a.isoformat()} to {b.isoformat()}" + (f" ({brk.get('reason')})" if brk.get("reason") else ""), None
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
        ruled = engine.ruled_out_courses(db, uid).get(course)
        if ruled is not None:
            raise ToolError(
                f"the student ruled out {kb().courses[course].name} on {ruled['created_at']:%d %b} ({(ruled['reason'] or 'no reason').replace('_', ' ')}). "
                "Don't suggest it; it can be released from the card where they ruled it out if they change their mind"
            )
        taken_in = next((sl for sl, c in {**engine.academic_profile(db, uid)["electives"], **(s["elective_choices"] or {})}.items() if c == course and sl != slot), None)
        if taken_in is not None:
            raise ToolError(f"{kb().courses[course].name} is already the choice for {kb().courses[taken_in].name if taken_in in kb().courses else taken_in}; a course counts in one slot only")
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


def _goals_overrides(s: dict[str, Any], args: dict[str, Any], today: date) -> tuple[dict[str, Any], str, None]:
    """set_goals (strategy B15): the other goals, ranked in the order given, with shares and dates checked."""
    from api.roadmap.goals import DEFAULT_SHARES, check_goals

    given = args.get("goals")
    if not isinstance(given, list):
        raise ToolError("goals must be a list of {variant_id, hard_date?, share?}, best first")
    if not s.get("hard_date") or not s.get("goal_variant_id"):
        raise ToolError("other goals sit beside a main roadmap goal, and this student has none yet")
    primary_date = s["hard_date"] if isinstance(s["hard_date"], str) else s["hard_date"].isoformat()
    goals = []
    for rank, g in enumerate(given, 1):
        if not isinstance(g, dict):
            raise ToolError("each goal is {variant_id, hard_date?, share?}")
        vid = g.get("variant_id")
        if vid not in kb().variants:
            raise ToolError(f"unknown goal {vid!r}; call list_goals")
        hard = _date(g.get("hard_date") or primary_date, "hard_date")
        if hard <= today:
            raise ToolError(f"the date for {kb().variants[vid].name} must be after today")
        share = g.get("share")
        if share is None:
            share = DEFAULT_SHARES[min(rank, len(DEFAULT_SHARES)) - 1]
        goals.append({"variant_id": vid, "hard_date": hard.isoformat(), "rank": rank, "share": round(float(share), 3)})
    try:
        check_goals(kb(), {"goal": {"variant_id": s["goal_variant_id"]}, "goals": goals})
    except KBError as exc:
        raise ToolError(str(exc)) from None
    if goals == (s.get("goals") or []):
        raise ToolError("those are already the other goals")
    if not goals:
        return {"goals": []}, "Remove the other goals: plan only for the primary goal", None
    parts = [f"{kb().variants[g['variant_id']].name} ({round(100 * g['share'])}% of goal time, by {g['hard_date']})" for g in goals]
    return {"goals": goals}, "Other goals: " + "; ".join(parts), None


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
            if mid in kb().modules and kb().modules[mid].topic_id == topic_id:
                return prev
            prev = mid
    return None


def _hash(base_version: int, change: dict[str, Any], fingerprint: str) -> str:
    return hashlib.sha256(json.dumps([base_version, change, fingerprint], sort_keys=True, default=str).encode()).hexdigest()


def checker_fixes(problems: list[str]) -> list[str]:
    """One plain line per kind of problem the checker found, saying what the student can do. A problem that is not
    theirs to fix (the planner broke one of its own rules) is logged and said once."""
    out: list[str] = []

    def add(line: str) -> None:
        if line not in out:
            out.append(line)

    for x in problems:
        if "ruled out" in x:
            add("It picks a course you ruled out. Choose another, or undo the rule-out on the card where you made it.")
        elif "over the limit of" in x:
            add("It puts this term over the credit limit. Pick a course with fewer credits, or drop an overload.")
        elif "under the minimum of" in x:
            add("It leaves this term under the minimum credits. Keep an elective in, or add one.")
        elif "buffer is" in x:
            add("It leaves too little spare time before your date. A later date or more time a day makes room.")
        else:
            log.warning("checker refused a preview: %s", x)
            add("The planner couldn't build this one correctly. That's on our side, not your change: try asking a different way.")
    return out


def store_proposal(
    db: Conn,
    uid: int,
    cur: dict[str, Any],
    change: dict[str, Any],
    label: str,
    plan: dict[str, Any],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check a candidate roadmap and store it as a proposal bound to the plan it was built from (handoff F-078).

    Every path that changes a saved roadmap comes through here, then through `decide`: the chat's write tools,
    the bell's suggestions, Home's update and reschedule, the replan routes, the Profile week editor and an
    admin's edit to the academic record. `change` is {"tool", "args", "overrides"}; the overrides are the settings
    written when it is accepted. `extra` is shown with the preview (the route's own numbers).
    Returns the stored preview with its id and status: "pending", or "impossible" (with the reason and the
    alternatives, and no plan that could be applied)."""
    overrides = change["overrides"]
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
        # what the student can do about it (B15: a checker refusal came with no way out)
        alternatives = {**(alternatives or {}), "fixes": checker_fixes(problems)}
        if any("buffer is" in x for x in problems) and "fit_options" not in alternatives:
            alternatives["fit_options"] = engine.fit_choices(db, uid, overrides)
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
            "disruption": plan.get("disruption"),
            **({"extra": extra} if extra is not None else {}),
            "plan": plan if status == "pending" else None,
        }
    )
    h = _hash(cur["version"], change, plan.get("fingerprint", ""))
    row = db.execute(
        "INSERT INTO proposals (user_id, base_plan_version, change, preview, hash, status) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (uid, cur["version"], Jsonb(change), Jsonb(preview), h, status),
    ).fetchone()
    return {**{k: v for k, v in preview.items() if k != "plan"}, "id": row["id"], "status": status, "changes_total": len(changes)}


def supersede(db: Conn, uid: int, tools: list[str]) -> list[int]:
    """Previews from these sources that are still waiting are out of date once a new one is made (or one of them
    is accepted): mark them stale, so only the latest can be applied and the buddy does not list old ones."""
    rows = db.execute(
        "UPDATE proposals SET status = 'stale', decided_at = now() WHERE user_id = %s AND status = 'pending' AND change->>'tool' = ANY(%s) RETURNING id",
        (uid, tools),
    ).fetchall()
    return [r["id"] for r in rows]


FIT_TOOL = "make_it_fit"
FIT_SCHEMA = {
    "type": "function",
    "function": {
        "name": FIT_TOOL,
        "description": (
            "The student picked one of the alternatives of a change that was NOT possible (it didn't fit by their date). "
            "Makes one new card with that same change plus the fix, using the card's own numbers. Use this, never "
            "set_hours or change_deadline by hand, when they answer the alternatives ('any', 'add the time', 'move the date'). "
            "It already knows the minutes and the date: don't ask the student for them."
        ),
        "parameters": {
            "type": "object",
            "properties": {"kind": {"type": "string", "enum": ["more_minutes", "later_date", "compress"], "description": "which alternative; for 'any', the first one offered"}},
            "required": ["kind"],
        },
    },
}


def fit_change(db: Conn, uid: int, kind: str, date: str | None = None, minutes: int | None = None) -> dict[str, Any]:
    """One fix for a change that doesn't fit, as a write-tool change: a later date, more minutes every day, or
    keeping the date and trimming optional work."""
    s = engine.settings_row(db, uid)
    if kind == "later_date":
        if not date:
            raise ToolError("a later date is needed")
        return {"tool": "change_deadline", "args": {"date": date, "mode": "full"}}
    if kind == "compress":
        return {"tool": "change_deadline", "args": {"date": str(s["hard_date"]), "mode": "compress"}}
    if not minutes:
        raise ToolError("how many minutes a day?")
    return {"tool": "set_hours", "args": {d: round((m + minutes) / 60, 4) for d, m in zip(DAYS, s["weekday_minutes"], strict=True)}}


def fit_label(kind: str, date: str | None = None, minutes: int | None = None) -> str:
    if kind == "later_date":
        return f"target date {date}"
    if kind == "compress":
        return "trim optional work to keep the date"
    return f"{minutes} more minutes every day"


def with_fit(db: Conn, uid: int, row: dict[str, Any], kind: str, date: str | None = None, minutes: int | None = None) -> dict[str, Any]:
    """A stored "not possible" proposal and one fix, as one new card (change_several), labelled with both."""
    if row["status"] != "impossible" or not (row["preview"].get("alternatives") or {}):
        raise ToolError("only a change that doesn't fit by the student's date can take a fix")
    change = row["change"]
    first = change["args"]["changes"] if change["tool"] == "change_several" else [{"tool": change["tool"], "args": change["args"]}]
    out = propose(db, uid, "change_several", {"changes": [*first, fit_change(db, uid, kind, date, minutes)]})
    label = f"{row['preview'].get('label') or 'This change'} + {fit_label(kind, date, minutes)}"
    db.execute("UPDATE proposals SET preview = jsonb_set(preview, '{label}', to_jsonb(%s::text)) WHERE id = %s", (label, out["proposal_id"]))
    out["label"] = out["this_card_contains_only"] = label
    return out


def make_it_fit(db: Conn, uid: int, kind: str) -> dict[str, Any]:
    """The chat's way to the same card: the student's latest "not possible" card, with the alternative they picked,
    its numbers taken from the card (the model used to drop the original change, or invent hours)."""
    row = db.execute(
        "SELECT * FROM proposals WHERE user_id = %s AND status = 'impossible' AND created_at > now() - interval '1 day' "
        "AND preview->'alternatives' IS NOT NULL AND preview->>'alternatives' <> 'null' ORDER BY id DESC LIMIT 1",
        (uid,),
    ).fetchone()
    if row is None:
        raise ToolError("there is no recent change that didn't fit; make the change first")
    alt = row["preview"]["alternatives"] or {}
    fit = alt.get("fit_options") or {}
    offered = [k for k, ok in (("more_minutes", fit.get("more_minutes_per_day")), ("later_date", fit.get("later_date")),
                                ("compress", (alt.get("compress") or {}).get("status") == "fits")) if ok]
    if kind not in offered:
        raise ToolError(f"that alternative isn't offered for this change; offered: {', '.join(offered) or 'none'}")
    return with_fit(db, uid, row, kind, fit.get("later_date"), fit.get("more_minutes_per_day"))


REJECT_REST_DAYS = 14


def recent_rejections(db: Conn, uid: int, days: int = REJECT_REST_DAYS) -> list[dict[str, Any]]:
    """Changes the student turned down in the last `days`, newest first, with the reason they gave (B13: the reason
    was stored but never read, and the buddy could offer the same change again the next day)."""
    return db.execute(
        "SELECT change->>'tool' AS tool, coalesce(change->'args', '{}'::jsonb) AS args, reject_reason AS reason, decided_at, preview->>'label' AS label "
        "FROM proposals WHERE user_id = %s AND status = 'rejected' AND decided_at > now() - make_interval(days => %s) ORDER BY decided_at DESC",
        (uid, days),
    ).fetchall()


def rejected_before(db: Conn, uid: int, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    """The latest recent rejection of exactly this change (same tool, same arguments), or None."""
    return next((r for r in recent_rejections(db, uid) if r["tool"] == name and r["args"] == (args or {})), None)


def _focus_overrides(s: dict[str, Any], ref: str, today: date) -> tuple[dict[str, Any], str, None]:
    """Study one topic now (api/roadmap/build.py focus_set): one focus at a time; a topic a domain goal doesn't have
    yet is added on the same card, and a fixed goal's missing topic is refused with the reason."""
    from api import domain_goal

    k = kb()
    current = (s.get("focus") or {}).get("topic_id")
    if not ref:
        if not current:
            raise ToolError("there is no focus to stop")
        return {"focus": None}, f"Stop focusing on {k.topics[current].name if current in k.topics else current}", None
    ref = k.resolve(ref)
    if ref not in k.topics:
        raise ToolError(f"no topic {ref!r}: use find_topic for its id")
    name = k.topics[ref].name
    if ref == current:
        raise ToolError(f"{name} is already the focus")
    out: dict[str, Any] = {"focus": {"topic_id": ref, "since": today.isoformat()}}
    label = f"Focus on {name} now" + (f" (instead of {k.topics[current].name})" if current in k.topics else "")
    try:
        in_goal = k.variants[s["goal_variant_id"]].required(k.topics[ref]) is not None
    except KeyError:
        in_goal = False
    if not in_goal:
        try:
            out["goal_variant_id"], _ = domain_goal.edit(s["goal_variant_id"], "add_topic", ref)
        except domain_goal.Refused as exc:
            raise ToolError(f"{name} isn't part of your goal, so it can't be studied first: {exc}") from None
        label = f"Add {name} and study it first"
    return out, label, None


def _halves_overrides(db: Conn, uid: int, s: dict[str, Any], mid: str, half: str, today: date) -> tuple[dict[str, Any], str, None]:
    """A course's module in the other half of its term (docs/roadmap/semester-and-roadmap.md 4.2). The choice is kept in
    learner_settings.course_halves and wins over the split by teaching days; a move back to that split is dropped."""
    from api.roadmap import coverage

    k = kb()
    if half not in coverage.HALVES:
        raise ToolError("half is 'before' or 'after' the mid-sem")
    mid = k.resolve(mid) if mid not in k.modules else mid
    if mid not in k.modules:
        raise ToolError(f"no module {mid!r}")
    title = k.modules[mid].title
    if any(e["type"] == "finished" and e.get("module_id") == mid for e in engine.events(db, uid)):
        raise ToolError(f"{title} is already done")
    profile = engine.engine_profile(db, uid)
    b = next(iter(coverage.bookings(k, profile, today).get(mid, [])), None)
    if b is None:
        raise ToolError(f"no course of this term or a later one teaches {title}")
    w = next(w for w in coverage.windows(k, profile, today) if w.term_id == b.term_id)
    where = "before the mid-sem" if half == "before" else "after the mid-sem"
    if b.half == half and not b.catch_up:
        raise ToolError(f"{title} is already {where} in {b.course}")
    if coverage.move_to(b, w, today) != half:
        raise ToolError(f"{title} can't move {where} any more: the mid-sem has begun" if half == "before" else f"{title} is already after the mid-sem in {b.course}")
    moves = {c: dict(m) for c, m in (s.get("course_halves") or {}).items()}
    mine = moves.setdefault(b.course_id, {})
    if coverage.split(k, b.course_id, w.share).get(mid) == half:
        mine.pop(mid, None)
    else:
        mine[mid] = half
    moves = {c: m for c, m in moves.items() if m}
    return {"course_halves": moves}, f"Study {title} ({b.course}) {where}", None


def propose(db: Conn, uid: int, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Build and store a proposal. Returns what the model should tell the student."""
    cur = engine.current_plan(db, uid)
    if cur is None:
        if engine.settings_row(db, uid).get("guidance_goal"):
            # a guidance goal alone (docs/guidance-goals/README.md): there is no roadmap a card could change
            raise ToolError(
                "this student has only a guided goal, so there is no roadmap to change. To add a tracked goal (a roadmap) they "
                "use 'Add a tracked goal' on Home or the Goal page, which opens the goal setup. Say so; don't promise a card"
            )
        raise ToolError("no roadmap yet: the student has to finish onboarding")
    overrides, label, ready = overrides_for(db, uid, name, args)
    try:
        plan = ready[0] if ready else engine.build(db, uid, overrides=overrides)
    except (KBError, ValueError, LookupError) as exc:
        raise ToolError(str(exc)) from None
    if (overrides.get("focus") or {}).get("topic_id") and (plan.get("focus") or {}).get("done"):
        raise ToolError(f"{kb().topics[overrides['focus']['topic_id']].name} is already done: there is nothing left of it to move first")
    stored = store_proposal(db, uid, cur, {"tool": name, "args": args, "overrides": overrides}, label, plan)
    status = stored["status"]
    out = {k: v for k, v in stored.items() if k not in ("id", "changes", "changes_total")}
    out["proposal_id"] = stored["id"]
    out["changes_count"] = stored["changes_total"]
    out["this_card_contains_only"] = label
    out["instruction"] = (
        "A preview card is shown to the student. Tell them briefly what would change and ask them to accept or reject it on the card. Do not say it is done. "
        "The card contains ONLY what this_card_contains_only says: do not say it includes anything else."
        if status == "pending"
        else "Not possible as asked. Explain why in one or two sentences and offer the alternatives. No card can be accepted. "
        "When the student picks one (or says any), call make_it_fit."
    )
    before = rejected_before(db, uid, name, args)
    if before is not None and status == "pending":
        reason = (before["reason"] or "no reason given").replace("_", " ")
        out["turned_down_before"] = {"on": before["decided_at"].date().isoformat(), "reason": reason}
        out["instruction"] = (
            f"The student turned this same change down on {before['decided_at']:%d %b} ({reason}). Say so plainly; offer it only "
            "because they asked now, and don't push. " + out["instruction"]
        )
    return out


def _rule_out(db: Conn, uid: int, row: dict[str, Any], reason: str | None) -> dict[str, Any]:
    """Lock the course a rejected elective choice proposed out of every later preview."""
    change = row["change"]
    picks = (change.get("overrides") or {}).get("elective_choices") or {}
    course = (change.get("args") or {}).get("course_id")
    if change.get("tool") != "choose_elective" or not course or course not in picks.values():
        raise ToolError("only an elective choice can be ruled out")
    lock = db.execute(
        "INSERT INTO plan_locks (user_id, kind, target, reason, proposal_id) VALUES (%s, 'elective_out', %s, %s, %s) RETURNING id",
        (uid, Jsonb({"course_id": course}), reason, row["id"]),
    ).fetchone()
    # the card shows "Ruled out" with an undo for as long as the lock holds (the preview is not part of the hash)
    db.execute("UPDATE proposals SET preview = preview || jsonb_build_object('lock_id', %s::bigint) WHERE id = %s", (lock["id"], row["id"]))
    return {"id": lock["id"], "kind": "elective_out", "course_id": course}


def release_lock(db: Conn, uid: int, lock_id: int) -> None:
    row = db.execute(
        "UPDATE plan_locks SET released_at = now() WHERE id = %s AND user_id = %s AND released_at IS NULL RETURNING proposal_id", (lock_id, uid)
    ).fetchone()
    if row is None:
        raise LookupError("no such lock")
    if row["proposal_id"] is not None:
        db.execute("UPDATE proposals SET preview = preview - 'lock_id' WHERE id = %s", (row["proposal_id"],))


ACCEPT_DECAY_DAYS = 30
ACCEPT_MIN_N = 5


def acceptance(db: Conn, uid: int, now: datetime | None = None) -> dict[str, dict[str, Any]]:
    """How readily the student takes each kind of suggestion (handoff F-077): mu = (1 + sum w a) / (2 + sum w),
    w = exp(-age / 30 days), a = 1 for accept and 0 for reject; stale, impossible and waiting previews don't count.
    PREFERRED mu >= 0.70, MIXED 0.40-0.70, AVOID below 0.40, and only with 5 or more effective decisions."""
    now = now or datetime.now(timezone.utc)
    rows = db.execute(
        "SELECT change->>'tool' AS tool, status, decided_at FROM proposals WHERE user_id = %s AND status IN ('accepted', 'rejected') AND decided_at IS NOT NULL",
        (uid,),
    ).fetchall()
    return acceptance_bands([(r["tool"], r["status"] == "accepted", (now - r["decided_at"]).total_seconds() / 86400) for r in rows])


def acceptance_bands(decisions: list[tuple[str, bool, float]]) -> dict[str, dict[str, Any]]:
    """decisions: (tool, accepted, age in days). Pure, for tests."""
    acc: dict[str, list[float]] = {}
    for tool, ok, age in decisions:
        w = math.exp(-max(0.0, age) / ACCEPT_DECAY_DAYS)
        s, n = acc.setdefault(tool, [0.0, 0.0])
        acc[tool] = [s + w * ok, n + w]
    out = {}
    for tool, (s, n) in sorted(acc.items()):
        mu = (1 + s) / (2 + n)
        band = "UNKNOWN" if n < ACCEPT_MIN_N else "PREFERRED" if mu >= 0.70 else "MIXED" if mu >= 0.40 else "AVOID"
        out[tool] = {"mu": round(mu, 3), "n_eff": round(n, 2), "band": band}
    return out


def check_offer(row: dict[str, Any]) -> dict[str, str] | None:
    """A change turned down because the student "already knows it", about one topic: offer the short check that
    lets the answers decide (claim_known), since nothing is skipped on the student's word (B14)."""
    change = row.get("change") or {}
    tid = (change.get("args") or {}).get("topic_id")
    if row.get("status") != "rejected" or row.get("reject_reason") != "already_know" or change.get("tool") == "claim_known" or tid not in kb().topics:
        return None
    return {"topic_id": tid, "name": kb().topics[tid].name}


def public_proposal(row: dict[str, Any]) -> dict[str, Any]:
    p = dict(row["preview"])
    p.pop("plan", None)
    extra = {"tool": (row.get("change") or {}).get("tool"), "reject_reason": row.get("reject_reason"), "check_offer": check_offer(row)}
    return engine.to_json({"id": row["id"], "status": row["status"], "created_at": row["created_at"], "base_plan_version": row["base_plan_version"], **extra, **p})


REJECT_REASONS = ("too_much_work", "not_interested", "already_know", "wrong_time", "other")


def decide(
    db: Conn,
    uid: int,
    proposal_id: int,
    accept: bool,
    tools: set[str] | None = None,
    reason: str | None = None,
    rule_out: bool = False,
) -> dict[str, Any]:
    """Accept or reject a stored preview. Call inside a transaction. Accepting applies exactly the previewed roadmap,
    and only if the roadmap has not moved on since (else the proposal turns stale), the stored preview still matches
    its hash, and the checker still passes it. `tools` limits which kinds of proposal a route may apply (another
    student's id, or a proposal of another kind, is "no such proposal"). A rejection may carry a reason, and for an
    elective choice `rule_out` locks the course out of every later preview (strategy B2)."""
    engine.lock_student(db, uid)
    row = db.execute("SELECT * FROM proposals WHERE id = %s AND user_id = %s FOR UPDATE", (proposal_id, uid)).fetchone()
    if row is None or (tools is not None and row["change"].get("tool") not in tools):
        raise LookupError("no such proposal")
    if row["status"] == "stale":
        raise Stale("the roadmap changed since this preview; ask again for a fresh one")
    if row["status"] != "pending":
        raise ToolError(f"this proposal is {row['status']}")
    if not accept:
        if reason is not None and reason not in REJECT_REASONS:
            raise ToolError(f"reason must be one of {', '.join(REJECT_REASONS)}")
        db.execute("UPDATE proposals SET status = 'rejected', decided_at = now(), reject_reason = %s WHERE id = %s", (reason, proposal_id))
        lock = None
        if rule_out:
            lock = _rule_out(db, uid, row, reason)
        return {"status": "rejected", "reason": reason, "lock": lock, "check_offer": check_offer({**row, "status": "rejected", "reject_reason": reason})}
    cur = engine.current_plan(db, uid)
    plan = row["preview"].get("plan")
    if cur is None or cur["version"] != row["base_plan_version"] or plan is None:
        db.execute("UPDATE proposals SET status = 'stale', decided_at = now() WHERE id = %s", (proposal_id,))
        raise Stale("the roadmap changed since this preview; ask again for a fresh one")
    if _hash(row["base_plan_version"], row["change"], plan.get("fingerprint", "")) != row["hash"]:
        raise ToolError("the preview does not match what was proposed")
    overrides = row["change"]["overrides"]
    if engine.check(db, uid, plan, overrides):  # the rules may have changed (an admin edit, new events)
        db.execute("UPDATE proposals SET status = 'stale', decided_at = now() WHERE id = %s", (proposal_id,))
        raise Stale("this preview no longer passes the checks; ask again for a fresh one")
    before_goal = engine.settings_row(db, uid)["goal_variant_id"] if "goal_variant_id" in overrides else None
    if overrides:
        engine.update_settings(db, uid, **overrides)
    if "goal_variant_id" in overrides or "goals" in overrides:  # the student ranked their goals (B15, F-064)
        from api import interest

        after = engine.settings_row(db, uid)
        ranked = [g["variant_id"] for g in sorted(after["goals"] or [], key=lambda g: g["rank"])]
        interest.record_ranking(db, uid, after["goal_variant_id"], ranked, pivot_from=before_goal)
    version = engine.save_plan(db, uid, plan, row["preview"]["label"])
    db.execute("UPDATE proposals SET status = 'accepted', decided_at = now() WHERE id = %s", (proposal_id,))
    # the other options shown beside it were built on the roadmap just replaced
    db.execute(
        "UPDATE proposals SET status = 'stale', decided_at = now() WHERE user_id = %s AND status = 'pending' AND base_plan_version < %s",
        (uid, version),
    )
    return {"status": "accepted", "version": version, "base_version": row["base_plan_version"], "summary": engine.plan_summary(plan)}


# ---------------------------------------------------------------- one entry point (My Buddy and MCP)


def current_ids(args: Any) -> Any:
    """Tool arguments with any merged topic or module id (from an older message) replaced by its current id
    (docs/roadmap/shared-skills.md). Other values are left as they are."""
    aliases = kb().aliases
    if not aliases:
        return args
    if isinstance(args, dict):
        return {k: current_ids(v) for k, v in args.items()}
    if isinstance(args, list):
        return [current_ids(v) for v in args]
    if isinstance(args, str):
        return aliases.get(args, args)
    return args


def fit_json(out: Any, limit: int) -> str:
    """A tool's result as JSON for the model, within `limit` characters and always whole. It used to be cut at the
    limit mid-way (B15), so a long preview reached the model as broken JSON. Now the longest list is halved, with
    `<key>_left_out` saying how many items went, until it fits."""
    text = json.dumps(out)
    if len(text) <= limit:
        return text
    data = json.loads(text)

    def longest(node: Any) -> tuple[int, dict | None, str | None]:
        best: tuple[int, dict | None, str | None] = (0, None, None)
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, list) and len(v) > 1 and len(v) > best[0]:
                    best = (len(v), node, k)
                inner = longest(v)
                best = inner if inner[0] > best[0] else best
        elif isinstance(node, list):
            for v in node:
                inner = longest(v)
                best = inner if inner[0] > best[0] else best
        return best

    while len(text) > limit:
        n, parent, key = longest(data)
        if parent is None or key is None:
            return json.dumps({"error": "the result was too long to show", "keys": sorted(data) if isinstance(data, dict) else []})
        keep = n // 2
        parent[f"{key}_left_out"] = parent.get(f"{key}_left_out", 0) + n - keep
        parent[key] = parent[key][:keep]
        text = json.dumps(data)
    return text


PROPOSERS = WRITE_NAMES | {FIT_TOOL}


def call(db: Conn, uid: int, name: str, args: dict[str, Any]) -> Any:
    """Run one read tool, or one write tool (which only stores a preview), by name. My Buddy's chat
    (api/chat.py, run_tool) and the MCP server (api/mcp_server.py) both come through here, so the two can't
    drift apart. Raises ToolError for a name it doesn't know, and whatever the tool raises."""
    args = current_ids(args)
    if name in READERS:
        return READERS[name](db, uid, **args)
    if name == FIT_TOOL:
        return make_it_fit(db, uid, **args)
    if name in WRITE_NAMES:
        return propose(db, uid, name, args)
    raise ToolError(f"unknown tool {name}")
