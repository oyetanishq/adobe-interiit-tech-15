"""Shared topics (docs/roadmap/shared-skills.md): one SQL and one Python for every domain, aliases for the old ids, head
starts on related topics, and circles matching on them. Pure engine tests on the seed; no database."""

from __future__ import annotations

import pytest

from api import circles
from api.engine import kb
from api.roadmap import tracks as T
from api.roadmap.build import build_plan
from api.roadmap.state import build_state
from api.shared_topics import rewrite
from tests.test_evidence import T0, TODAY, answers, profile

SQL = "core_data.sql_querying"
PY = "core_programming.python_basics"
OLD_SQL = "aiml_python_data.sql_databases"
OLD_PY_SDE = "sde_programming.python_core_programming"
SDE_DB = "sde_systems_and_databases.databases_and_sql"

needs_core = pytest.mark.skipif("core" not in kb().shared_domains, reason="the seed has no core folder (run scripts/apply_shared_topics.py)")


@needs_core
def test_core_is_shared_not_a_domain_to_pick() -> None:
    k = kb()
    assert "core" not in k.domains
    assert k.topic_domain[SQL] == "core" and k.topic_domain[PY] == "core"
    for d in ("sde", "aiml", "cbf", "chemical"):
        assert k.in_domain(SQL, d)
    assert not k.in_domain(SDE_DB, "aiml")


@needs_core
def test_old_ids_resolve_and_are_gone_from_the_catalogue() -> None:
    k = kb()
    assert k.resolve(OLD_SQL) == SQL and k.resolve(OLD_PY_SDE) == PY
    assert OLD_SQL not in k.topics and OLD_PY_SDE not in k.topics
    assert k.resolve(SQL) == SQL
    # SDE's Python modules are the shared chain (same ids); P4E's basics modules point at the one at the same point
    assert all(m.module_id.startswith("sde_programming.") for m in k.chain[PY])
    old_mod = next(o for o in k.aliases if o.startswith("aiml_python_data.python_programming."))
    assert k.modules[k.resolve(old_mod)].topic_id == PY
    # AI-ML keeps the rest of P4E as its own topic, which now needs Python basics first
    assert "aiml_python_data.python_programming" in k.topics
    assert any(e.src == PY and e.dst == "aiml_python_data.python_programming" for e in k.edges)


@needs_core
def test_both_domains_plan_the_same_shared_topics() -> None:
    aiml = kb().variants["aiml:foundations"].only_topics
    sde_backend = kb().variants["sde:foundations+backend"].only_topics
    assert PY in aiml and PY in sde_backend
    assert {SQL, SDE_DB} <= sde_backend, "SDE's database internals need SQL querying first"


@needs_core
def test_sql_mastered_on_aiml_is_not_planned_again_for_sde() -> None:
    """The SQL pilot's acceptance test: an AI-ML student who mastered SQL adds an SDE goal; SQL is not relearned."""
    mastered = answers(SQL, "CCCCCC") + answers(SQL, "CC", start=T0.replace(hour=11), kind="practical")
    state = build_state(kb(), profile("sde:foundations+backend"), mastered)
    assert state.status(SQL) == "mastered"
    fresh = build_plan(kb(), profile("sde:foundations+backend"), [], TODAY)
    after = build_plan(kb(), profile("sde:foundations+backend"), mastered, TODAY)
    sql_modules = {m.module_id for m in kb().chain[SQL]}
    assert sql_modules & set(fresh["modules"]), "without evidence SQL is planned"
    assert not sql_modules & set(after["modules"]), "mastered on AI-ML, so SDE does not plan it again"
    assert {m.module_id for m in kb().chain[SDE_DB]} & set(after["modules"]), "SDE's own internals are still planned"


@needs_core
def test_a_mastered_topic_gives_a_head_start_on_a_related_one() -> None:
    other = "chemical_computing.python_programming"
    assert other in kb().related[PY] and PY in kb().related[other]
    done = answers(PY, "CCCCCC") + answers(PY, "CC", start=T0.replace(hour=11), kind="practical")
    state = build_state(kb(), profile("chemical:foundations"), done)
    assert state.status(PY) == "mastered"
    ts = state.topics[other]
    assert ts.status == "provisional" and ts.basis == "related"
    assert other in state.skip_first
    # a wrong answer on the related topic ends the head start
    wrong = done + answers(other, "W", start=T0.replace(hour=12))
    assert build_state(kb(), profile("chemical:foundations"), wrong).topics[other].status != "provisional"


