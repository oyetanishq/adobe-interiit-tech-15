"""A scripted walk-through on the seed student. Every number it prints comes from running the engine."""

from __future__ import annotations

from datetime import date, timedelta

from .adapt import accept, adapt
from .graph import Graph
from .plan import build_plan
from .quiz import feedback, pick_items, question
from .sim import study
from .verify import verify


def _h(minutes: int) -> str:
    return f"{minutes // 60}h{minutes % 60:02d}"


def run(graph: Graph, profile: dict, today: date = date(2025, 8, 4)) -> None:
    kb = graph.kb
    say = print
    say("== 1. The graph ==")
    say(f"{len(kb.skills)} skills, {len(kb.topics)} topics, {len(kb.modules)} modules, {len(kb.edges)} blocking prerequisite edges, {len(graph.proposed)} proposed edges that do not block")
    served = sum(len(v) for v in graph.by_topic_level.values())
    say(f"{len(graph.items)} quiz questions on {len(graph.by_topic_level)} topic-levels, {served} of them served, citing {len(graph.passages)} passages")

    say("\n== 2. First roadmap ==")
    plan = build_plan(graph, profile, [], today)
    s = plan["summary"]
    kinds: dict[str, int] = {}
    for q in plan["quizzes"].values():
        kinds[q["kind"]] = kinds.get(q["kind"], 0) + 1
    say(f"{plan['status']}: {len(plan['modules'])} modules and {len(plan['quizzes'])} quizzes ({kinds}), {_h(s['goal_minutes'])} in all, finishes {s['finish_date']}, hard date {plan['hard_date']}")
    info = plan["solver"]
    say(f"solver: used={info['used']} proven={info['proven']} " + ", ".join(f"{st['objective']} {st['status']}" for st in info["stages"]))
    say(f"checker: {verify(graph, profile, [], plan) or 'passes'}")
    for day in plan["days"][:3]:
        say(f"  {day['date']} {day['kind']}")
        for e in day["entries"]:
            if e["kind"] != "semester":
                say(f"      {e['kind']:8s} {_h(e['minutes'])}  {e['title']}{' (part ' + e['part'] + ')' if 'part' in e else ''}")

    say("\n== 3. One question, and what the student sees after answering ==")
    quiz_id = next(q for q in plan["quizzes"] if q.startswith("topic:"))
    item_id = pick_items(graph, profile, [], quiz_id, 1)[0]
    asked = question(graph, item_id)
    say(asked["stem"])
    for n, option in enumerate(asked["options"]):
        say(f"   {n}. {option}")
    shown = feedback(graph, item_id, 0)
    say(f"answer: {shown['answer']} ({shown['answer_text']})")
    say(f"because: \"{shown['quote']}\"")
    say(f"source: {shown['source']['title']}, {shown['source']['url']} ({shown['source']['licence']})")

    say("\n== 4. Two weeks later: programming answered well, complexity answered badly ==")
    later = today + timedelta(days=14)
    events = study(graph, profile, plan, later, answerer=lambda topic, level, item, quiz: not topic.startswith("dsa.complexity"))
    proposals = adapt(graph, profile, events, later, plan)
    for o in proposals["outcomes"]:
        say(f"  {o['quiz_id']}: {o['right']} of {o['asked']} right, estimate {o['estimate']:.2f}, {o['outcome']}. {o['effect']}")
    for name in ("shift", "compress"):
        option = proposals[name]
        say(f"  {name}: offered={option['offered']} finishes {option['finish_date']} changes {option['change_counts']}")
    chosen = accept(proposals, "shift")
    for c in chosen["changes"]:
        if c["change"] in ("added", "skipped", "removed"):
            say(f"      {c['change']}: {c['title']} ({c['reason']})")
    say(f"  accepted shift as version {chosen['version']}; checker: {verify(graph, profile, events, chosen) or 'passes'}")
    say(f"  solver: used={chosen['solver']['used']}, {chosen['solver'].get('why_not') or 'its roadmap moved less than packing'}")

    say("\n== 5. \"I already know sorting algorithms\": three questions decide ==")
    module_id, key = "dsa.sorting_searching.sorting_algorithms", "dsa.sorting_searching@L2"
    check = f"check:{module_id}"
    claim = [{"type": "claim", "module_id": module_id, "at": f"{later.isoformat()}T08:00:00"}]
    for label, pattern in (("all three right", (True, True, True)), ("one of three right", (True, False, False))):
        log = events + claim
        with_claim = build_plan(graph, profile, log, later, prev=chosen, version=3)
        say(f"  the claim takes the module out ({module_id not in with_claim['modules']}) and puts a check first ({check in with_claim['quizzes']})")
        for n, item_id in enumerate(pick_items(graph, profile, log, check, 3)):
            log.append({"type": "answer", "quiz_id": check, "item_id": item_id, "correct": pattern[n], "at": f"{later.isoformat()}T09:0{n}:00"})
        log.append({"type": "quiz_finished", "quiz_id": check, "at": f"{later.isoformat()}T09:10:00"})
        after = build_plan(graph, profile, log, later + timedelta(days=1), prev=with_claim, version=4)
        back = module_id in after["modules"]
        say(f"  {label}: estimate {after['mastery']['estimates'][key]:.2f}; the module is {'back in the roadmap' if back else 'skipped'}; checker: {verify(graph, profile, log, after) or 'passes'}")
