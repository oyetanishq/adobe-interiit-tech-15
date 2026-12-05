import json
from pathlib import Path

import pytest
import yaml

from qgen.backends import LocalSandbox
from qgen.export import export_all
from qgen.ingest import build_packs, split_passages
from qgen.pipeline import Driver, run_plans, run_slots
from qgen.runner import run_job
from qgen.state import State

from .fake_llm import FakeLLM

SKILLS = {("aiml", "model_evaluation_selection"), ("sde", "databases_and_sql")}


def test_split_passages_tracks_headings_and_lines():
    text = "---\ntitle: x\n---\n# Intro\n\n" + "word " * 100 + "\n\n## Part two\n\n" + "more text here. " * 20
    passages = split_passages(text, limit=300)
    assert passages[0]["title"] == "Intro" and passages[0]["start"] == 4
    assert any(p["title"] == "Part two" for p in passages)
    assert all(len(p["text"]) <= 300 + 20 for p in passages)


def test_runner_reports_timeouts_and_collects_files():
    slow = run_job({"script": "while True: pass", "timeout": 1})
    assert slow["timed_out"] and not slow["ok"]
    done = run_job({"script": "open('o.txt','w').write(input())", "stdin": "hi\n", "collect": ["o.txt"]})
    assert done["ok"] and done["files"]["o.txt"] == "hi"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    work = tmp_path_factory.mktemp("work")
    out = tmp_path_factory.mktemp("out")
    packs = {(p["track"], p["skill_id"]): p for p in build_packs(work, skills={s for _, s in SKILLS},
                                                                 log=lambda *a: None)
             if (p["track"], p["skill_id"]) in SKILLS}
    state = State(work / "build.sqlite3")
    llm = FakeLLM()
    driver = Driver(llm, LocalSandbox(), state, log=lambda *a: None)
    run_plans(driver, state, packs, log=lambda *a: None)
    run_slots(driver, state, packs, log=lambda *a: None)
    summary = export_all(state, packs, out, log=lambda *a: None)
    yield state, out, summary, llm
    state.close()


def test_every_slot_is_approved_after_repairs(built):
    state, _, summary, llm = built
    slots = state.slots()
    assert len(slots) == 32
    assert {s["status"] for s in slots} == {"approved"}, [(s["id"], s["defects"]) for s in slots
                                                          if s["status"] != "approved"]
    assert summary == {"items": 32, "needs_review": 0, "failed": 0}
    # Repaired on the second draft: the planted MCQ and code defects, and the reviewer's rejection.
    repaired = {s["id"].split("-")[0] + "-" + s["level"] for s in slots if s["attempts"] == 2}
    assert repaired == {"mcq-L1", "code-L2", "manual-L3"}
    assert sum(s["attempts"] == 2 for s in slots) == 6
    # The always-failing MCQ was redesigned once, kept its id, and then passed.
    redesigned = [s for s in slots if s["replacements"]]
    assert [s["id"].endswith("l3-04") for s in redesigned] == [True, True]
    assert all("replacement scenario" in s["spec"]["scenario"] for s in redesigned)
    # A solver that returns garbage is retried and never counts against the item.
    assert all(s["flags"] == [] for s in slots if s["format"] == "code")
    assert all("review" in s["result"] for s in slots)
    per_level = {(s["skill_id"], s["level"], s["kind"]) for s in slots}
    assert len(per_level) == 12


def test_slot_counts_per_level(built):
    state, *_ = built
    for skill in ("model_evaluation_selection", "databases_and_sql"):
        slots = state.slots(skills=[skill])
        for level, tasks in (("L1", 1), ("L2", 2), ("L3", 1)):
            in_level = [s for s in slots if s["level"] == level]
            assert sum(s["kind"] == "mcq" for s in in_level) == 4
            assert sum(s["kind"] == "task" for s in in_level) == tasks


def test_template_files(built):
    state, out, *_ = built
    bank = out / "bank"
    index = json.loads((bank / "index.json").read_text())
    assert len(index) == 32
    for entry in index:
        assert (bank / entry["statement"]).is_file() and (bank / entry["metadata"]).is_file()
        if entry["spec"]:
            assert (bank / entry["spec"]).is_file()

    mcq = next(e for e in index if e["software"] == "mcq")
    folder = bank / Path(mcq["metadata"]).parent
    meta = yaml.safe_load((folder / "question.yaml").read_text())
    answer = yaml.safe_load((folder / "answer.yaml").read_text())
    assert [o["id"] for o in meta["options"]] == ["A", "B", "C", "D"]
    assert answer["correct_option_id"] in "ABCD"
    assert meta["topic"] in ("model_evaluation_selection", "databases_and_sql")

    code = next(e for e in index if e["software"] == "code")
    folder = bank / Path(code["metadata"]).parent
    assert len(list((folder / "cases/basic").glob("*.in"))) == 6
    assert (folder / "reference/solution.py").is_file()
    assert yaml.safe_load((folder / "challenge.yaml").read_text())["languages"] == ["python"]

    nb = next(e for e in index if e["software"] == "notebook")
    folder = bank / Path(nb["metadata"]).parent
    assert (folder / "expected/by_group.csv").read_text().startswith("group,amount")
    challenge = yaml.safe_load((folder / "challenge.yaml").read_text())
    assert challenge["engine"]["extract"] == ["total", "by_group"]
    assert sum(r["marks"] for r in challenge["rubric"]) == 100
    total_rule = next(r for r in challenge["rubric"] if r["id"] == "total")
    assert total_rule["expected"] == 6.75

    sql = next(e for e in index if e["software"] == "sql")
    folder = bank / Path(sql["metadata"]).parent
    assert (folder / "expected/hidden.csv").read_text() == "n,total\n3,30.13\n"
    assert (folder / "starter/orders.csv").is_file()

    manual = next(e for e in index if e["software"] == "manual")
    marking = yaml.safe_load((bank / Path(manual["metadata"]).parent / "marking.yaml").read_text())
    assert marking["status"] == "draft" and marking["criteria"][0]["checks"][0]["id"] == "choice.named"


def test_json_has_solutions(built):
    _, out, *_ = built
    skill = json.loads((out / "json/aiml/model_evaluation_selection.json").read_text())
    assert len(skill["items"]) == 16
    for item in skill["items"]:
        assert item["solution"], item["id"]
        assert item["generation"]["model"] == "fake-llm"
    mcq = next(i for i in skill["items"] if i["format"] == "mcq")
    assert mcq["verification"]["blind_solves"] == [mcq["solution"]["correct_option_id"]] * 2
    lines = (out / "json/all.jsonl").read_text().splitlines()
    assert len(lines) == 32
    coverage = json.loads((out / "reports/coverage.json").read_text())
    assert all(r["approved"] == 16 for r in coverage)


def test_rerun_uses_the_cache(built):
    state, *_ = built
    llm = FakeLLM()
    driver = Driver(llm, LocalSandbox(), state, log=lambda *a: None)
    packs = {}
    run_plans(driver, state, packs, log=lambda *a: None)
    assert llm.calls == []
