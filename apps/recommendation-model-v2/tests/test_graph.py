import json
import shutil

import pytest
from recmodel.build import build_plan as v1_build
from recmodel.build import covered_now, goal_items
from recmodel.kb import KBError, load_kb
from recmodel.state import build_state

from recmodel2.graph import build_graph, load_graph

from .conftest import ROOT, TODAY, V1_SEED, write_bank


def test_graph_loads_as_the_same_knowledge_base_as_v1(graph):
    v1 = load_kb(V1_SEED)
    for name in ("skills", "topics", "modules", "variants", "courses", "course_topics", "units", "terms", "holidays", "prereqs", "dependents", "rules"):
        assert getattr(graph.kb, name) == getattr(v1, name), name
    assert graph.kb.edges == sorted(v1.edges, key=lambda e: (e.src, e.dst))
    # dictionaries come back in seed-file order: v1 breaks some ties by it
    assert list(graph.kb.courses) == list(v1.courses)
    assert {k: v for k, v in graph.kb.policy.items() if k != "v2"} == v1.policy


def test_v1_builds_the_same_roadmap_on_the_graph(graph, profile):
    v1 = load_kb(V1_SEED)
    assert v1_build(graph.kb, profile, [], TODAY)["fingerprint"] == v1_build(v1, profile, [], TODAY)["fingerprint"]


def test_s001_still_needs_77_modules(graph, profile):
    kb = graph.kb
    items, _ = goal_items(kb, kb.variants["sde_entry_level"], build_state(kb, profile, []), covered_now(kb, profile, TODAY))
    assert len(items) == 77
    assert sum(i.minutes for i in items) == 12000


def test_quiz_bank_is_in_the_graph(graph):
    assert graph.count("dsa.hashing", 2) == 8
    item = graph.items["dsa.hashing.L2.q01"]
    assert item.also_topics == ("programming.collections_strings",)
    assert item.quote in graph.passages[item.passage_id].text
    rows = graph.query("SELECT COUNT(*) FROM edges WHERE kind='cites'")
    assert rows[0][0] == 8


def test_prerequisites_by_sql(graph):
    assert graph.prerequisite_topics("dsa.graphs") == [("programming.functions_recursion", 2)]
    assert ("programming.functions_recursion", 2) in graph.prerequisite_topics("dsa.graphs", all_levels_up=True)
    assert graph.prerequisite_topics("programming.syntax_control_flow") == []


def test_a_proposed_edge_never_blocks(tmp_path):
    seed = tmp_path / "seed"
    seed.mkdir()
    shutil.copy(ROOT / "seed" / "calendar.json", seed / "calendar.json")
    (seed / "proposed_edges.csv").write_text(
        "topic, needs, level, status, confidence, source, quote, support\n"
        "dsa.hashing, dsa.complexity, 2, proposed, 0.8, test, hashing after complexity, 3 of 4\n"
    )
    build_graph(tmp_path / "kg.sqlite", V1_SEED, seed)
    g = load_graph(tmp_path / "kg.sqlite")
    assert all(not (e.dst == "dsa.hashing" and e.src == "dsa.complexity") for e in g.kb.edges)
    assert [(p["topic"], p["needs"], p["status"]) for p in g.proposed] == [("dsa.hashing", "dsa.complexity", "proposed")]
    assert g.prerequisite_topics("dsa.hashing") == [("programming.collections_strings", 2)]

    # once a person approves it, it blocks
    (seed / "proposed_edges.csv").write_text(
        "topic, needs, level, status, confidence, source, quote, support\n"
        "dsa.hashing, dsa.complexity, 2, approved, 0.8, test, hashing after complexity, 3 of 4\n"
    )
    build_graph(tmp_path / "kg.sqlite", V1_SEED, seed)
    g = load_graph(tmp_path / "kg.sqlite")
    assert any(e.dst == "dsa.hashing" and e.src == "dsa.complexity" for e in g.kb.edges)


def test_a_broken_quiz_bank_is_rejected(tmp_path):
    seed = tmp_path / "seed"
    seed.mkdir()
    shutil.copy(ROOT / "seed" / "calendar.json", seed / "calendar.json")
    write_bank(seed)
    path = seed / "quiz" / "items" / "dsa.hashing.jsonl"
    lines = path.read_text().splitlines()
    bad = json.loads(lines[0])
    bad["quote"] = "words that are not anywhere in the passage at all"
    path.write_text("\n".join([json.dumps(bad)] + lines[1:]) + "\n")
    with pytest.raises(KBError) as err:
        build_graph(tmp_path / "kg.sqlite", V1_SEED, seed)
    assert err.value.code == "BAD_QUIZ_BANK"


def test_same_seed_gives_the_same_graph(seed_dir, tmp_path):
    a = build_graph(tmp_path / "a.sqlite", V1_SEED, seed_dir)
    b = build_graph(tmp_path / "b.sqlite", V1_SEED, seed_dir)
    assert a["content_hash"] == b["content_hash"]
