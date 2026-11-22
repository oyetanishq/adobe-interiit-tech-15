from dataclasses import replace

import pytest

from conftest import PROFILES, ev
from kb.importance import borderline, label_for, score, wilson_low

CUTOFFS = {"MUST": 75, "SHOULD": 50, "COULD": 30}


def role_records():
    return [
        ev("c1", "curric", "algo"),
        ev("g1", "guides", "algo", document_id="d1"),
        ev("g2", "guides", "algo", document_id="d2"),
        ev("g3", "guides", "algo", document_id="d3"),
        ev("g4", "guides", "sql", document_id="d2"),
        ev("p1", "postings", "algo", "mentions", count=30, total=1000),
        ev("p2", "postings", "sql", "mentions", count=400, total=1000),
        ev("t1", "onet", "algo", "mentions", dimension="task_criticality", count=2, total=10),
        ev("t2", "onet", "sql", "mentions", dimension="task_criticality", count=5, total=10),
    ]


def test_necessity_is_the_weighted_mean_of_the_dimensions_that_have_data(inputs):
    no_floor = {k: v for k, v in PROFILES["role"].items() if k != "floor"}
    scored = score("role", no_floor, CUTOFFS, role_records(), inputs.sources)
    assert (scored.with_data, scored.missing) == (["task_criticality", "explicit_requirement", "tested_in_selection", "market_prevalence"], ["expert_rating"])
    algo, sql = scored.rows["algo"], scored.rows["sql"]
    assert algo.dimensions == {"task_criticality": 20.0, "explicit_requirement": 100.0, "tested_in_selection": 100.0, "market_prevalence": 2.1}
    assert (algo.necessity, algo.label) == (57, "SHOULD")  # (30 x 20 + 25 x 100 + 20 x 100 + 15 x 2.1) / 90
    assert sql.dimensions == {"task_criticality": 50.0, "explicit_requirement": 0.0, "tested_in_selection": 33.3, "market_prevalence": 37.0}
    assert (sql.necessity, sql.label) == (30, "COULD")


def test_the_selection_floor_lifts_a_tested_skill_to_must(inputs):
    scored = score("role", PROFILES["role"], CUTOFFS, role_records(), inputs.sources)
    assert (scored.rows["algo"].necessity, scored.rows["algo"].label) == (75, "MUST")  # tested in every guide
    assert (scored.rows["sql"].necessity, scored.rows["sql"].label) == (30, "COULD")  # tested in one of three, under the floor


def test_a_prefers_counts_half_a_voice_and_one_lineage_is_one_voice(inputs):
    records = [ev("a", "guides", "x", document_id="d1"), ev("b", "guides", "x", "prefers", document_id="d2"), ev("c", "guides", "y", "mentions", document_id="d2")]
    rows = score("role", PROFILES["role"], CUTOFFS, records, inputs.sources).rows
    assert (rows["x"].dimensions["tested_in_selection"], rows["y"].dimensions["tested_in_selection"]) == (75.0, 0.0)

    records = [ev("a", "guides", "x", document_id="a1"), ev("b", "ioi_syllabus", "x", document_id="b1"), ev("c", "gsoc", "y", document_id="c1")]
    rows = score("role", PROFILES["role"], CUTOFFS, records, inputs.sources).rows
    assert rows["x"].dimensions["tested_in_selection"] == 66.7  # two of three documents
    related = dict(inputs.sources, guides=replace(inputs.sources["guides"], lineage="family"), ioi_syllabus=replace(inputs.sources["ioi_syllabus"], lineage="family"))
    rows = score("role", PROFILES["role"], CUTOFFS, records, related).rows
    assert rows["x"].dimensions["tested_in_selection"] == 50.0  # the two related sources are one voice of two


def test_archive_frequency_is_scaled_to_the_most_frequent_skill(inputs):
    records = [
        ev("a1", "archive", "dp", "mentions", count=30, total=100),
        ev("a2", "archive", "graphs", "mentions", count=15, total=100),
        ev("s1", "ioi_syllabus", "dp"),
        ev("s2", "ioi_syllabus", "graphs", "prefers"),
    ]
    rows = score("competition", PROFILES["competition"], CUTOFFS, records, inputs.sources).rows
    assert (rows["dp"].necessity, rows["dp"].label) == (100, "MUST")
    assert rows["graphs"].dimensions == {"frequency_in_the_archive": 50.0, "in_the_official_syllabus": 50.0}
    assert (rows["graphs"].necessity, rows["graphs"].label) == (50, "SHOULD")


