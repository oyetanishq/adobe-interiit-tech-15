"""Check a roadmap against the rules. It does not call the planner: it reads the roadmap
and re-derives what it needs from the knowledge base, so a planner bug shows up here."""

from __future__ import annotations

from datetime import date, timedelta

from .coverage import bookings, owned
from .daycap import day_info, on_break
from .enrol import credit_checks, enrolment
from .goals import allot, check_goals, lanes, other_goals
from .kb import KB, KBError
from .policy import r5
from .build import MIDSEM_SHORT, _part_floor, with_prove_tasks
from .state import build_state


def verify(kb: KB, profile: dict, events: list[dict], plan: dict) -> list[str]:
    """Return the list of broken rules. An empty list means the roadmap passes."""
    problems: list[str] = []
    policy = kb.policy
    state = build_state(kb, profile, events)
    profile = with_prove_tasks(kb, profile, state)  # the planner books "prove it" like an added test
    today, hard = date.fromisoformat(plan["today"]), date.fromisoformat(plan["hard_date"])
    extra = plan["summary"].get("extra_minutes_per_day", 0)
    variant = kb.variants[plan["variant_id"]]
    modules = plan["modules"]
    enrolled = enrolment(kb, profile, today)
    # several goals (B15): every goal is checked against its own date and its own share of the minutes
    lanes_ = None
    if other_goals(profile):
        try:
            check_goals(kb, profile)
            lanes_ = lanes(profile, hard)
        except KBError as exc:
            problems.append(f"goals: {exc}")
    horizon = max(lane.hard for lane in lanes_) if lanes_ else hard

    # where each module sits, in study order
    first: dict[str, tuple] = {}
    last: dict[str, tuple] = {}
    minutes: dict[str, int] = {}
    one_shot_groups: dict[tuple, int] = {}
    dates = [d["date"] for d in plan["days"]]
    if dates != sorted(set(dates)):
        problems.append("days are not in order or repeat")
    used_goal: dict[str, int] = {}
    include_semester = profile.get("include_semester", True)
    task_minutes: dict[str, int] = {}
    course_pieces: dict[str, list[tuple[str, str | None, int]]] = {}  # a course's module -> (day, course, minutes)
    for day in plan["days"]:
        d = date.fromisoformat(day["date"])
        if not today <= d <= horizon:
            problems.append(f"{day['date']}: outside today..hard date")
        if on_break(profile, d) and day["entries"]:
            problems.append(f"{day['date']}: work placed on one of the student's break days")
        if not include_semester and any(e["kind"] == "semester" for e in day["entries"]):
            problems.append(f"{day['date']}: semester work placed although college courses are off")
        info = day_info(kb, profile, d, extra, enrolled)
        total = sum(e["minutes"] for e in day["entries"])
        if total > info.base:
            problems.append(f"{day['date']}: {total} minutes placed, {info.base} available")
        goal_minutes = sum(e["minutes"] for e in day["entries"] if e["kind"] != "semester")
        used_goal[day["date"]] = goal_minutes
        if goal_minutes > day["minutes"]["goal"]:
            problems.append(f"{day['date']}: goal work {goal_minutes} over its {day['minutes']['goal']} minutes")
        pos = 0
        for e in day["entries"]:
            if e["kind"] == "semester":
                cid = e.get("course_id")
                if cid is not None and cid not in kb.courses:
                    problems.append(f"{day['date']}: unknown course {cid}")
                if "module_id" in e:
                    course_pieces.setdefault(e["module_id"], []).append((day["date"], cid, e["minutes"]))
                continue
            pos += 1
            if e["kind"] == "extra":
                task_minutes[e["task_id"]] = task_minutes.get(e["task_id"], 0) + e["minutes"]
                continue
            ids = e["modules"] if e["kind"] == "one_shot" else [e["module_id"]]
            if e["kind"] == "one_shot":
                key = tuple(ids)
                one_shot_groups[key] = one_shot_groups.get(key, 0) + e["minutes"]
            for mid in ids:
                if mid not in kb.modules:
                    problems.append(f"{day['date']}: unknown module {mid}")
                    continue
                if mid not in modules:
                    problems.append(f"{mid}: placed on a day but not listed in the roadmap's modules")
                    continue
                want = "one_shot" if e["kind"] == "one_shot" else "full"
                if modules[mid]["form"] != want:
                    problems.append(f"{mid}: appears as {want} but is listed as {modules[mid]['form']}")
                first.setdefault(mid, (day["date"], pos))
                last[mid] = (day["date"], pos)
                if e["kind"] == "goal":
                    minutes[mid] = minutes.get(mid, 0) + e["minutes"]

    placed_all = not plan["unplaced"]

    # extra tasks: every one not yet finished is placed in full, and nothing else is
    tasks = {t["id"]: int(t["minutes"]) for t in profile.get("extra_tasks") or [] if t["id"] not in state.finished_at}
    for tid, got in task_minutes.items():
        if tid not in tasks:
            problems.append(f"extra task {tid}: placed but not in the profile, or already finished")
        elif got != tasks[tid]:
            problems.append(f"extra task {tid}: {got} minutes placed, {tasks[tid]} planned")
    if placed_all:
        for tid in tasks:
            if tid not in task_minutes:
                problems.append(f"extra task {tid}: never placed")
    for mid, info in modules.items():
        if mid not in first:
            if placed_all:
                problems.append(f"{mid}: listed but never placed")
            continue
        if info["form"] == "full" and minutes.get(mid) != info["minutes"]:
            problems.append(f"{mid}: {minutes.get(mid)} minutes placed, {info['minutes']} planned")
    for key, got in one_shot_groups.items():
        want = sum(modules[m]["minutes"] for m in key if m in modules)
        if got != want:
            problems.append(f"one-shot {'+'.join(key)}: {got} minutes placed, {want} planned")
    members = [m for key in one_shot_groups for m in key]
    if len(members) != len(set(members)):
        problems.append("a module sits in more than one one-shot")

    def shown(mid: str) -> bool:
        m = kb.modules[mid]
        return mid in state.finished_at or state.planned_level(m.topic_id) >= m.level

    def confirmed_later(mid: str, up_to: int | None = None) -> bool:
        """The first module of a provisional or mastered topic counts as covered while a later module of
        the same topic is in the roadmap (or already finished) to confirm it."""
        m = kb.modules[mid]
        if not state.covers_first(kb, m):
            return False
        later = [x for x in kb.chain[m.topic_id][1:] if up_to is None or x.level <= up_to]
        return any(x.module_id in modules or x.module_id in state.finished_at for x in later)

    # what this term's and later courses teach (coverage.py): every goal leaves to them what they teach before its date
    booked = bookings(kb, profile, today)
    mine = owned(booked, horizon)  # the latest goal's view: the earlier goals' are part of it
    problems += _check_courses(kb, profile, plan, state, booked, mine, course_pieces, first, today)

    def taught(mid: str, hard_: date = hard) -> bool:
        """A course teaches this module before the goal's date (and it is not on the goal side for an earlier goal)."""
        b = mine.get(mid)
        return b is not None and b.due <= hard_

    cut_ids = {c["module_id"] for c in plan["cuts"] if c["action"] == "dropped"}
    group_of = {m: key for key in one_shot_groups for m in key}
    for mid in first:
        m = kb.modules[mid]
        # prerequisite order, and no kept module without its prerequisite
        for p in kb.prereqs[mid]:
            if p in first:
                same_one_shot = mid in group_of and group_of.get(p) == group_of[mid]
                if not same_one_shot and not last[p] < first[mid]:
                    problems.append(f"{mid} is placed before its prerequisite {p} is finished")
            elif p in cut_ids:
                problems.append(f"{mid} is kept but its prerequisite {p} was dropped")
            elif p in mine and not shown(p):
                # a course teaches it: what builds on it waits for the course (its last piece, or the day after it is due)
                pieces = course_pieces.get(p)
                short = any(x.get("module_id") == p and x["reason"] != MIDSEM_SHORT for x in plan["semester_shortfall"])
                ready = max(d for d, _, _ in pieces) if pieces and not short else (mine[p].due + timedelta(days=1)).isoformat()
                if first[mid][0] < ready:
                    problems.append(f"{mid} is placed before its prerequisite {p}, which {mine[p].course} teaches, is done ({ready})")
            elif not (shown(p) or (kb.modules[p].topic_id == m.topic_id and confirmed_later(p))):
                problems.append(f"{mid} is placed but its prerequisite {p} is neither done nor in the roadmap")
        kind = modules[mid]["kind"]
        if kind in ("goal", "prerequisite"):
            if mid in state.finished_at:
                problems.append(f"{mid}: already finished, yet placed again")
            elif state.planned_level(m.topic_id) >= m.level:
                why = "is being tested out" if m.topic_id in state.testing else "is taken from a grade" if m.topic_id in state.trusted else "is already shown"
                problems.append(f"{mid}: {m.topic_id} {why} at level {state.planned_level(m.topic_id)}")
            elif taught(mid, _goal_date(plan, modules[mid], hard)):
                problems.append(f"{mid}: {mine[mid].course} teaches it, due {mine[mid].due.isoformat()}, before the goal's date")
            elif kind == "goal" and confirmed_later(mid):
                problems.append(f"{mid}: the start of {m.topic_id} is already covered ({state.status(m.topic_id)})")
        elif m.topic_id not in state.weak and not any(e.dst in state.weak for e in kb.edges if e.src == m.topic_id):
            problems.append(f"{mid}: marked {kind} but no weak estimate calls for it")
        # one-shot rule
        info = modules[mid]
        full = max(5, r5(m.minutes * state.pace_for(m.level) / 1000))
        if info["form"] == "one_shot":
            floor = -(-int(full * policy["one_shot_floor"]) // 5) * 5
            if info["class"] == "MUST":
                problems.append(f"{mid}: a MUST module was shortened")
            if m.topic_id == profile.get("focus"):
                problems.append(f"{mid}: the student's focus topic was shortened")
            if info["minutes"] < floor or info["minutes"] >= full:
                problems.append(f"{mid}: one-shot of {info['minutes']} min is outside {floor}..{full - 5}")
        elif info["minutes"] != full:
            problems.append(f"{mid}: planned {info['minutes']} min, module hours x pace gives {full}")

    # the student's focus topic is never cut by compress (they asked to study it now)
    for c in plan.get("cuts") or []:
        if c["action"] == "dropped" and c["module_id"] in kb.modules and kb.modules[c["module_id"]].topic_id == profile.get("focus"):
            problems.append(f"{c['module_id']}: the student's focus topic was dropped")

    def must_needed(v, hard_: date = hard) -> list:
        """The MUST modules goal `v` (due on `hard_`) still needs: not done, and not taught by a course before then."""
        out = []
        for m in kb.modules.values():
            gs = v.skills.get(kb.topics[m.topic_id].skill_id)
            needed_level = v.required(kb.topics[m.topic_id])
            if gs is None or needed_level is None or v.necessity(kb.topics[m.topic_id]) < policy["must_cut"]:
                continue
            if m.level > needed_level or shown(m.module_id) or taught(m.module_id, hard_):
                continue
            if confirmed_later(m.module_id, needed_level):
                continue
            out.append(m)
        return out

    # every MUST module that is still needed is in the roadmap in full
    if plan["status"] == "fits":
        for m in must_needed(variant):
            if modules.get(m.module_id, {}).get("form") != "full":
                problems.append(f"{m.module_id}: a needed MUST module is missing or shortened")
        if plan["unplaced"]:
            problems.append("status is fits but some entries are unplaced")
    if lanes_:
        problems += _check_goals(kb, profile, plan, lanes_, today, extra, enrolled, must_needed, last, used_goal)
    # the buffer is still free between the finish and the hard date (each goal's own buffer when there are several)
    if plan["status"] == "fits" and lanes_ is None:
        finish = plan["summary"]["finish_date"]
        if finish is not None:
            by_date = {d["date"]: d for d in plan["days"]}
            slack, d = 0, date.fromisoformat(finish)
            while d <= hard:
                key = d.isoformat()
                cap = by_date[key]["minutes"]["goal"] if key in by_date else day_info(kb, profile, d, extra, enrolled).goal
                slack += cap - used_goal.get(key, 0)
                d += timedelta(days=1)
            if slack < plan["summary"]["buffer_minutes"]:
                problems.append(f"only {slack} free minutes before the hard date, buffer is {plan['summary']['buffer_minutes']}")
    if plan["status"] == "fits":
        finish = plan["summary"]["finish_date"]
        if finish is not None and plan.get("finish_by") and finish > plan["finish_by"]:
            problems.append(f"finishes {finish}, after the promised {plan['finish_by']}")

    # dropped modules take their dependents with them
    for mid in cut_ids:
        for dep in kb.dependents[mid]:
            if dep in first:
                problems.append(f"{dep} is kept although its prerequisite {mid} was dropped")

    # the credits registered stay inside the institute's limit
    for check in credit_checks(kb, profile, today):
        if check["status"] == "over":
            problems.append(f"{check['term_id']}: {check['credits']} credits registered, over the limit of {check['max']}")
        elif check["status"] == "under":
            problems.append(f"{check['term_id']}: {check['credits']} credits registered, under the minimum of {check['min']}")

    # semester units end before their exam
    unit_due: dict[str, date] = {}
    late = {x.get("unit_id") for x in plan["semester_shortfall"] if x["reason"] == MIDSEM_SHORT}
    for term in kb.terms:
        for cid, _, _ in enrolled.get(term.term_id) or []:
            for u in kb.units.get(cid, []):
                # a unit due before the mid-sem and not done by then goes on after it, up to the end-sems
                before = u.before_midsem and u.unit_id not in late and today < term.midsem[0]
                unit_due[u.unit_id] = (term.midsem[0] if before else term.endsem[0]) - timedelta(days=1)
    unit_minutes: dict[str, int] = {}
    for day in plan["days"]:
        for e in day["entries"]:
            uid = e.get("unit_id")
            if uid is None:
                continue
            unit_minutes[uid] = unit_minutes.get(uid, 0) + e["minutes"]
            if uid in unit_due and day["date"] > unit_due[uid].isoformat():
                problems.append(f"semester unit {uid} is placed after its exam")
    short = {s.get("unit_id") for s in plan["semester_shortfall"]}
    all_units = {u.unit_id: u for us in kb.units.values() for u in us}
    for uid, got in unit_minutes.items():
        if uid not in short and got != all_units[uid].minutes:
            problems.append(f"semester unit {uid}: {got} minutes placed, {all_units[uid].minutes} in the syllabus")
    return problems


def _check_goals(kb: KB, profile: dict, plan: dict, lanes_: list, today: date, extra: int, enrolled: dict, must_needed, last: dict, used_goal: dict) -> list[str]:
    """Several goals (B15): each goal's minutes stay inside its share, every goal's MUST work is placed in full and
    ends on or before that goal's own date, and each goal's buffer is free before its date."""
    problems: list[str] = []
    min_part = kb.policy["min_part_minutes"]
    by_date = {d["date"]: d for d in plan["days"]}
    names = {lane.variant_id: i for i, lane in enumerate(lanes_)}
    # the goal minutes of every day up to the last date, as the planner saw them
    horizon = max(lane.hard for lane in lanes_)
    seq: list[tuple[date, int]] = []
    d = today
    while d <= horizon:
        key = d.isoformat()
        seq.append((d, by_date[key]["minutes"]["goal"] if key in by_date else day_info(kb, profile, d, extra, enrolled).goal))
        d += timedelta(days=1)
    caps = allot(seq, lanes_, _part_floor([m for _, m in seq], min_part))  # the planner's floor (build._part_floor)
    used = [[0] * len(lanes_) for _ in seq]
    for k, (d, _) in enumerate(seq):
        day = by_date.get(d.isoformat())
        for e in (day or {}).get("entries", []):
            if e["kind"] == "semester":
                continue
            paid = e.get("paid_by") or {e.get("goal"): e["minutes"]}
            if sum(paid.values()) != e["minutes"] or any(v not in names for v in paid):
                problems.append(f"{d.isoformat()}: goal work not paid from the student's goals ({paid})")
                continue
            for v, m in paid.items():
                used[k][names[v]] += m
        for li, lane in enumerate(lanes_):
            if used[k][li] > caps[k][li]:
                problems.append(f"{d.isoformat()}: {used[k][li]} minutes for {lane.variant_id}, over its share of {caps[k][li]}")

    stated = {g["variant_id"]: g for g in plan.get("goals") or []}
    for li, lane in enumerate(lanes_):
        g = stated.get(lane.variant_id)
        if g is None:
            problems.append(f"goal {lane.variant_id} is not in the roadmap's goals")
            continue
        fits = plan["status"] == "fits"
        for m in must_needed(kb.variants[lane.variant_id], lane.hard):
            info = plan["modules"].get(m.module_id)
            if info is None or info.get("form") != "full":
                if fits:
                    problems.append(f"{lane.variant_id}: the needed MUST module {m.module_id} is missing or shortened")
            elif m.module_id in last and last[m.module_id][0] > lane.hard.isoformat():
                problems.append(f"{lane.variant_id}: MUST module {m.module_id} ends {last[m.module_id][0]}, after the goal's date {lane.hard.isoformat()}")
        if fits:
            # the goal's buffer is still free in its own minutes between its finish and its date
            days_used = [k for k in range(len(seq)) if used[k][li]]
            start = days_used[-1] if days_used else 0
            slack = sum(caps[k][li] - used[k][li] for k in range(start, len(seq)) if seq[k][0] <= lane.hard)
            if slack < g["buffer_minutes"]:
                problems.append(f"{lane.variant_id}: only {slack} free minutes before its date, buffer is {g['buffer_minutes']}")
    return problems


def _goal_date(plan: dict, info: dict, hard: date) -> date:
    """The date of the goal a module is planned for: its lane's (several goals), else the roadmap's."""
    lane = info.get("lane")
    for g in plan.get("goals") or []:
        if g["variant_id"] == lane:
            return date.fromisoformat(g["hard_date"])
    return hard


def _check_courses(kb: KB, profile: dict, plan: dict, state, booked: dict, mine: dict, course_pieces: dict, first: dict, today: date) -> list[str]:
    """The owner rule (docs/roadmap/semester-and-roadmap.md): a module is studied once. A course's module is placed in the
    first course that teaches it, inside that course's term, by its due date (or reported short), in full; it is not
    done already and not on the goal side too. What the roadmap lists as booked, a course teaches before the goal's date."""
    problems: list[str] = []
    terms = {t.term_id: t for t in kb.terms}
    last_day = plan["days"][-1]["date"] if plan["days"] else today.isoformat()
    short = {x.get("module_id") for x in plan["semester_shortfall"] if x["reason"] != MIDSEM_SHORT}
    late = {x.get("module_id") for x in plan["semester_shortfall"] if x["reason"] == MIDSEM_SHORT}
    for mid, pieces in course_pieces.items():
        if mid not in kb.modules:
            problems.append(f"course study names unknown module {mid}")
            continue
        m = kb.modules[mid]
        if mid in plan["modules"]:
            problems.append(f"{mid}: placed on the goal side and in a course: studied twice")
        if mid in state.finished_at or state.planned_level(m.topic_id) >= m.level:
            problems.append(f"{mid}: already done, yet placed in a course")
        bs = booked.get(mid)
        if not bs:
            problems.append(f"{mid}: placed in a course that does not teach it")
            continue
        b = bs[0]
        term = terms.get(b.term_id)
        # a module not done by the mid-sem goes on after it, up to the end-sems
        due = term.endsem[0] - timedelta(days=1) if term is not None and (mid in late or b.catch_up) else b.due
        for d, cid, _ in pieces:
            if cid != b.course_id:
                problems.append(f"{mid}: placed in {cid}, but {b.course_id} is the first course to teach it")
            if term is None or not term.teaching_start.isoformat() <= d <= term.end.isoformat():
                problems.append(f"{d}: {mid} is placed outside the term of {b.course}")
            if d > due.isoformat():
                problems.append(f"{d}: {mid} is placed after it is due for {b.course} ({due.isoformat()})")
        want = max(5, r5(m.minutes * state.pace_for(m.level) / 1000))
        got = sum(n for _, _, n in pieces)
        if mid not in short and due.isoformat() <= last_day and got != want:
            problems.append(f"{mid}: {got} minutes placed in {b.course}, {want} planned")
    for mid, info in (plan.get("booked") or {}).items():
        b = mine.get(mid)
        if b is None or b.course_id != info["course_id"]:
            problems.append(f"{mid}: listed as taught by {info.get('course_id')}, which is not the course that teaches it first before the goal's date")
        if mid in plan["modules"]:
            problems.append(f"{mid}: listed as taught by a course and placed on the goal side")
    return problems
