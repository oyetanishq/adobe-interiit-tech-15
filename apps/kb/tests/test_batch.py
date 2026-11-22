import json
from dataclasses import replace

import pytest

import kb.batch as batch
from conftest import SCALES, ev, skill, variant, write_taxonomy
from kb.batch import run_batch, unsupported_sentences
from kb.files import load_inputs

ENTRY = ("dev_entry",)


def evidence():
    return [
        # about the whole goal
        ev("c1", "curric", "algo", level="analyse", level_scale="bloom"),
        ev("c2", "curric", "sql", "prefers"),
        ev("o1", "onet", "algo"),
        # about the entry-level variant
        ev("g1", "guides", "algo", document_id="d1", variants=ENTRY, level=3, level_scale="kb"),
        ev("g2", "guides", "algo", document_id="d2", variants=ENTRY),
        ev("g3", "guides", "sql", document_id="d2", variants=ENTRY),
        ev("p1", "postings", "algo", "mentions", count=30, total=1000, variants=ENTRY),
        ev("p2", "postings", "sql", count=400, total=1000, variants=ENTRY),
        ev("p3", "postings", "git", "mentions", count=80, total=1000, variants=ENTRY),
        # about the backend variant, from its own certification syllabus
        ev("k1", "cert", "sql", variants=("dev_backend",), level=4, level_scale="kb"),
        # the exam
        ev("s1", "gate_syllabus", "algo", variants=("dev_exam",)),
        ev("s2", "gate_syllabus", "maths", variants=("dev_exam",)),
        ev("m1", "gate_past_papers", "algo", "mentions", count=60, total=100, variants=("dev_exam",)),
        ev("m2", "gate_past_papers", "maths", "mentions", count=40, total=100, variants=("dev_exam",)),
    ]


def run(inputs, records=None):
    return run_batch(inputs, evidence() if records is None else records, SCALES, generated_at="2026-01-01", skill_names={"algo": "Algorithms"})


def test_every_variant_ends_as_done_or_skipped_with_a_reason(inputs):
    doc = run(inputs)
    assert doc["variants"] == {"done": 3, "skipped": 3, "failed": 0}
    assert [g["goal_id"] for g in doc["goals"]] == ["dev", "civil"]  # file order
    assert [(v["variant_id"], v["run_status"], v.get("run_note")) for v in doc["goals"][0]["variants"]] == [
        ("dev_entry", "done", None),
        ("dev_backend", "done", None),
        ("dev_exam", "done", None),
        ("dev_research", "skipped", "it has no evidence of its own, so the goal's core for its kind applies"),
        ("dev_contest", "skipped", "it has no evidence of its own, so the goal's core for its kind applies"),
    ]
    assert variant(doc, "civil_exam")["run_note"] == "no verified evidence has been collected for it"
    assert (doc["tiers"], doc["generated_at"], doc["taxonomy_version"]) == ("registry", "2026-01-01", "t")


def test_importance_of_the_entry_variant(inputs):
    entry = variant(run(inputs), "dev_entry")
    assert [(s["skill_id"], s["importance"], s["necessity_score"]) for s in entry["skills"]] == [("algo", "MUST", 76), ("sql", "MUST", 75)]
    assert entry["skills"][0]["skill_name"] == "Algorithms"
    assert entry["skills"][0]["dimensions"] == {"explicit_requirement": 100.0, "tested_in_selection": 100.0, "market_prevalence": 2.1}
    assert entry["missing_dimensions"] == ["task_criticality", "expert_rating"]
    assert entry["missing_classes"] == ["expert_judgement"]
    assert entry["below_cutoff"] == ["git"]  # in 8% of postings and nowhere else
    assert (entry["profile_flags"], entry["to_review"]) == (["must_heavy"], 2)


