"""My Journey's map (GET /api/me/plan/map): what the student's evidence already covers stays on it, as "known".

Needs the throwaway database (see conftest.py); skipped without it.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest

from api import engine
from api.engine import kb
from api.roadmap import state as roadmap_state
from api.roadmap.evidence import TopicState
from tests.test_plan_consent import _db, student  # noqa: F401 - student is a fixture


def test_a_mastered_topic_the_roadmap_skips_is_on_the_map_as_known(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    uid = student["id"]
    with _db() as db:
        cur = engine.current_plan(db, uid)
        plan = cur["plan"]
        # the first topic of the roadmap: the student masters it ...
        first = next(e["module_id"] for d in plan["days"] for e in d["entries"] if e.get("module_id") in plan.get("modules", {}))
        topic = kb().modules[first].topic_id
        req = kb().variants[engine.settings_row(db, uid)["goal_variant_id"]].required(kb().topics[topic])
        mods = [m.module_id for m in kb().chain[topic] if m.level <= req]
        # ... so the roadmap, rebuilt, no longer schedules its modules
        plan = {
            **plan,
            "modules": {k: v for k, v in plan["modules"].items() if k not in mods},
            "days": [{**d, "entries": [e for e in d["entries"] if e.get("module_id") not in mods]} for d in plan["days"]],
        }
        engine.save_plan(db, uid, plan, "Updated with new evidence (test)")

    when = datetime.now() - timedelta(days=2)
    real = roadmap_state.build_state

    def mastered(*args: Any, **kwargs: Any):
        st = real(*args, **kwargs)
        st.topics[topic] = TopicState(topic, status="mastered", mastered_at=when, checked_at=when)
        st.topic_level[topic] = 3
        return st

    monkeypatch.setattr(roadmap_state, "build_state", mastered)
    r = student["client"].get("/api/me/plan/map")
    assert r.status_code == 200, r.text
    stops = sorted(
        (m for s in r.json()["goal"]["variant"]["skills"] for t in s["topics"] for m in t["modules"]),
        key=lambda m: m["order"],
    )
    known = [m for m in stops if m["kind"] == "known"]
    assert sorted(m["module_id"] for m in known) == sorted(mods)
    assert all(m["status"] == "done" and m["first_day"] == when.date().isoformat() and "your answers show level 3" in m["note"] for m in known)
    # shown before what is still to do, and the first thing left is the one being studied
    assert [m["module_id"] for m in stops[: len(known)]] == [m["module_id"] for m in known]
    assert next(m for m in stops if m["status"] != "done")["status"] == "current"
