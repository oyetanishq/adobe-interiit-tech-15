"""The steps that run offline: the bank gate, edge proposals, the LLM baselines, the evaluation and the CLI.
Model calls are replaced by a stand-in function, so nothing here needs a model or a network."""

import json
from datetime import date
from pathlib import Path

from recmodel2 import baselines, evaluate, gate, propose
from recmodel2.cli import main
from recmodel2.llm import parse_json

from .conftest import ROOT, TODAY, V1_SEED


def test_gate_scores_and_holds(graph, tmp_path):
    items = sorted(graph.items.values(), key=lambda it: it.item_id)
    gate.export(items, tmp_path)
    shown = [json.loads(line) for line in (tmp_path / "closed_book_input.jsonl").read_text().splitlines()]
    assert all(set(r) == {"item_id", "stem", "options"} for r in shown)  # the closed-book judge sees no key and no quote

    support = [{"item_id": it.item_id, "supported": n != 0, "reason": "test", "judge": "t"} for n, it in enumerate(items)]
    closed = [{"item_id": it.item_id, "picked": 1 if n == 1 else it.answer, "judge": "t"} for n, it in enumerate(items)]
    gate.write_judgements(tmp_path, support, closed)
    result = gate.report(items, graph.passages, gate.load_judgements(tmp_path))
    assert result["code_problems"] == []
    assert result["citation_recall"] == round(7 / 8, 4) == result["citation_precision"]
    assert result["key_agreement"] == round(7 / 8, 4)
    assert set(result["held"]) == {items[0].item_id, items[1].item_id}
    assert result["served"] == 6


def test_a_held_question_is_never_served(tmp_path):
    import shutil

    from recmodel2.graph import build_graph, load_graph

    from .conftest import write_bank

    seed = tmp_path / "seed"
    seed.mkdir()
    shutil.copy(ROOT / "seed" / "calendar.json", seed / "calendar.json")
    write_bank(seed)
    gate.write_judgements(seed / "quiz" / "judgements", [{"item_id": "dsa.hashing.L2.q01", "supported": False, "reason": "off topic", "judge": "t"}], [])
    info = build_graph(tmp_path / "kg.sqlite", V1_SEED, seed)
    g = load_graph(tmp_path / "kg.sqlite")
    assert info["questions"] == 8 and info["questions_held"] == 1
    assert g.count("dsa.hashing", 2) == 7 and "dsa.hashing.L2.q01" not in g.by_topic_level[("dsa.hashing", 2)]
    assert g.items["dsa.hashing.L2.q01"].status == "held"


def test_model_judge_records_only_what_it_can_read(graph):
    items = sorted(graph.items.values(), key=lambda it: it.item_id)[:3]
    replies = iter(['{"supported": true, "reason": "stated"}', '{"picked": 0}', "not json at all", '```json\n{"picked": 2}\n```', '{"supported": false, "reason": "no"}', '{"picked": 9}'])
    support, closed = gate.judge_with_model(items, lambda system, user: next(replies), "stub")
    assert [r["supported"] for r in support] == [True, False]  # the unreadable reply is not a pass
    assert [r["picked"] for r in closed] == [0, 2]  # 9 is not an option
    assert parse_json('Here it is: {"a": 1} thanks') == {"a": 1}


def test_edge_proposals_come_with_checked_quotes_and_never_block(graph, tmp_path):
    catalogue = tmp_path / "catalogue"
    catalogue.mkdir()
    (catalogue / "modules.csv").write_text(
        "module_id, resource_id, position, title, objectives, key_terms, abstract\n"
        "c1-1, c1, 1, Big-O notation, count steps, , \n"
        "c1-2, c1, 2, Hash tables, use a hash map, , \n"
        "c2-1, c2, 1, Asymptotic analysis, Big-O notation again, , \n"
        "c2-2, c2, 2, Hashing, Hash tables and sets, , \n"
    )
    (catalogue / "module_topics.csv").write_text(
        "module_id,topic_id,level_reached,quoted_span,status,annotators\n"
        "c1-1,dsa.complexity,2,Big-O notation,proposed,t\n"
        "c1-2,dsa.hashing,2,Hash tables,proposed,t\n"
        "c2-1,dsa.complexity,2,Big-O notation,proposed,t\n"
        "c2-2,dsa.hashing,2,Hash tables,proposed,t\n"
        "c2-2,dsa.graphs,2,words that are not in the lesson,proposed,t\n"
    )
    rows = propose.temporal(graph, catalogue)
    assert [(r["topic"], r["needs"], r["support"], r["status"]) for r in rows] == [("dsa.hashing", "dsa.complexity", "2 of 2 courses", "proposed")]
    assert "Big-O notation" in rows[0]["quote"] and "Hash tables" in rows[0]["quote"]

    evidence = {("dsa.hashing", "dsa.complexity"): "We assume Big-O notation from last week when analysing hash tables."}
    yes = propose.judge_with_model(rows, evidence, lambda s, u: '{"relation": "depends_on", "confidence": 0.9, "justification": "assumed", "quote": "We assume Big-O notation from last week"}')
    assert len(yes) == 1 and yes[0]["quote"].startswith("We assume")
    made_up = propose.judge_with_model(rows, evidence, lambda s, u: '{"relation": "depends_on", "confidence": 0.9, "justification": "x", "quote": "a quote that is not in the evidence"}')
    assert made_up == []

    out = tmp_path / "proposed_edges.csv"
    propose.write(out, rows)
    text = out.read_text().replace("proposed", "approved", 1) if False else out.read_text()
    assert "dsa.hashing,dsa.complexity,2,proposed" in text
    # a person's decision survives the next run of the proposer
    out.write_text(text.replace("dsa.hashing,dsa.complexity,2,proposed", "dsa.hashing,dsa.complexity,2,rejected"))
    propose.write(out, rows)
    assert "dsa.hashing,dsa.complexity,2,rejected" in out.read_text()