def test_level_and_confidence_of_the_entry_variant(inputs):
    doc = run(inputs)
    algo, sql = skill(doc, "dev_entry", "algo"), skill(doc, "dev_entry", "sql")
    assert (algo["required_proficiency"], algo["proficiency_basis"], algo["flags"]) == (3, "evidence", ["borderline"])
    # 72 by the formula: the label falls to SHOULD in one of four re-runs (without the hiring guides),
    # three of four expected classes have evidence, three of four classes say "requires", three of five records are direct.
    # Nobody has checked the evidence yet, so it is capped at 69.
    assert algo["confidence"] == {"overall": 69, "importance": 69, "proficiency": 69}
    assert (sql["required_proficiency"], sql["proficiency_basis"], sql["flags"]) == (3, "estimated", ["borderline", "estimated_level"])
    assert sql["confidence"] == {"overall": 29, "importance": 67, "proficiency": 29}  # an estimated level is capped at 29

    checked = [replace(e, checked_by="reviewer") for e in evidence()]
    assert skill(run(inputs, checked), "dev_entry", "algo")["confidence"] == {"overall": 72, "importance": 72, "proficiency": 90}


def test_directness_depends_on_the_variant(inputs):
    doc = run(inputs)
    seen = {e["evidence_id"]: e["directness"] for e in skill(doc, "dev_entry", "algo")["evidences_supported"]}
    assert seen == {"c1": "generic", "g1": "direct", "g2": "direct", "o1": "adjacent", "p1": "direct"}  # o1 is from another region
    core = next(c for c in doc["goals"][0]["cores"] if c["kind"] == "role")
    assert {e["evidence_id"]: e["directness"] for e in core["skills"][0]["evidences_supported"]} == {"c1": "direct", "o1": "adjacent"}


def test_what_each_record_supports_is_listed(inputs):
    by_id = {e["evidence_id"]: e for e in skill(run(inputs), "dev_entry", "algo")["evidences_supported"]}
    assert by_id["g1"] == {"evidence_id": "g1", "source_id": "guides", "class": "selection_standard", "stance": "requires",
                           "directness": "direct", "supports": ["relevance", "importance", "level"], "locator": "", "quote": None}
    assert by_id["c1"]["supports"] == ["relevance", "importance", "level"] and by_id["p1"]["supports"] == ["relevance", "importance"]


def test_a_must_needs_a_direct_strong_requirement_and_a_second_class(inputs):
    doc = run(inputs)
    assert "needs_corroboration" not in skill(doc, "dev_entry", "algo")["flags"]
    # the backend variant has only goal-wide evidence and one certification syllabus: nothing direct from a strong class
    assert "needs_corroboration" in skill(doc, "dev_backend", "algo")["flags"]
    assert "needs_corroboration" in skill(doc, "dev_backend", "sql")["flags"]
    # an official syllabus is a defining source and passes alone
    assert skill(doc, "dev_exam", "algo")["flags"] == []  # its level comes from the goal-wide curriculum record
    assert skill(doc, "dev_exam", "maths")["flags"] == ["estimated_level"]


def test_the_exam_variant_is_ranked_by_marks(inputs):
    exam = variant(run(inputs), "dev_exam")
    assert [(s["skill_id"], s["importance"], s["necessity_score"], s["dimensions"]) for s in exam["skills"]] == [
        ("algo", "MUST", 100, {"marks_share": 60.0}),
        ("maths", "MUST", 67, {"marks_share": 40.0}),
    ]


def test_a_variant_far_from_its_goals_core_is_flagged(inputs):
    doc = run(inputs)
    core = next(c for c in doc["goals"][0]["cores"] if c["kind"] == "role")
    assert [(s["skill_id"], s["importance"], s["required_proficiency"]) for s in core["skills"]] == [("algo", "MUST", 3), ("sql", "SHOULD", 2)]
    backend_sql = skill(doc, "dev_backend", "sql")
    assert (backend_sql["importance"], backend_sql["required_proficiency"]) == ("MUST", 4)  # two levels above the core
    assert "inconsistent_with_core" in backend_sql["flags"]
    assert "inconsistent_with_core" not in skill(doc, "dev_entry", "sql")["flags"]
    assert [c["run_status"] for c in doc["goals"][0]["cores"]] == ["done", "skipped", "skipped", "skipped"]  # one core per kind