def test_entrance_uses_marks_where_there_are_any_and_voices_otherwise(inputs):
    syllabus = [ev("s1", "gate_syllabus", "a", document_id="s"), ev("r1", "graduate_admissions", "b")]
    rows = score("higher_studies", PROFILES["higher_studies"], CUTOFFS, syllabus, inputs.sources).rows
    assert rows["a"].dimensions == {"tested_at_entrance": 100.0, "stated_requirement": 0.0}
    assert rows["b"].dimensions == {"tested_at_entrance": 0.0, "stated_requirement": 100.0}  # admissions state it; they are not an entrance test
    marks = [ev("m1", "gate_past_papers", "a", count=60, total=100), ev("m2", "gate_past_papers", "b", count=30, total=100)]
    rows = score("higher_studies", PROFILES["higher_studies"], CUTOFFS, syllabus + marks, inputs.sources).rows
    assert (rows["a"].dimensions["tested_at_entrance"], rows["b"].dimensions["tested_at_entrance"]) == (100.0, 50.0)


def test_a_kind_with_no_evidence_for_any_dimension_is_not_scored(inputs):
    scored = score("role", PROFILES["role"], CUTOFFS, [ev("r1", "report", "algo")], inputs.sources)
    assert scored.skip == "no evidence for any dimension of kind role" and scored.rows == {}


def exam_records():
    syllabus = [ev(f"s{skill}", "gate_syllabus", skill) for skill in "abcd"] + [ev("se", "gate_syllabus", "e", "absent")]
    marks = [ev(f"m{skill}", "gate_past_papers", skill, count=n, total=100) for skill, n in (("a", 50), ("b", 25), ("c", 15), ("d", 10), ("e", 40), ("z", 5))]
    return syllabus, marks


def test_an_exam_ranks_syllabus_skills_by_marks(inputs):
    syllabus, marks = exam_records()
    scored = score("exam", PROFILES["exam"], CUTOFFS, syllabus + marks, inputs.sources)
    assert list(scored.rows) == ["a", "b", "c", "d"]  # e is marked absent, z is not in the syllabus
    # a and b carry the first 70% of marks, c reaches 90%, d is the rest
    assert [(r.label, r.necessity, r.dimensions["marks_share"]) for r in scored.rows.values()] == [("MUST", 100, 50.0), ("MUST", 50, 25.0), ("SHOULD", 30, 15.0), ("COULD", 20, 10.0)]
    assert scored.missing == []


def test_an_exam_without_marks_treats_the_syllabus_as_equal_and_without_a_syllabus_is_not_scored(inputs):
    syllabus, marks = exam_records()
    scored = score("exam", PROFILES["exam"], CUTOFFS, syllabus, inputs.sources)
    assert {(r.label, r.necessity) for r in scored.rows.values()} == {("MUST", 100)} and scored.missing == ["marks"]
    assert score("exam", PROFILES["exam"], CUTOFFS, marks, inputs.sources).skip == "no official syllabus has been collected"


def test_labels_follow_the_cut_offs_and_a_score_near_one_is_borderline():
    assert [label_for(n, CUTOFFS) for n in (75, 74, 50, 49, 30, 29)] == ["MUST", "SHOULD", "SHOULD", "COULD", "COULD", None]
    assert [borderline(n, CUTOFFS) for n in (80, 81, 62, 55, 25)] == [True, False, False, True, True]


def test_the_lower_end_of_a_share_is_below_it_and_tightens_with_more_data():
    assert wilson_low(0, 100) == 0.0
    assert wilson_low(30, 1000) == pytest.approx(0.0211, abs=0.0001)
    assert wilson_low(3, 100) < wilson_low(30, 1000) < 0.03


# ---- curves, a dimension standing alone, and the floor's second class ----

FULL = {
    **PROFILES["role"],
    "curves": {"market_prevalence": [[0, 0], [3, 30], [10, 50], [25, 75], [60, 100]]},
    "alone": {"tested_in_selection": 80, "market_prevalence": 70, "explicit_requirement": 45},
    "floor": {"dimension": "tested_in_selection", "at_least": 50, "necessity": 75, "with_second_class": True},
}


