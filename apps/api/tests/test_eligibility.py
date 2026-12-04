"""Three-valued eligibility (api/eligibility.py, routes/acads.py): met, not met or unknown, and unknown is never
approval. Minors and double majors from the seed (placeholder rules), overloads, and timetable clashes."""

from itertools import product

import pytest

from api import eligibility as el
from api.engine import kb
from api.routes import acads

T, F, U = True, False, None


# ---------------------------------------------------------------- the truth tables


@pytest.mark.parametrize(("a", "b", "and_", "or_"), [
    (T, T, T, T), (T, F, F, T), (T, U, U, T),
    (F, T, F, T), (F, F, F, F), (F, U, F, U),
    (U, T, U, T), (U, F, F, U), (U, U, U, U),
])
def test_and_or_over_three_values(a, b, and_, or_):
    assert el.all_of([a, b]) is and_
    assert el.any_of([a, b]) is or_


def test_empty_sets_and_longer_ones():
    assert el.all_of([]) is True and el.any_of([]) is False
    for values in product([T, F, U], repeat=3):
        want_and = F if F in values else T if all(v is T for v in values) else U
        want_or = T if T in values else F if all(v is F for v in values) else U
        assert el.all_of(values) is want_and and el.any_of(values) is want_or


def test_verdict_words():
    assert [el.verdict(v) for v in (T, F, U)] == ["pass", "fail", "unknown"]


def test_provenance_from_the_seed_status_lines():
    assert el.provenance(kb().sources["minors"])["label"] == "placeholder"
    assert el.provenance(kb().sources["timetable"])["label"] == "placeholder"
    assert el.provenance(kb().rules["grades"]["status"])["label"] == "assumed"
    limit = kb().rules["programmes"]["btech_chemical"]["credits_per_semester"][0]["source"]
    assert el.provenance(limit)["label"] == "assumed"
    assert el.provenance()["label"] == "assumed"  # no source at all is never "verified"
    assert el.provenance("Academic Regulations 2024, clause 7.3")["label"] == "verified"


# ---------------------------------------------------------------- a course against the record


def line(cid, grade, status, attempt=1):
    return {"course_id": cid, "grade": grade, "status": status, "attempt": attempt}


def record(*semesters, cgpa=7.5, active=0, total=0, ungraded=0):
    return {
        "cgpa": cgpa,
        "active_backlogs": [{"course_id": f"X{i}", "name": "x"} for i in range(active)],
        "total_backlogs": [{"course_id": f"X{i}", "name": "x"} for i in range(total)],
        "ungraded": ungraded,
        "semesters": [{"semester": n, "courses": lines} for n, lines in enumerate(semesters, start=1)],
    }


def test_course_passed_true_false_unknown():
    passed = record([], [line("CH2-03", "A", "passed")])
    assert el.course_passed(passed, "CH2-03", [2], 5)[0] is True
    failed = record([], [line("CH2-03", "F", "failed")])
    assert el.course_passed(failed, "CH2-03", [2], 5)[0] is False
    retake = record([], [line("CH2-03", "F", "failed")], [line("CH2-03", None, "in progress", attempt=2)])
    assert el.course_passed(retake, "CH2-03", [2], 3) == (None, "in progress, no grade yet")
    no_grade = record([], [line("CH2-03", None, "ungraded")])
    assert el.course_passed(no_grade, "CH2-03", [2], 5)[0] is None
    # an elective never taken: unknown while a past slot is unrecorded, false once the record is complete
    gap = record([line("A", "A", "passed")], [line(None, None, "not chosen")])
    assert el.course_passed(gap, "OE-1", [2, 4], 3)[0] is None
    complete = record([line("A", "A", "passed")], [line("B", "A", "passed")])
    assert el.course_passed(complete, "OE-1", [2, 4], 3) == (False, "not taken")
    assert el.course_passed(complete, "OE-1", [4], 3)[0] is False  # its semester hasn't come yet
    assert el.course_passed(complete, "OE-1", None, 3)[0] is None  # not in the catalogue: can't say


# ---------------------------------------------------------------- minors and double majors


MINORS = {m["id"]: m for m in kb().minors}


def rule(view, start):
    return next(r for r in view["rules"] if r["label"].startswith(start))


def sem2(grade="A"):
    return [line("CH2-03", grade, "passed" if grade != "F" else "failed"), line("CH2-01", "A", "passed")]


SEM3 = [line("CH3-01", "A", "passed")]


@pytest.mark.parametrize("minor", sorted(MINORS))
def test_each_minor_true_false_unknown(minor):
    m = MINORS[minor]
    profile = {"current_semester": 5}
    good = acads._minor(m, record([], sem2(), SEM3, cgpa=9.0), profile)
    assert good["eligible"] is True and good["status"] == "pass"
    assert good["source"]["label"] == "placeholder"

    bad = acads._minor(m, record([], sem2(), SEM3, cgpa=m["cgpa_min"] - 1, active=m["max_active_backlogs"] + 1), profile)
    assert bad["eligible"] is False and bad["status"] == "fail"

    unknown = acads._minor(m, record([], sem2(), SEM3, cgpa=None), profile)
    assert unknown["eligible"] is None and unknown["status"] == "unknown"
    cgpa = rule(unknown, "CGPA")
    assert cgpa["pass"] is None and cgpa["met"] is False and "academic office" in cgpa["detail"]


def test_missing_cgpa_is_unknown_but_a_failing_rule_still_fails():
    m = MINORS["minor-cse"]
    v = acads._minor(m, record([], sem2("F"), cgpa=None), {"current_semester": 5})
    assert rule(v, "CGPA")["pass"] is None
    assert rule(v, "Passed")["pass"] is False
    assert v["eligible"] is False