def test_a_skill_with_one_class_behind_it_is_flagged_and_capped(inputs):
    doc = run(inputs, evidence() + [ev("k9", "cert", "rust")])
    assert "rust" not in [s["skill_id"] for s in variant(doc, "dev_entry")["skills"]]  # the certification is not read for this variant
    rust = skill(doc, "dev_backend", "rust")
    assert rust["flags"] == ["needs_corroboration", "under_researched", "estimated_level"]
    assert rust["confidence"]["importance"] == 47  # under the cap of 49 for a single class


def test_unverified_and_unmatched_records_are_not_scored(inputs):
    extra = [ev("u1", "guides", "git", variants=ENTRY, verified=False), ev("u2", "guides", None, variants=ENTRY)]
    assert run(inputs, evidence() + extra) == run(inputs)


def test_every_sentence_of_a_reason_cites_evidence_of_its_row(inputs):
    doc = run(inputs)
    rows = [s for g in doc["goals"] for v in g["variants"] for s in v["skills"]]
    assert len(rows) == 6
    for row in rows:
        assert unsupported_sentences(row["reason"], {e["evidence_id"] for e in row["evidences_supported"]}) == [], row["reason"]
    algo = skill(doc, "dev_entry", "algo")
    assert algo["reason"].startswith("Supported by 4 source classes: curriculum standard, job postings, occupational framework, selection standard [c1][p1][o1][g1].")
    assert algo["reason"].endswith("Level 3 is set by curriculum standard, selection standard [c1][g1].")
    assert unsupported_sentences("It matters. Guides require it [g1].", {"g1"}) == ["It matters."]
    assert unsupported_sentences("Guides require it [zz].", {"g1"}) == ["Guides require it [zz]."]


def test_one_variant_failing_does_not_stop_the_batch(inputs, monkeypatch):
    real = batch.build_profile

    def broken(inputs, kind, variant_id, *rest):
        if variant_id == "dev_backend":
            raise RuntimeError("boom")
        return real(inputs, kind, variant_id, *rest)

    monkeypatch.setattr(batch, "build_profile", broken)
    doc = run(inputs)
    assert doc["variants"] == {"done": 2, "skipped": 3, "failed": 1}
    assert (variant(doc, "dev_backend")["run_status"], variant(doc, "dev_backend")["run_note"]) == ("failed", "RuntimeError: boom")
    assert variant(doc, "dev_exam")["run_status"] == "done"


def test_a_variant_with_no_selected_source_is_skipped(tmp_path, registry):
    next(s for s in registry["sources"] if s["source_id"] == "upsc_syllabus")["tier"] = "parked"
    doc = run(load_inputs(write_taxonomy(tmp_path, registry=registry)))
    assert variant(doc, "civil_exam")["run_note"] == "no source is selected for it"


def test_the_same_inputs_give_the_same_document(inputs):
    assert json.dumps(run(inputs)) == json.dumps(run(inputs, list(reversed(evidence()))))


def test_a_variant_with_only_goal_wide_evidence_is_not_given_a_copy_of_the_core(inputs):
    doc = run(inputs, [e for e in evidence() if e.evidence_id in ("c1", "c2", "o1")])
    assert variant(doc, "dev_entry")["run_note"] == "it has no evidence of its own, so the goal's core for its kind applies"
    assert doc["goals"][0]["cores"][0]["run_status"] == "done"
    # goal-wide evidence that names the variant as the one it is about counts as its own
    named = [replace(e, direct_for=("dev_entry",)) if e.evidence_id == "c1" else e for e in evidence() if e.evidence_id in ("c1", "c2", "o1")]
    doc = run(inputs, named)
    assert variant(doc, "dev_entry")["run_status"] == "done" and variant(doc, "dev_backend")["run_status"] == "skipped"
    seen = {e["evidence_id"]: e["directness"] for e in skill(doc, "dev_entry", "algo")["evidences_supported"]}
    assert seen == {"c1": "direct", "o1": "adjacent"}


def test_each_row_says_what_set_its_necessity(inputs):
    assert {s["skill_id"]: s["necessity_basis"] for s in variant(run(inputs), "dev_entry")["skills"]} == {"algo": "weighted mean", "sql": "floor on tested_in_selection"}