@needs_core
def test_learning_is_not_mastery_so_no_head_start() -> None:
    state = build_state(kb(), profile("chemical:foundations"), answers(PY, "CC"))
    assert "chemical_computing.python_programming" not in state.topics


@needs_core
def test_goal_ids_with_old_topics_upgrade_to_canonical_ones() -> None:
    k = kb()
    old = f"sde:foundations;add={OLD_SQL}"
    assert T.upgrade(k, old) == T.make_id(k, "sde", ["foundations"], add=[SQL])
    assert T.upgrade(k, "sde:foundations+backend") == "sde:foundations+backend"
    with pytest.raises(Exception, match="not a topic of aiml"):
        T.make_id(k, "aiml", ["foundations"], add=[SDE_DB])


@needs_core
def test_stored_json_gets_the_new_ids_but_module_ids_are_left_alone() -> None:
    k = kb()
    kept_module = k.chain[SQL][0].module_id  # moved to core with its old id, which starts with the old topic id
    assert kept_module.startswith(OLD_SQL + ".")
    plan = {
        "topics": [OLD_SQL, OLD_PY_SDE],
        "entries": [{"topic_id": OLD_SQL, "module_id": kept_module, "id": f"prove:{OLD_SQL}:1"}],
        "variant_id": f"sde:foundations;add={OLD_SQL}",
        OLD_SQL: {"level": 2},
    }
    out = rewrite(plan, k.aliases)
    assert out["topics"] == [SQL, PY]
    assert out["entries"][0]["topic_id"] == SQL
    assert out["entries"][0]["module_id"] == kept_module
    assert out["entries"][0]["id"] == f"prove:{SQL}:1"
    assert out["variant_id"] == T.upgrade(k, f"sde:foundations;add={OLD_SQL}")
    assert SQL in out


@needs_core
def test_circles_match_on_related_topics_for_less() -> None:
    labels = {f"topic:{PY}": "Python basics", "topic:chemical_computing.python_programming": "Python for engineering"}
    me = {"need": {"topic:chemical_computing.python_programming"}, "offer": set(), "semester": None}
    knows_close = [{"name": "Asha Rao", "offer": {f"topic:{PY}"}, "need": set(), "semester": None}]
    knows_exact = [{"name": "Ravi Menon", "offer": {"topic:chemical_computing.python_programming"}, "need": set(), "semester": None}]
    close = circles.match(me, knows_close, labels)
    exact = circles.match(me, knows_exact, labels)
    assert close["close"] == 1 and close["helps_you"] == 0
    assert 0 < close["score"] < exact["score"]
    assert any(r["kind"] == "close" and "Python basics" in r["text"] for r in close["reasons"])
    pairs = circles.pairs(1, [{"id": 1, **me}, {"id": 2, **knows_close[0]}], labels)
    assert pairs[0]["they_know_close"][0]["via"] == f"topic:{PY}"


@needs_core
def test_every_question_on_a_merged_topic_moved_to_the_shared_one() -> None:
    from api import questions
    from tests.conftest import API

    rows = questions.records(API.parents[1] / "data" / "knowledge_base" / "questions")  # the real bank, not the test bank
    assert not [r["id"] for r in rows if r["topic_id"] in kb().aliases]
    on_sql = [r for r in rows if r["topic_id"] == SQL]
    assert {r["kind"] for r in on_sql} >= {"mcq", "written", "practical"}
    stay = [r["id"] for r in rows if r["topic_id"] == SDE_DB]
    assert "manual-sde-databases-and-sql-l3-01" in stay


@needs_core
def test_shared_resources_keep_where_they_came_from_and_rank_your_domain_first() -> None:
    from api import resources

    mods = [m.module_id for m in kb().chain[PY]]
    froms = {r.from_domain for m in mods for r in kb().resources.get(m, [])}
    assert {"aiml", "sde"} <= froms
    mid = next(m for m in mods if {r.from_domain for r in kb().resources.get(m, [])} >= {"aiml", "sde"})
    assert resources.for_module(mid, domain="sde")[0]["from_domain"] == "sde"
    assert resources.for_module(mid, domain="aiml")[0]["from_domain"] == "aiml"
