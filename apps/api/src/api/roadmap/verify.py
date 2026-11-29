"""Check a roadmap against the rules. It does not call the planner: it reads the roadmap
and re-derives what it needs from the knowledge base, so a planner bug shows up here."""

from __future__ import annotations

from datetime import date, timedelta

from .daycap import day_info, on_break
from .enrol import credit_checks, enrolment
from .kb import KB
from .policy import r5
from .state import build_state


def verify(kb: KB, profile: dict, events: list[dict], plan: dict) -> list[str]:
    """Return the list of broken rules. An empty list means the roadmap passes."""
    problems: list[str] = []
    policy = kb.policy
    state = build_state(kb, profile, events)
    today, hard = date.fromisoformat(plan["today"]), date.fromisoformat(plan["hard_date"])
    extra = plan["summary"].get("extra_minutes_per_day", 0)
    variant = kb.variants[plan["variant_id"]]
    modules = plan["modules"]
    enrolled = enrolment(kb, profile, today)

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
    for day in plan["days"]:
        d = date.fromisoformat(day["date"])
        if not today <= d <= hard:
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
        return mid in state.finished_at or mid in state.claimed or state.level(m.topic_id) >= m.level

    def confirmed_later(mid: str, up_to: int | None = None) -> bool:
        """The first module of a provisional or mastered topic counts as covered while a later module of
        the same topic is in the roadmap (or already finished) to confirm it."""
        m = kb.modules[mid]
        if not state.covers_first(kb, m):
            return False
        later = [x for x in kb.chain[m.topic_id][1:] if up_to is None or x.level <= up_to]
        return any(x.module_id in modules or x.module_id in state.finished_at for x in later)

    covered: dict[str, int] = {}
    info_today = day_info(kb, profile, today)
    for cid, _, _ in enrolled.get(info_today.term_id or "") or []:
        for topic, level in kb.course_topics.get(cid, {}).items():
            covered[topic] = max(covered.get(topic, 0), level)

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
            elif not (shown(p) or covered.get(kb.modules[p].topic_id, 0) >= kb.modules[p].level or (kb.modules[p].topic_id == m.topic_id and confirmed_later(p))):
                problems.append(f"{mid} is placed but its prerequisite {p} is neither done nor in the roadmap")
        kind = modules[mid]["kind"]
        if kind in ("goal", "prerequisite"):
            if mid in state.finished_at or mid in state.claimed:
                problems.append(f"{mid}: already finished or claimed, yet placed again")
            elif state.level(m.topic_id) >= m.level:
                problems.append(f"{mid}: {m.topic_id} is already shown at level {state.level(m.topic_id)}")
            elif covered.get(m.topic_id, 0) >= m.level:
                problems.append(f"{mid}: this term's courses already cover it")
            elif kind == "goal" and confirmed_later(mid):
                problems.append(f"{mid}: the start of {m.topic_id} is already covered ({state.status(m.topic_id)})")
        elif m.topic_id not in state.weak and not any(e.dst in state.weak for e in kb.edges if e.src == m.topic_id):
            problems.append(f"{mid}: marked {kind} but no weak estimate calls for it")
        # one-shot rule
        info = modules[mid]
        full = max(5, r5(m.minutes * state.pace / 1000))
        if info["form"] == "one_shot":
            floor = -(-int(full * policy["one_shot_floor"]) // 5) * 5
            if info["class"] == "MUST":
                problems.append(f"{mid}: a MUST module was shortened")
            if info["minutes"] < floor or info["minutes"] >= full:
                problems.append(f"{mid}: one-shot of {info['minutes']} min is outside {floor}..{full - 5}")
        elif info["minutes"] != full:
            problems.append(f"{mid}: planned {info['minutes']} min, module hours x pace gives {full}")

    # every MUST module that is still needed is in the roadmap in full
    if plan["status"] == "fits":
        for m in kb.modules.values():
            gs = variant.skills.get(kb.topics[m.topic_id].skill_id)
            if gs is None or gs.necessity < policy["must_cut"]:
                continue
            needed_level = variant.topic_levels.get(m.topic_id, gs.required_level)
            if m.level > needed_level or shown(m.module_id) or covered.get(m.topic_id, 0) >= m.level:
                continue
            if confirmed_later(m.module_id, needed_level):
                continue
            if modules.get(m.module_id, {}).get("form") != "full":
                problems.append(f"{m.module_id}: a needed MUST module is missing or shortened")
        if plan["unplaced"]:
            problems.append("status is fits but some entries are unplaced")
        # the buffer is still free between the finish and the hard date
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
            if plan.get("finish_by") and finish > plan["finish_by"]:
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
    for term in kb.terms:
        for cid, _, _ in enrolled.get(term.term_id) or []:
            for u in kb.units.get(cid, []):
                unit_due[u.unit_id] = (term.midsem[0] if u.before_midsem else term.endsem[0]) - timedelta(days=1)
    unit_minutes: dict[str, int] = {}
    for day in plan["days"]:
        for e in day["entries"]:
            uid = e.get("unit_id")
            if uid is None:
                continue
            unit_minutes[uid] = unit_minutes.get(uid, 0) + e["minutes"]
            if uid in unit_due and day["date"] > unit_due[uid].isoformat():
                problems.append(f"semester unit {uid} is placed after its exam")
    short = {s["unit_id"] for s in plan["semester_shortfall"]}
    all_units = {u.unit_id: u for us in kb.units.values() for u in us}
    for uid, got in unit_minutes.items():
        if uid not in short and got != all_units[uid].minutes:
            problems.append(f"semester unit {uid}: {got} minutes placed, {all_units[uid].minutes} in the syllabus")
    return problems
