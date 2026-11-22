import json

from conftest import GOALS, write_taxonomy
from kb.cli import main


def test_check_passes_on_the_real_files(capsys):
    assert main(["check"]) == 0
    assert "no problems" in capsys.readouterr().out


def test_no_command_runs_while_the_files_have_problems(tmp_path, goals, capsys):
    goals["kind_profiles"]["role"]["weights"]["expert_rating"] = 20
    folder = write_taxonomy(tmp_path, goals)
    assert main(["--taxonomy", str(folder), "run"]) == 1
    assert "the weights of kind role sum to 110, not 100" in capsys.readouterr().err


def test_tiers_and_plan_print_and_run_writes_the_document(tmp_path, capsys):
    folder = write_taxonomy(tmp_path / "taxonomy")
    assert main(["--taxonomy", str(folder), "tiers"]) == 0
    assert "tiers: registry. core 13, specific 1, parked 1" in capsys.readouterr().out
    assert main(["--taxonomy", str(folder), "plan", "--variant", "dev_entry"]) == 0
    out = capsys.readouterr().out
    assert "missing expert_judgement: panel (does not exist yet)" in out and "1 as tables by code, 4 as text by the model" in out

    evidence = tmp_path / "evidence.jsonl"
    evidence.write_text(json.dumps({"evidence_id": "a", "source_id": "curric", "goal_id": "dev", "skill_id": "algo", "stance": "requires", "verified": True, "variants": ["dev_entry"]}) + "\n")
    target = tmp_path / "out" / "profiles.json"
    assert main(["--taxonomy", str(folder), "run", "--evidence", str(evidence), "--out", str(target), "--date", "2026-01-01"]) == 0
    doc = json.loads(target.read_text())
    assert doc["variants"] == {"done": 1, "skipped": 5, "failed": 0} and doc["generated_at"] == "2026-01-01"
    assert len(GOALS["goals"]) == len(doc["goals"])

    evidence.write_text('{"evidence_id": "a", "source_id": "nowhere", "goal_id": "dev"}\n')
    assert main(["--taxonomy", str(folder), "run", "--evidence", str(evidence)]) == 1
