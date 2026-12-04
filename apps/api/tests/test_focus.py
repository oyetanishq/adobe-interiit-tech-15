"""Focus on one topic now: it and what it needs first move to the front of the roadmap, the rest keeps its order
behind them, and compress never cuts it. Pure engine, on the fixture catalogue."""

from __future__ import annotations

from typing import Any

from api.engine import kb
from api.roadmap.build import build_plan
from api.roadmap.verify import verify
from tests.test_evidence import TODAY, profile
from tests.test_several_goals import two_goals

FOCUS = "system_design.design_walkthroughs"  # a COULD topic near the end of the fixture roadmap


def order(plan: dict) -> list[str]:
    """Goal modules in the order they are first placed."""
    seen: list[str] = []
    for d in plan["days"]:
        for e in d["entries"]:
            for mid in e.get("modules") or ([e["module_id"]] if e.get("module_id") else []):
                if mid in plan["modules"] and mid not in seen:
                    seen.append(mid)
    return seen


def needs(mid: str) -> set[str]:
    out, stack = set(), [mid]
    while stack:
        for p in kb().prereqs[stack.pop()]:
            if p not in out:
                out.add(p)
                stack.append(p)
    return out


def focused(p: dict[str, Any], focus: str = FOCUS) -> dict[str, Any]:
    return {**p, "focus": focus}


def test_the_focus_and_what_it_needs_come_first() -> None:
    before = build_plan(kb(), profile(), [], TODAY)
    p = focused(profile())
    plan = build_plan(kb(), p, [], TODAY)
    assert verify(kb(), p, [], plan) == []
    front = {mid for mid, m in plan["modules"].items() if m.get("focus")}
    mine = {mid for mid in front if kb().modules[mid].topic_id == FOCUS}
    assert mine and front == mine | {x for mid in mine for x in needs(mid) if x in plan["modules"]}
    seq = order(plan)
    assert set(seq[: len(front)]) == front, "the focus set is not at the front"
    # everything else keeps the order it had
    rest = [m for m in order(before) if m not in front]
    assert [m for m in seq if m not in front] == rest
    assert set(plan["modules"]) == set(before["modules"])  # the same work, only moved
    assert plan["focus"] == {"topic_id": FOCUS, "modules": len(mine), "done": False}


def test_no_focus_leaves_the_roadmap_as_it_was() -> None:
    a, b = build_plan(kb(), profile(), [], TODAY), build_plan(kb(), profile(), [], TODAY)
    assert "focus" not in a and a["fingerprint"] == b["fingerprint"]
    assert not any("focus" in m for m in a["modules"].values())


def test_compress_never_cuts_the_focus() -> None:
    p = focused(profile())
    p["goal"]["hard_date"] = "2025-10-31"
    p["mode"] = "compress"
    plan = build_plan(kb(), p, [], TODAY, mode="compress")
    assert plan["cuts"], "the date should force cuts, or the test proves nothing"
    assert all(kb().modules[c["module_id"]].topic_id != FOCUS for c in plan["cuts"])
    assert all(m["form"] == "full" for m in plan["modules"].values() if m.get("focus"))
    assert verify(kb(), p, [], plan) == []
    # without the focus the same date cuts it
    q = {**p}
    q.pop("focus")
    unfocused = build_plan(kb(), q, [], TODAY, mode="compress")
    assert any(kb().modules[c["module_id"]].topic_id == FOCUS for c in unfocused["cuts"])


def test_a_focus_goes_before_the_goals_lanes() -> None:
    p = focused(two_goals())
    plan = build_plan(kb(), p, [], TODAY)
    assert verify(kb(), p, [], plan) == []
    front = {mid for mid, m in plan["modules"].items() if m.get("focus")}
    assert front and set(order(plan)[: len(front)]) == front


def test_a_finished_focus_is_done() -> None:
    p = focused(profile())
    plan = build_plan(kb(), p, [], TODAY)
    mine = [mid for mid, m in plan["modules"].items() if m.get("focus") and kb().modules[mid].topic_id == FOCUS]
    events = [{"type": "finished", "module_id": mid, "at": "2025-08-04T09:00:00"} for mid in sorted(set(mine) | {x for m in mine for x in needs(m)})]
    after = build_plan(kb(), p, events, TODAY)
    assert after["focus"]["done"] and after["focus"]["modules"] == 0
