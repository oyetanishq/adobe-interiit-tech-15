"""Check a roadmap against the rules, without calling the planner.

v1's checker runs first, on the roadmap with its quizzes taken out: prerequisite order, minutes
per module, nothing already shown placed again, every needed MUST module present, exam dates.
Then the rules v2 adds are checked here. Everything is re-derived from the approved graph and the
event log, never from what the solver believed.
"""

from __future__ import annotations

from datetime import date, timedelta

from recmodel.daycap import day_info
from recmodel.enrol import enrolment
from recmodel.verify import verify as v1_verify

from .graph import Graph
from .mastery import quiz_parts, state_of, translate
from .plan import QUIZ_KINDS, v1_view
from .quizplan import quiz_minutes


def verify(graph: Graph, profile: dict, events: list[dict], plan: dict) -> list[str]:
    """Return the list of broken rules. An empty list means the roadmap passes."""
    kb = graph.kb
    mastery = translate(graph, profile, events)
    state = state_of(graph, profile, mastery)
    problems = list(v1_verify(kb, profile, mastery.events_v1, v1_view(plan)))

    today, hard = date.fromisoformat(plan["today"]), date.fromisoformat(plan["hard_date"])
    extra = plan["summary"].get("extra_minutes_per_day", 0)
    enrolled = enrolment(kb, profile, today)
    quizzes = plan.get("quizzes", {})

    position: dict[str, tuple[str, int]] = {}  # module or quiz id -> where it ends
    first: dict[str, str] = {}
    seen_quiz: dict[str, int] = {}
    used: dict[str, int] = {}
    for day in plan["days"]:
        info = day_info(kb, profile, date.fromisoformat(day["date"]), extra, enrolled)
        total = sum(e["minutes"] for e in day["entries"])
        if total > info.base:
            problems.append(f"{day['date']}: {total} minutes placed with quizzes, {info.base} available")
        own = sum(e["minutes"] for e in day["entries"] if e["kind"] != "semester")
        used[day["date"]] = own
        if own > day["minutes"]["goal"]:
            problems.append(f"{day['date']}: goal work and quizzes take {own} of {day['minutes']['goal']} minutes")
        for n, e in enumerate(day["entries"]):
            if e["kind"] in QUIZ_KINDS:
                quiz_id = e["quiz_id"]
                seen_quiz[quiz_id] = seen_quiz.get(quiz_id, 0) + 1
                position[quiz_id] = (day["date"], n)
                first.setdefault(quiz_id, day["date"])
                if "part" in e:
                    problems.append(f"{quiz_id}: a quiz was split across days")
                if quiz_id not in quizzes:
                    problems.append(f"{quiz_id}: placed on a day but not listed in the roadmap's quizzes")
            elif e["kind"] != "semester":
                for mid in e.get("modules") or [e["module_id"]]:
                    position[mid] = (day["date"], n)
                    first.setdefault(mid, day["date"])

    placed_all = not plan["unplaced"]
    for quiz_id, q in quizzes.items():
        try:
            parts = quiz_parts(quiz_id)
        except ValueError:
            problems.append(f"{quiz_id}: not a quiz id")
            continue
        if seen_quiz.get(quiz_id, 0) > 1:
            problems.append(f"{quiz_id}: placed more than once")
        if quiz_id not in seen_quiz:
            if placed_all:
                problems.append(f"{quiz_id}: listed but never placed")
            continue
        if q["minutes"] != quiz_minutes(q["questions"], graph):
            problems.append(f"{quiz_id}: {q['minutes']} minutes for {q['questions']} questions")
        if parts["kind"] != "practice" and quiz_id in mastery.finished:
            problems.append(f"{quiz_id}: already taken, yet placed again")
        if parts["kind"] in ("topic", "practice"):
            topic, level = parts["topic_id"], parts["level"]
            if topic not in kb.topics:
                problems.append(f"{quiz_id}: unknown topic")
                continue
            if graph.count(topic, level) < q["questions"]:
                problems.append(f"{quiz_id}: asks {q['questions']} questions, the bank has {graph.count(topic, level)}")
            if parts["kind"] == "topic" and state.level(topic) >= level:
                problems.append(f"{quiz_id}: {topic} is already shown at level {state.level(topic)}")
            if parts["kind"] == "practice" and topic not in mastery.repairs:
                problems.append(f"{quiz_id}: practice without a weak quiz result")
        elif parts["kind"] == "check":
            if parts["module_id"] not in kb.modules:
                problems.append(f"{quiz_id}: unknown module")
            elif parts["module_id"] not in state.claimed:
                problems.append(f"{quiz_id}: a check without a claim")
        elif parts["skill_id"] not in kb.skills:
            problems.append(f"{quiz_id}: unknown skill")
        # a quiz comes after the work it tests
        for mid in q.get("tests", []):
            if mid in position and not position[mid] < position[quiz_id]:
                problems.append(f"{quiz_id} is placed before {mid}, which it tests")
        if parts["kind"] == "mixed":
            for other in quizzes:
                if other.startswith("topic:") and other in position and kb.topics[quiz_parts(other)["topic_id"]].skill_id == parts["skill_id"]:
                    if not position[other] < position[quiz_id]:
                        problems.append(f"{quiz_id} is placed before {other}")

    # a weak result leads to practice while the bank has questions for it
    for topic, repair in mastery.repairs.items():
        done = mastery.practice_done.get(topic)
        if (done is None or done <= repair["at"]) and graph.count(topic, repair["level"]) >= 1:
            wanted = f"practice:{topic}:L{repair['level']}:{repair['number']}"
            if wanted not in quizzes:
                problems.append(f"{topic}: a weak quiz result has no practice in the roadmap")

    # nothing starts before the week the solver released it in
    solver = plan.get("solver") or {}
    if solver.get("used"):
        for key, week in solver.get("weeks", {}).items():
            if key in first and date.fromisoformat(first[key]) < today + timedelta(days=7 * week):
                problems.append(f"{key}: starts {first[key]}, before week {week} it was released in")

    # the buffer is still free once quizzes are counted
    if plan["status"] == "fits" and plan["summary"]["finish_date"] is not None:
        by_date = {d["date"]: d for d in plan["days"]}
        slack, d = 0, date.fromisoformat(plan["summary"]["finish_date"])
        while d <= hard:
            key = d.isoformat()
            cap = by_date[key]["minutes"]["goal"] if key in by_date else day_info(kb, profile, d, extra, enrolled).goal
            slack += cap - used.get(key, 0)
            d += timedelta(days=1)
        if slack < plan["summary"]["buffer_minutes"]:
            problems.append(f"only {slack} free minutes before the hard date once quizzes are counted, buffer is {plan['summary']['buffer_minutes']}")

    if plan.get("mastery") != mastery.summary():
        problems.append("the roadmap's mastery section does not match the event log")
    return problems