@pytest.mark.parametrize(("cgpa", "want"), [(6.99, False), (7.0, True), (7.01, True)])
def test_cgpa_just_under_at_and_above_the_floor(cgpa, want):
    v = acads._minor(MINORS["minor-cse"], record([], sem2(), cgpa=cgpa), {"current_semester": 5})
    assert rule(v, "CGPA")["pass"] is want
    assert v["eligible"] is want


def test_missing_grades_leave_backlog_rules_unknown():
    m = MINORS["dm-mnc"]
    v = acads._minor(m, record([], sem2(), SEM3, cgpa=9.0, ungraded=1), {"current_semester": 3})
    assert rule(v, "No active backlogs")["pass"] is None
    assert rule(v, "Never failed")["pass"] is None
    assert v["eligible"] is None
    failed_once = acads._minor(m, record([], sem2(), SEM3, cgpa=9.0, total=1, ungraded=1), {"current_semester": 3})
    assert rule(failed_once, "Never failed")["pass"] is False and failed_once["eligible"] is False


# ---------------------------------------------------------------- overloads


LIMIT = {"min": None, "max": 75, "provenance": el.provenance("Given by the project team. Clause not recorded yet.")}


def precheck(**over):
    args = {"semester": 3, "season": "odd", "in_term": False, "cgpa": 8.0, "credits_after": 70, "limit": LIMIT, "rule": None}
    return el.overload_precheck(**{**args, **over})


def checks(p):
    return {c["key"]: c["pass"] for c in p["checks"]}


def test_overload_with_no_rule_data_is_unknown_never_pass():
    p = precheck()
    assert p["status"] == "UNKNOWN"
    assert checks(p) == {"offered": True, "not_in_term": True, "credits": True, "cgpa": None, "term": None}
    assert "academic office" in p["next_step"]
    assert "separate step" in p["permission"]


def test_overload_over_the_credit_limit_fails():
    p = precheck(credits_after=76)
    assert checks(p)["credits"] is False and p["status"] == "FAIL"
    assert checks(precheck(credits_after=75))["credits"] is True


def test_overload_in_the_other_parity_and_no_limit_are_unknown():
    # the parity rule is only assumed, and records show backlogs retaken in the other parity (B12): unknown, not FAIL
    assert precheck(semester=4)["status"] == "UNKNOWN" and checks(precheck(semester=4))["offered"] is None
    assert checks(precheck(limit={"min": None, "max": None}))["credits"] is None


def test_overload_with_a_rule_on_file_is_a_precheck_pass_not_approval():
    rule = {"cgpa_min": 6.0, "terms": ["odd", "even"], "source": "Academic Regulations, clause 9"}
    p = precheck(rule=rule)
    assert p["status"] == "PASS" and "not an approval" in p["next_step"]
    assert precheck(rule=rule, cgpa=5.99)["status"] == "FAIL"
    assert precheck(rule=rule, cgpa=None)["status"] == "UNKNOWN"
    assert precheck(rule={**rule, "terms": ["even"]})["status"] == "FAIL"


def test_the_seed_rules_have_no_overload_rule_so_it_stays_unknown():
    assert acads._overload_rule("btech_chemical") is None
    assert acads._overload_provenance("btech_chemical")["label"] == "missing"


# ---------------------------------------------------------------- clashes


def s(day, start, end):
    return {"day": day, "start": start, "end": end}


def test_clash_pairs_and_minutes():
    out = el.clash_check([
        {"course_id": "A", "sessions": [s("Mon", "09:00", "09:55"), s("Wed", "14:00", "15:55")]},
        {"course_id": "B", "sessions": [s("Mon", "09:30", "10:25"), s("Wed", "15:00", "16:00")]},
        {"course_id": "C", "sessions": [s("Tue", "09:00", "09:55")]},
    ])
    assert out["status"] == "CLASH"
    assert len(out["pairs"]) == 1
    pair = out["pairs"][0]
    assert pair["courses"] == ["A", "B"] and pair["minutes"] == 25 + 55
    assert [m["minutes"] for m in pair["meetings"]] == [25, 55]


def test_touching_classes_and_other_days_do_not_clash():
    out = el.clash_check([
        {"course_id": "A", "sessions": [s("Mon", "09:00", "10:00")]},
        {"course_id": "B", "sessions": [s("Mon", "10:00", "11:00"), s("Tue", "09:00", "10:00")]},
    ])
    assert out == {"status": "CLEAR", "pairs": [], "unresolved": []}


def test_unknown_times_make_it_unknown_unless_a_clash_is_known():
    unknown = el.clash_check([{"course_id": "A", "sessions": [s("Mon", "09:00", "10:00")]}, {"course_id": "B", "sessions": None}])
    assert unknown["status"] == "UNKNOWN" and unknown["unresolved"] == ["B"]
    bad_time = el.clash_check([{"course_id": "A", "sessions": [s("Mon", "9am", "10:00")]}])
    assert bad_time["status"] == "UNKNOWN"
    known = el.clash_check([
        {"course_id": "A", "sessions": [s("Mon", "09:00", "10:00")]},
        {"course_id": "B", "sessions": [s("Mon", "09:00", "10:00")]},
        {"course_id": "C", "sessions": None},
    ])
    assert known["status"] == "CLASH" and known["pairs"][0]["minutes"] == 60 and known["unresolved"] == ["C"]


def test_sessions_resolve_from_the_timetable_or_stay_unknown():
    assert acads.resolve_sessions("CH2-03", None)  # in the timetable
    assert acads.resolve_sessions("CH3-06", None) == []  # a project course: no class times by design
    assert acads.resolve_sessions("NOPE-1", None) is None
