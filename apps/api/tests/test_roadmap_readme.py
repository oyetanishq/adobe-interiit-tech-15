"""The numbers api/roadmap/README.md shows, checked against the engine, so a change that moves one fails here and
the README is updated with it (they went stale once: B3 in docs/personalisation/tradeoffs_and_adaptation.md). They come from the
test catalogue with the README's sample student S001 (S1001's grades and electives, 3 h on a teaching day and 5 on a
free day) on 4 August 2025."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import pytest

from api.engine import kb
from api.roadmap.build import build_plan, goal_items
from api.roadmap.coverage import owned_modules
from api.roadmap.daycap import day_info
from api.roadmap.replan import fit_options, replan
from api.roadmap.state import build_state
from tests.seeded import record_courses

TODAY = date(2025, 8, 4)
README = Path(__file__).resolve().parents[1] / "src" / "api" / "roadmap" / "README.md"


def s001(hard: str = "2026-03-31") -> dict:
    rows = sorted((r for r in record_courses() if r["roll_no"] == "S1001"), key=lambda r: (r["attempt"], r["semester"]))
    if not rows:
        pytest.skip("no student seed (data/ is not in git)")
    k = kb()
    grades = {r["course_id"]: r["grade"] for r in rows if r["grade"] is not None and r["course_id"] in k.courses}
    electives = {r["slot_id"]: r["course_id"] for r in rows if r["slot_id"] and r["slot_id"] in k.courses and r["course_id"] in k.courses}
    return {
        "student_id": "S001", "programme": "btech_chemical", "semester": 5, "honours": False, "electives": electives, "grades": grades,
        "hours": {"teaching_day_minutes": 180, "free_day_minutes": 300}, "breaks": [], "include_semester": True, "extra_tasks": [],
        "goal": {"variant_id": "sde_entry_level", "hard_date": hard},
    }


def hm(minutes: int) -> str:
    return f"{minutes // 60}h{minutes % 60:02d}"


def test_step_1_counts() -> None:
    k = kb()
    assert (len(k.skills), len(k.topics), len(k.modules), len(k.edges), len(k.courses)) == (102, 482, 1771, 326, 101)
    assert "102 skills, 482 topics, 1,771 modules,\n326 prerequisite edges between topics and 101 courses" in README.read_text()


def test_steps_2_to_5_the_goal_modules_and_their_classes() -> None:
    k, p = kb(), s001()
    st = build_state(k, p, [])
    v = k.variants["sde_entry_level"]
    prog = {t for t in st.topics if t.startswith("programming.")}
    assert prog == {"programming.syntax_control_flow", "programming.functions_recursion", "programming.collections_strings", "programming.io_files_errors"}
    assert all(st.status(t) == "provisional" for t in prog)
    assert st.testing == {t: 2 for t in prog} | {t: lvl for t, lvl in st.testing.items() if t not in prog}  # all four booked for a test-out
    in_skills = [m for m in k.modules.values() if k.topics[m.topic_id].skill_id in v.skills]
    above = [m for m in in_skills if m.level > v.required(k.topics[m.topic_id])]
    items, _ = goal_items(k, v, st, owned_modules(k, p, TODAY, date.fromisoformat(p["goal"]["hard_date"])))
    assert (len(in_skills), len(above), len(items), sum(i.minutes for i in items)) == (137, 53, 77, 200 * 60)
    left_to_tests = [m for t in prog for m in k.chain[t] if m.level <= 2]
    assert len(left_to_tests) == 8 and not {m.module_id for m in left_to_tests} & {i.module_id for i in items}
    assert [i.module_id for i in items if i.kind == "prerequisite"] == ["networks.application_http_dns.learn"]
    count, minutes = Counter(i.cls for i in items), Counter()
    for i in items:
        minutes[i.cls] += i.minutes
    assert {c: (count[c], minutes[c] / 60) for c in count} == {"MUST": (46, 106.5), "SHOULD": (26, 75.5), "COULD": (5, 18.0)}


def test_steps_6_to_8_days_and_the_fit() -> None:
    k, p = kb(), s001()
    kinds = {d: day_info(k, p, date.fromisoformat(d)) for d in ("2025-08-05", "2025-08-09", "2025-08-30", "2025-09-04", "2025-10-02", "2025-12-01")}
    assert [(x.base, x.semester, x.goal) for x in kinds.values()] == [(180, 90, 90), (300, 150, 150), (300, 300, 0), (300, 300, 0), (300, 0, 300), (300, 0, 300)]
    plan = build_plan(k, p, [], TODAY)
    first = [(e["kind"], e["title"], e["minutes"]) for d in plan["days"][:2] for e in d["entries"]]
    assert first == [
        ("semester", "Chemical Technology · Trace feed preparation, conversion, recovery and recycle on a block diagram", 60),
        ("semester", "Heat Transfer Operations Laboratory · Choose between LMTD and effectiveness-NTU calculations", 30),
        ("extra", "Test out: Lists dictionaries and strings", 15), ("extra", "Test out: Functions and recursion", 15),
        ("extra", "Test out: Input output files and error handling", 15), ("extra", "Test out: Syntax and control flow", 15),
        ("goal", "Reading errors and debugging", 30),
        ("semester", "Heat Transfer Operations Laboratory · Choose between LMTD and effectiveness-NTU calculations", 30),
        ("semester", "Process Instrumentation · Read equipment tags, instrument symbols and signal lines", 60),
        ("goal", "Reading errors and debugging", 30), ("goal", "Writing tests", 60),
    ]
    s = plan["summary"]
    assert plan["status"] == "fits"
    assert (hm(s["goal_minutes"]), hm(s["goal_capacity_minutes"]), hm(s["buffer_minutes"]), s["finish_date"], hm(s["slack_minutes"])) == (
        "201h00", "465h30", "20h10", "2025-12-03", "264h30")
    # the JSON sample
    assert (s["goal_minutes"], s["goal_capacity_minutes"], s["buffer_minutes"], s["slack_minutes"]) == (12060, 27930, 1210, 15870)
    assert plan["days"][0]["entries"][0] == {
        "kind": "semester", "course_id": "CH5-01", "module_id": "chemical_technology.flows.analysis", "topic_id": "chemical_technology.flows",
        "course": "Chemical Technology", "title": "Chemical Technology · Trace feed preparation, conversion, recovery and recycle on a block diagram", "minutes": 60,
    }
    g = plan["modules"]["dsa.graphs.shortest_paths"]
    assert (g["minutes"], g["class"], g["first_day"], g["last_day"]) == (150, "MUST", "2025-08-26", "2025-08-28")
    rc = plan["rule_checks"][0]
    assert (rc["term_id"], rc["credits"], rc["max"], rc["status"]) == ("2025-odd", 57, 75, "ok")


def test_missed_work_offers_both_choices() -> None:
    k, p = kb(), s001()
    base = build_plan(k, p, [], TODAY)
    stop = TODAY + timedelta(days=10)  # follows the roadmap for ten days, passing the four test-outs, then nothing for three
    done = sorted((m["last_day"], mid) for mid, m in base["modules"].items() if date.fromisoformat(m["last_day"]) < stop)
    events = [{"type": "finished", "module_id": mid, "at": f"{d}T20:00:00", "seq": i} for i, (d, mid) in enumerate(done)]
    for i, (tid, t) in enumerate(sorted(base["extra_tasks"].items())):
        at = f"{t['last_day']}T19:00:00"
        events += [
            {"type": "test_out", "topic_id": t["topic_id"], "task_id": tid, "level": 2, "passed": True, "at": at, "seq": 100 + i},
            {"type": "finished", "task_id": tid, "at": at, "seq": 200 + i},
        ]
    r = replan(k, p, events, stop + timedelta(days=3), base)
    assert len(r["missed"]) == 4
    assert r["shift"]["offered"] and r["shift"]["finish_date"] == "2025-12-04"
    assert r["compress"]["offered"] and r["compress"]["finish_date"] == "2025-12-03"
    cuts = r["compress"]["plan"]["cuts"]
    assert [(c["class"], c["action"], c["minutes_before"], c["minutes_after"]) for c in cuts] == [("COULD", "shortened", 120, 50), ("COULD", "shortened", 240, 100)]


def test_a_hard_date_that_is_too_close() -> None:
    k, p = kb(), s001("2025-10-20")
    full = build_plan(k, p, [], TODAY)
    assert full["status"] == "does_not_fit" and round(full["summary"]["shortfall_minutes"] / 60) == 84
    assert fit_options(k, p, [], TODAY) == {"more_minutes_per_day": 150, "later_date": "2025-12-07"}
    c = build_plan(k, p, [], TODAY, mode="compress")
    assert c["status"] == "fits" and hm(c["summary"]["goal_minutes"]) == "116h50" and len(c["modules"]) == 53
    assert c["summary"]["finish_date"] == "2025-10-10"
    assert Counter(x["action"] for x in c["cuts"]) == {"dropped": 24, "shortened": 7} and all(x["class"] != "MUST" for x in c["cuts"])
    assert sum(1 for m in c["modules"].values() if m["class"] == "MUST") == 46
    later = TODAY + timedelta(days=21)  # three weeks in with nothing done: neither choice is offered
    r = replan(k, p, [], later, full)
    assert not (r["shift"] or {}).get("offered") and not (r["compress"] or {}).get("offered")
    assert fit_options(k, p, [], later) == {"more_minutes_per_day": 300, "later_date": "2025-12-15"}


def test_neighbouring_one_shots_merge() -> None:
    k, p = kb(), s001("2025-11-27")
    c = build_plan(k, p, [], TODAY, mode="compress")
    cuts = {x["module_id"]: (x["action"], x["minutes_after"]) for x in c["cuts"]}
    assert cuts["discrete_maths.sets_relations_functions.learn"] == ("shortened", 155)
    assert cuts["discrete_maths.sets_relations_functions.practise"] == ("shortened", 60)
    both = ["discrete_maths.sets_relations_functions.learn", "discrete_maths.sets_relations_functions.practise"]
    parts = [e["minutes"] for d in c["days"] for e in d["entries"] if e["kind"] == "one_shot" and e.get("modules") == both]
    assert sum(parts) == 215 and len(parts) == 3  # one entry for both, placed over three days


def test_answers_on_graphs() -> None:
    from datetime import datetime

    from tests.test_evidence import answers

    k, p = kb(), s001()
    graphs = [m.module_id for m in k.chain["dsa.graphs"]]
    assert [(k.modules[m].level, k.modules[m].minutes) for m in graphs] == [(2, 150), (3, 150), (3, 120), (3, 120)]
    base = build_plan(k, p, [], TODAY)
    t0 = datetime(2025, 8, 4, 9)

    def gone(events: list[dict]) -> list[str]:
        plan = build_plan(k, p, events, TODAY)
        return [m for m in graphs if m in base["modules"] and m not in plan["modules"]]

    assert gone(answers("dsa.graphs", "CCC", start=t0, source="diagnostic")) == graphs[:1]  # provisional: 2.5 h less
    assert gone(answers("dsa.graphs", "CCCC", start=t0)) == []  # multiple choice alone does not master it
    both = answers("dsa.graphs", "CCCC", start=t0) + answers("dsa.graphs", "C", start=t0 + timedelta(hours=1), kind="practical")
    assert gone(both) == graphs  # mastered at level 3: 9 hours less
    recursion = "programming.functions_recursion.recursion_call_stack"
    done = [{"type": "finished", "module_id": recursion, "at": "2025-08-04T08:00:00", "seq": 0}]
    plan = build_plan(k, p, done + answers("dsa.graphs", "WWW", start=t0), TODAY)
    assert plan["modules"][recursion]["kind"] == "review"
    assert plan["modules"][recursion]["last_day"] < plan["modules"][graphs[0]]["first_day"]