def test_llm_baselines_are_scored_by_the_same_checker(graph, profile):
    from recmodel.build import covered_now, goal_items
    from recmodel.state import build_state

    kb = graph.kb
    good, _ = goal_items(kb, kb.variants["sde_entry_level"], build_state(kb, profile, []), covered_now(kb, profile, TODAY))
    order = [it.module_id for it in good]
    perfect = baselines.score(graph, profile, TODAY, order)
    assert perfect["valid"] and perfect["wanted_modules_covered"] == 1.0

    replies = iter(
        [
            '{"reasoning": "duties, skills, levels", "gap": [{"skill_id": "dsa", "level": 3}]}',
            json.dumps({"modules": order[:5]}),
            '{"feedback": "too slow at the start"}',
            json.dumps({"modules": list(reversed(order)) + ["dsa.made_up.module", "programming.syntax_control_flow.variables_types"]}),
        ]
    )
    listed = baselines.genmentor_style(graph, profile, TODAY, lambda system, user: next(replies))
    bad = baselines.score(graph, profile, TODAY, listed)
    assert not bad["valid"]
    assert bad["unknown_ids"] == 1 and bad["prerequisite_problems"] > 0 and bad["already_shown"] >= 1
    assert baselines.direct(graph, profile, TODAY, lambda system, user: json.dumps({"modules": order[:3]})) == order[:3]


def test_evaluation_runs_and_v2_catches_wrong_claims(graph, profile):
    systems = {k: evaluate.SYSTEMS[k] for k in ("v2 without the solver", "v1")}
    result = evaluate.run(graph, profile, TODAY, count=2, systems=systems)
    assert result["mix"] == {"low": 1, "average": 1, "high": 0}
    v2, v1 = result["summary"]["v2 without the solver"], result["summary"]["v1"]
    assert v2["valid_plans_share"] == 1.0 and v1["valid_plans_share"] == 1.0
    assert v2["false_claims_caught"] == "3 of 3" and v1["false_claims_caught"] == "0 of 3"
    assert v2["mean_true_accuracy"] > v1["mean_true_accuracy"]
    assert "| Measure |" in evaluate.markdown(result)
    again = evaluate.run(graph, profile, TODAY, count=2, systems={"v1": evaluate.SYSTEMS["v1"]})
    assert again["summary"]["v1"] == v1  # the simulation is repeatable


def test_cli_builds_plans_and_verifies(tmp_path, capsys):
    graph_path = str(tmp_path / "kg.sqlite")
    base = ["--graph", graph_path, "--seed", str(ROOT / "seed"), "--v1-seed", str(V1_SEED)]
    assert main(base + ["build"]) == 0
    student = str(ROOT / "seed" / "students" / "S001.json")
    plan_path = str(tmp_path / "plan.json")
    assert main(base + ["plan", "--student", student, "--today", "2025-08-04", "--out", plan_path]) == 0
    assert main(base + ["verify", "--student", student, "--plan", plan_path]) == 0
    assert "passes" in capsys.readouterr().out
    plan = json.loads(Path(plan_path).read_text())
    assert plan["engine"] == "recmodel2" and plan["today"] == date(2025, 8, 4).isoformat()


def test_model_written_questions_go_through_the_same_checks(graph):
    from recmodel2 import quizgen

    passage = graph.passages["Hash_table#p0"]
    good = {"stem": "What does a hash function compute in a hash table?", "options": ["an index into the buckets", "a sorted order", "a call stack", "a checksum of the file"], "answer": 0, "passage_id": passage.passage_id, "quote": "uses a hash function to compute an index into an array of buckets"}
    invented = dict(good, stem="Which structure keeps its keys in sorted order at all times?", quote="a hash table always keeps its keys in sorted order for you")
    reply = json.dumps({"questions": [good, invented, {"stem": "broken"}]})
    kept, dropped = quizgen.write_with_model("dsa.hashing", 2, [passage], lambda system, user: reply, 3, start_at=11)
    assert [it.item_id for it in kept] == ["dsa.hashing.L2.q11"] and kept[0].written_by == "model"
    assert len(dropped) == 2 and any("not in passage" in d for d in dropped)
    assert quizgen.write_with_model("dsa.hashing", 2, [passage], lambda system, user: "sorry", 3) == ([], ["the reply could not be read"])
