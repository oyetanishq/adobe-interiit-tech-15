import json

from kb.evidence import load_evidence


def test_good_records_load_and_bad_ones_are_reported(tmp_path, inputs):
    lines = [
        {"evidence_id": "a", "source_id": "curric", "goal_id": "dev", "skill_id": "algo", "stance": "requires", "verified": True},
        {"evidence_id": "b", "source_id": "postings", "goal_id": "dev", "skill_id": "sql", "count": 4, "total": 10, "variants": ["dev_entry"]},
        {"evidence_id": "b", "source_id": "nowhere", "goal_id": "dev"},
        {"evidence_id": "c", "source_id": "curric", "goal_id": "dev", "stance": "loves", "variants": ["civil_exam"]},
        {"evidence_id": "d", "source_id": "curric", "goal_id": "dev", "count": 12, "total": 10},
        {"evidence_id": "e", "source_id": "curric", "goal_id": "dev", "count": 1, "level": 3},
        {"evidence_id": "f", "source_id": "curric", "goal_id": "dev", "colour": "red"},
        {"source_id": "curric", "goal_id": "dev"},
    ]
    path = tmp_path / "evidence.jsonl"
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n\nnot json\n")
    records, wrong = load_evidence(path, inputs)
    assert [(r.evidence_id, r.skill_id, r.variants) for r in records[:2]] == [("a", "algo", ()), ("b", "sql", ("dev_entry",))]
    assert wrong == [
        "evidence.jsonl line 3: evidence_id b is used twice",
        "evidence.jsonl line 3: source nowhere is not in the registry",
        "evidence.jsonl line 4: civil_exam is not a variant of dev",
        "evidence.jsonl line 4: stance loves is not one of requires, prefers, mentions, absent",
        "evidence.jsonl line 5: count must lie between 0 and total",
        "evidence.jsonl line 6: count and total must be given together",
        "evidence.jsonl line 6: level and level_scale must be given together",
        "evidence.jsonl line 7: unknown field colour",
        "evidence.jsonl line 8: no evidence_id",
        "evidence.jsonl line 10: not valid JSON (Expecting value)",
    ]