def test_a_share_of_postings_is_read_through_the_curve(inputs):
    records = [ev(f"p{i}", "postings", skill, "mentions", count=n, total=1000) for i, (skill, n) in enumerate((("a", 700), ("b", 270), ("c", 110), ("d", 33), ("e", 10)))]
    rows = score("role", FULL, CUTOFFS, records, inputs.sources).rows
    # the lower end of 70%, 27%, 11%, 3.3% and 1% of postings, on a curve where 3% is 30, 10% is 50, 25% is 75 and 60% is 100
    assert [rows[s].dimensions["market_prevalence"] for s in "abcde"] == [100.0, 73.9, 47.7, 23.6, 5.4]


def test_one_dimension_carries_a_skill_when_the_others_are_silent(inputs):
    records = [
        ev("c1", "curric", "core_course"),
        ev("g1", "guides", "tested", document_id="d1"),
        ev("g2", "guides", "tested", document_id="d2"),
        ev("p1", "postings", "asked", "mentions", count=600, total=1000),
        ev("p2", "postings", "core_course", "mentions", count=1, total=1000),
    ]
    plain = score("role", {k: v for k, v in FULL.items() if k != "alone"}, CUTOFFS, records, inputs.sources).rows
    assert (plain["asked"].necessity, plain["asked"].label) == (24, None)  # 15 of 60 weight: postings alone could never publish a skill
    rows = score("role", FULL, CUTOFFS, records, inputs.sources).rows
    assert (rows["asked"].necessity, rows["asked"].label, rows["asked"].basis) == (68, "SHOULD", "market_prevalence alone")
    assert (rows["tested"].necessity, rows["tested"].label, rows["tested"].basis) == (80, "MUST", "tested_in_selection alone")
    assert (rows["core_course"].necessity, rows["core_course"].label, rows["core_course"].basis) == (45, "COULD", "explicit_requirement alone")


def test_a_profile_that_rests_on_one_dimension_is_capped_at_what_it_carries_alone(inputs):
    rows = score("role", FULL, CUTOFFS, [ev("c1", "curric", "x"), ev("c2", "curric", "y", "prefers")], inputs.sources).rows
    assert [(rows[s].necessity, rows[s].label) for s in "xy"] == [(45, "COULD"), (23, None)]  # a curriculum alone makes nothing a MUST


def test_the_floor_needs_a_second_source_class(inputs):
    guides = [ev("g1", "guides", s, document_id="d1") for s in ("backed", "lonely")] + [ev("g2", "guides", "other", document_id="d2"), ev("g3", "guides", "other2", document_id="d3")]
    records = guides + [ev("c1", "curric", "backed", "prefers"), ev("p1", "postings", "x", "mentions", count=10, total=1000)]
    rows = score("role", {k: v for k, v in FULL.items() if k != "alone"}, CUTOFFS, records, inputs.sources).rows
    # both are tested in one guide of three; only one of them has a curriculum behind it
    assert rows["backed"].dimensions["tested_in_selection"] == rows["lonely"].dimensions["tested_in_selection"] == 33.3
    records += [ev("g4", "guides", s, document_id="d2") for s in ("backed", "lonely")]
    rows = score("role", {k: v for k, v in FULL.items() if k != "alone"}, CUTOFFS, records, inputs.sources).rows
    assert (rows["backed"].necessity, rows["backed"].basis) == (75, "floor on tested_in_selection")
    assert (rows["lonely"].necessity, rows["lonely"].basis) == (22, "weighted mean")


def test_a_count_implies_a_stance(inputs):
    records = [ev("p1", "postings", "a", "mentions", count=700, total=1000), ev("p2", "postings", "b", "mentions", count=110, total=1000), ev("p3", "postings", "c", "mentions", count=10, total=1000)]
    assert score("role", FULL, CUTOFFS, records, inputs.sources).stances == {"p1": "requires"}  # a scores 100; b scores 47.7, under the SHOULD cut-off
    records[1] = ev("p2", "postings", "b", "mentions", count=200, total=1000)
    assert score("role", FULL, CUTOFFS, records, inputs.sources).stances == {"p1": "requires", "p2": "prefers"}
