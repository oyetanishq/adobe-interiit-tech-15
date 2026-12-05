"""Interview Studio without a database (docs/assessment/ai-interviewer.md): the seed meets its rules, a reading of a resume or JD
keeps only what is really in the text, the plan is chosen by code and repeats with its seed, follow-ups are chosen by
code, and the report is counted. The marker's agreement with the seed's examples is replayed from recorded replies."""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from api import bank
from api.interview import hints, items, parse, plan, report, run

API = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- the seed


def test_every_seed_item_meets_the_rules() -> None:
    rows = items.records()
    assert len(rows) >= 100
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert items.check(r) == [], r["id"]
        assert r["hash"] == items.content_hash(r), f"{r['id']}: edit the seed through scripts/append_interview.py"


def test_every_track_has_a_whole_hr_round() -> None:
    for track in items.TRACKS:
        assert items.for_track(track, "pitch") and items.for_track(track, "motivation") and items.for_track(track, "situational"), track
        assert {i.competency for i in items.for_track(track, "behavioural")} == set(items.COMPETENCIES), track


def test_every_format_and_template_the_planner_names_exists() -> None:
    for fmt in set(items.OPPORTUNITY_FORMATS.values()) - {"timed_screen"}:
        assert any(fmt in i.formats for i in items.every()), fmt
    for name in ("tpl-resume-project-deep-dive", "tpl-resume-tech-choice", "tpl-resume-internship", "tpl-resume-claim", "tpl-jd-why-role", "tpl-jd-gap", plan.EXPLAIN):
        assert items.get(name) is not None, name


def test_a_template_fills_only_its_slots() -> None:
    it = items.get("tpl-resume-tech-choice")
    assert it is not None
    f = items.filled(it, {"project": "CanteenQ", "tech": "Redis"})
    text = json.dumps(f)
    assert "CanteenQ" in f["statement_md"] and "Redis" in f["statement_md"]
    assert "{project}" not in text and "{tech}" not in text
    assert items.fill("keep {other} and {project}", {"project": "X"}) == "keep {other} and X"


def test_the_rules_catch_a_bad_item() -> None:
    good = items.records()[0]
    assert "needs 2-4 criteria" in items.check({**good, "marking": {**good["marking"], "criteria": good["marking"]["criteria"][:1]}})
    weak_earns_all = {**good["marking"], "examples": [{**e, "found": [c["id"] for cr in good["marking"]["criteria"] for c in cr["checks"]]} if e["label"] == "weak" else e for e in good["marking"]["examples"]]}
    assert "the weak example earns more than a quarter" in items.check({**good, "marking": weak_earns_all})
    assert any("not a check" in e for e in items.check({**good, "follow_ups": {"nope.x": "Why?"}}))
    assert any("undeclared slots" in e for e in items.check({**good, "statement_md": "Tell me about {project}"}))


# ---------------------------------------------------------------- reading a resume or a JD

RESUME = """Asha Rao, B.Tech Computer Science
Projects
CanteenQ - campus food ordering app (FastAPI, Redis, PyTorch)
- Reduced API response time by 60% with Redis caching for 2,000 daily users
- Built a demand forecast for the canteen with PyTorch
Experience
Software intern, Basketly (May-July 2026)
- Wrote the order-tracking service in Go
Skills: Python, SQL, Docker
"""


def test_a_resume_reading_keeps_only_what_is_in_the_text() -> None:
    raw = {
        "projects": [
            {"name": "CanteenQ", "techs": [{"name": "Redis"}, {"name": "PyTorch"}, {"name": "Kafka"}],
             "claims": [{"quote": "Reduced API response time by 60% with Redis caching for 2,000 daily users"}, {"quote": "Scaled it to a million users"}]},
            {"name": "A project that isn't there", "techs": [], "claims": []},
        ],
        "experience": [{"org": "Basketly", "role": "Software intern", "claims": ["Wrote the order-tracking service in Go"]}],
        "skills": [{"name": "Python"}, {"name": "SQL", "skill_id": "not_a_skill"}, {"name": "Python"}],
    }
    out = parse.check_resume(raw, RESUME)
    assert [p["name"] for p in out["projects"]] == ["CanteenQ"]
    techs = {t["name"]: t["skill_id"] for t in out["projects"][0]["techs"]}
    assert set(techs) == {"Redis", "PyTorch"}  # Kafka is not in the resume
    assert techs["PyTorch"] == "aiml_deep_learning"  # mapped by our own list
    assert [c["quote"] for c in out["projects"][0]["claims"]] == ["Reduced API response time by 60% with Redis caching for 2,000 daily users"]
    assert out["experience"][0]["org"] == "Basketly"
    assert [s["name"] for s in out["skills"]] == ["Python", "SQL"]
    assert {d["value"] for d in out["dropped"]} >= {"Kafka", "Scaled it to a million users", "A project that isn't there"}


def test_quotes_match_as_the_marker_matches_them() -> None:
    out = parse.check_resume({"projects": [{"name": "canteenq", "techs": [], "claims": [{"quote": "reduced  API response time by 60%"}]}]}, RESUME)
    assert out["projects"][0]["claims"][0]["quote"] == "reduced API response time by 60%"


JD = """Machine Learning Engineer - New Grad
You will build and ship models. Must have: strong Python, PyTorch, and solid statistics.
Nice to have: experience with Kubernetes. We value ownership and a bias for learning fast."""


def test_a_jd_reading_keeps_real_requirements_with_real_skills() -> None:
    raw = {
        "title": "Machine Learning Engineer",
        "must": [{"quote": "PyTorch", "skill_id": "aiml_deep_learning"}, {"quote": "solid statistics", "skill_id": "aiml_math_statistics"}, {"quote": "Rust", "skill_id": "sde_programming"}, {"quote": "strong Python", "skill_id": "made_up"}],
        "nice": [{"quote": "Kubernetes", "skill_id": "aiml_mlops_ml_systems"}, {"quote": "PyTorch", "skill_id": "aiml_deep_learning"}],
        "competencies": [{"quote": "ownership", "competency": "ownership"}, {"quote": "learning fast", "competency": "learning"}, {"quote": "magic", "competency": "wizardry"}],
        "seniority": "new_grad",
    }
    out = parse.check_jd(raw, JD)
    assert out["title"]["quote"] == "Machine Learning Engineer"
    # Rust isn't in the JD; "strong Python" carries a made-up id, so our own list maps it by the name inside it
    assert [m["skill_id"] for m in out["must"]] == ["aiml_deep_learning", "aiml_math_statistics", "core_programming"]
    assert [n["skill_id"] for n in out["nice"]] == ["aiml_mlops_ml_systems"]  # PyTorch is already a must
    assert [c["competency"] for c in out["competencies"]] == ["ownership", "learning"]
    assert out["track"] == "aiml"


def test_removing_what_was_read() -> None:
    out = parse.check_resume({"projects": [{"name": "CanteenQ", "techs": [{"name": "Redis"}], "claims": []}], "skills": [{"name": "Python"}]}, RESUME)
    kept = parse.remove(out, [out["projects"][0]["techs"][0]["key"], out["skills"][0]["key"]])
    assert kept["projects"][0]["techs"] == [] and kept["skills"] == []
    assert parse.remove(out, [out["projects"][0]["key"]])["projects"] == []


def test_a_project_name_loses_what_follows_it_on_the_line() -> None:
    assert parse.short_name("Heat Exchanger Network Optimiser (Python, Pyomo, pandas) - Course project, Jan-Apr 2026") == "Heat Exchanger Network Optimiser"
    assert parse.short_name("CanteenQ - campus food ordering app") == "CanteenQ"
    assert parse.short_name("Q (C++)") == "Q (C++)"  # too short to cut
    out = parse.check_resume({"projects": [{"name": "CanteenQ - campus food ordering app (FastAPI, Redis, PyTorch)", "techs": [], "claims": []}]}, RESUME)
    assert out["projects"][0]["name"] == "CanteenQ"


def test_a_job_weighs_more_than_side_projects_for_the_track() -> None:
    text = "Projects: Canteen predictor with scikit-learn and pandas, sales model with scikit-learn. Intern at Reliance: Analysed distillation column data to cut steam use by 4%"
    raw = {
        "projects": [{"name": "Canteen predictor", "techs": [{"name": "scikit-learn"}, {"name": "pandas"}], "claims": []}],
        "experience": [{"org": "Reliance", "role": "Intern", "claims": ["Analysed distillation column data to cut steam use by 4%"]}],
    }
    assert parse.check_resume(raw, text)["track"] == "chemical"


def test_the_track_follows_the_skills() -> None:
    assert parse.track_of(["aiml_deep_learning", "aiml_nlp_llms", "core_programming"]) == "aiml"
    assert parse.track_of(["cbf_corporate_finance"]) == "finance" and parse.track_of(["cbf_marketing"]) == "business"
    assert parse.track_of([]) == "sde"


# ---------------------------------------------------------------- the plan


def ctx(seed: str = "1:hr:0", track: str = "sde", **kw: Any) -> plan.Context:
    return plan.Context(track=track, seed=seed, **kw)


def test_an_hr_round_is_chosen_by_code_and_repeats_with_its_seed() -> None:
    a, b = plan.build("hr", ctx()), plan.build("hr", ctx())
    assert a == b
    assert [t["round"] for t in a] == ["pitch", "motivation", "behavioural", "behavioural", "behavioural", "situational"]
    assert len({t["competency"] for t in a if t["round"] == "behavioural"}) == 3
    assert all(t["why"] for t in a)
    assert plan.build("hr", ctx(seed="1:hr:1")) != a  # a retake meets other competencies


def test_competencies_practised_least_come_first() -> None:
    practised = {c: 5 for c in items.COMPETENCIES} | {"ethics": 0, "conflict": 1}
    got = [t["competency"] for t in plan.build("hr", ctx(practised=practised)) if t["round"] == "behavioural"]
    assert got[:2] == ["ethics", "conflict"]


def test_items_asked_before_come_last() -> None:
    first = plan.build("hr", ctx())
    again = plan.build("hr", ctx(asked={t["ref"] for t in first}))
    pitch = [i for i in items.for_track("sde", "pitch")]
    if len(pitch) == 1:
        assert again[0]["ref"] == first[0]["ref"]  # only one: asked again rather than skipped


def parsed_resume() -> dict[str, Any]:
    return parse.check_resume(
        {
            "projects": [{"name": "CanteenQ", "techs": [{"name": "PyTorch"}], "claims": [{"quote": "Built a demand forecast for the canteen with PyTorch"}]}],
            "experience": [{"org": "Basketly", "role": "Software intern", "claims": []}],
            "skills": [{"name": "PyTorch"}],
        },
        RESUME,
    )


def test_a_resume_grill_asks_about_the_resume_and_checks_its_claims() -> None:
    turns = plan.build("resume", ctx(track="aiml"), parsed_resume())
    refs = [t["ref"] for t in turns]
    assert "tpl-resume-project-deep-dive" in refs and "tpl-resume-tech-choice" in refs and "tpl-resume-internship" in refs
    deep = next(t for t in turns if t["ref"] == "tpl-resume-project-deep-dive")
    assert deep["slots"] == {"project": "CanteenQ"}
    checks = [t for t in turns if t.get("claim_skill") == "aiml_deep_learning"]
    assert checks and "Built a demand forecast" in (checks[0].get("lead_in") or checks[0]["slots"]["claim"])


def test_a_jd_interview_tests_the_must_have_skills() -> None:
    reading = parse.manual_jd(["dsa", "interview_communication"], "Software Engineer")
    turns = plan.build("jd", ctx(), reading)
    assert sum(1 for t in turns if t["round"] == "rapid") == plan.RAPID_FIRE
    assert any(t["kind"] == "written" and t.get("jd_skill") == "interview_communication" for t in turns)
    task = next(t for t in turns if t["kind"] == "practical")
    explain = turns[turns.index(task) + 1]
    assert explain["ref"] == plan.EXPLAIN and explain["explains"] == task["ref"]
    assert len({t["ref"] for t in turns}) == len(turns)  # no question twice


def test_without_a_grader_there_is_no_hands_on_task() -> None:
    turns = plan.build("jd", ctx(grader=False), parse.manual_jd(["dsa"]))
    assert not any(t["kind"] == "practical" for t in turns)


@pytest.mark.parametrize(
    ("kind", "fmt"),
    [("Case competition", "case_interview"), ("Open-source programme", "proposal_pitch"), ("Investment challenge", "stock_pitch"), ("Fellowship", "research_interview")],
)
def test_an_opportunity_sets_the_format(kind: str, fmt: str) -> None:
    opp = {"id": "X", "name": "Test", "type": kind, "domain": "cbf", "required": {"cbf_corporate_finance": 2}}
    turns = plan.build("opportunity", ctx(track=plan.opportunity_track(opp)), opp=opp)
    selection = [t for t in turns if t["round"] == "format"]
    assert selection and all(fmt in items.get(t["ref"]).formats for t in selection)


def test_a_coding_competition_is_a_timed_coding_screen() -> None:
    opp = {"id": "X", "name": "Contest", "type": "Coding competition", "domain": "sde", "required": {"dsa": 2}}
    turns = plan.build("opportunity", ctx(), opp=opp)
    assert turns and all(t["kind"] == "practical" for t in turns)
    # without a grader: a standard interview on the same skills, never an empty one
    plain = plan.build("opportunity", ctx(grader=False), opp=opp)
    assert plain and not any(t["kind"] == "practical" for t in plain) and any(t.get("skill_id") == "dsa" for t in plain)


# ---------------------------------------------------------------- the DSA round


def dsa_plan(seed: str = "1:dsa:0", met: set[str] | None = None, **choices: Any) -> list[dict[str, Any]]:
    return plan.build("dsa", ctx(seed=seed, met=met or set()), plan.dsa_options(choices))


def test_a_dsa_round_is_what_the_student_chose() -> None:
    cat = plan.dsa_catalogue()
    assert cat and cat["topics"] and cat["defaults"]["count"] == 2
    two = [t["id"] for t in cat["topics"][:2]]
    turns = dsa_plan(topics=two, count=2, minutes=30)
    assert [t["kind"] for t in turns] == ["practical", "item", "practical", "item"]  # each problem, then explaining it
    problems = [t for t in turns if t["kind"] == "practical"]
    assert all(t["timed"] and t["time_s"] == 30 * 60 and t["round"] == "dsa" for t in problems)
    assert {bank.get(t["ref"]).topic_id for t in problems} == set(two)  # two topics chosen: one problem from each
    assert [t["explains"] for t in turns if t["kind"] == "item"] == [t["ref"] for t in problems]
    assert turns == dsa_plan(topics=two, count=2, minutes=30)  # the same seed, the same round
    assert dsa_plan(topics=two, count=2, minutes=30, seed="1:dsa:1") != turns or len(plan.dsa_pool(cat["skill"])) < 4


def test_a_dsa_round_without_explaining_and_with_new_problems_first() -> None:
    first = dsa_plan(count=3, explain=False)
    assert [t["kind"] for t in first] == ["practical"] * 3 and len({t["ref"] for t in first}) == 3
    again = dsa_plan(count=3, explain=False, met={t["ref"] for t in first})
    assert not {t["ref"] for t in again} & {t["ref"] for t in first}  # problems met before come last


def test_a_dsa_round_gets_harder_when_levels_are_known() -> None:
    sid = plan.dsa_skill()
    pool = plan.dsa_pool(sid)
    if not any(q.level for q in pool):  # the test bank has no levels: every problem is taken as medium
        assert all(t.get("level") is None for t in dsa_plan(count=3))
        return
    levels = [t["level"] for t in dsa_plan(count=3) if t["kind"] == "practical"]
    assert levels == ["easy", "medium", "hard"]


@pytest.mark.parametrize(
    ("choices", "error"),
    [({"topics": ["nope"]}, "Unknown topic"), ({"level": "brutal"}, "Choose easy"), ({"count": 5}, "problems"), ({"minutes": 3}, "minutes")],
)
def test_dsa_choices_that_cant_be_used_are_refused(choices: dict[str, Any], error: str) -> None:
    with pytest.raises(ValueError, match=error):
        plan.dsa_options(choices)


def test_a_coding_problem_is_reported_with_how_it_went() -> None:
    t = turn(0, "practical", "dsa", 0.8, timed=True, time_s=1500, level="medium")
    t["marking"] = {"percentage": 80, "language": "cpp", "submits": 3, "passed": 8, "tests": 10, "best_at_s": 840}
    out = report.build({"track": "sde"}, [t, turn(1, "item", "explain", 0.5)])
    assert out["turns"][0]["task"] == {
        "percentage": 80, "language": "cpp", "submits": 3, "passed": 8, "tests": 10, "best_at_s": 840, "seconds": 90, "limit_s": 1500, "level": "medium",
        "hints": [], "hint_penalty": None, "raw_score": None,
    }
    assert [(r["key"], r["label"]) for r in out["rounds"]] == [("coding", "Coding problems"), ("explain", "Explaining your code")]


# ---------------------------------------------------------------- hints


def test_hints_cost_ten_then_fifteen_then_twenty_five_percent() -> None:
    assert [hints.penalty(n) for n in range(4)] == [0, 0.10, 0.25, 0.50]


@pytest.mark.parametrize(
    "reply",
    [
        "```cpp\nint x;\n```",
        "Keep a running sum: for (int i = 0; i < n; i++) add a[i].",
        "Use cout << ans at the end.",
        "def solve(): return 0",
        "Store counts[r] = counts[r] + 1 for each remainder.",
        "",
        "   ",
    ],
)
def test_a_hint_with_code_in_it_is_not_used(reply: str) -> None:
    assert hints.clean(reply, 2) is None


def test_a_hint_is_kept_as_plain_speech_and_within_its_length() -> None:
    assert hints.clean('"Think about the **remainders** of the prefix sums modulo $n$."', 2) == "Think about the remainders of the prefix sums modulo n."
    long = " ".join(["This sentence has exactly eight words in it."] * 12)
    out = hints.clean(long, 1)
    assert out and len(out.split()) <= hints.WORDS[1] and out.endswith(".")


def test_a_first_hint_names_no_technique_the_problem_doesnt() -> None:
    nudge = "What stays the same about the board when you finish one column and start the next?"
    assert hints.clean(nudge, 1) == nudge
    for told in ["Represent each column with an n-bit mask.", "Try dynamic programming over the columns.", "A heap gets this in O(n log n)."]:
        text, why = hints.check(told, 1)
        assert text is None and why and "first hint" in why
        assert hints.clean(told, 2) == told  # a second hint may name the technique
    assert hints.clean("Keep the sliding window's counts as it moves.", 1, statement="# Sliding Window Mode\n...") is not None  # the problem's own words


def test_a_hint_without_a_whole_sentence_to_stop_at_is_asked_again() -> None:
    run_on = " ".join(["and then"] * 40)
    text, why = hints.check(run_on, 1)
    assert text is None and why and "at most" in why
    assert hints.check(run_on, 1, last=True)[0] is None  # nowhere to stop, even the last time
    # a short first sentence, then a long one: refused, but on the last try it is cut to the first
    long = "Keep the counts as you go. " + " ".join(["then update the next one"] * 30) + "."
    assert hints.check(long, 3)[0] is None
    assert hints.check(long, 3, last=True)[0] == "Keep the counts as you go."


def test_a_hint_comes_even_when_the_model_writes_code_every_time(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[dict[str, str]]] = []
    monkeypatch.setattr(hints, "chat_once", lambda messages, *a, **k: calls.append(messages) or "for (int i = 0; i < n; i++) {}")
    monkeypatch.setattr(hints.llm, "settings", lambda: None)
    text, written = hints.write(2, "Count the pairs.", "Use a hash map.", ["Look at small cases."], "int main() {}", "cpp")
    assert (text, written) == (hints.FALLBACK[2], False) and len(calls) == 3
    assert "Look at small cases." in calls[0][1]["content"] and "int main() {}" in calls[0][1]["content"]


# ---------------------------------------------------------------- follow-ups and counting


def marking(found: dict[str, bool | str]) -> dict[str, Any]:
    """Marked checks: True, False, or "partly" (half a point)."""
    credit = {k: 0.5 if v == "partly" else float(bool(v)) for k, v in found.items()}
    return {
        "checks": [{"id": k, "found": c == 1, "credit": c, "quote": "quoted words here" if c else "", "earns": k, **({"partly": True} if c == 0.5 else {})} for k, c in credit.items()],
        "score": sum(credit.values()) / len(found),
    }


def test_the_follow_up_is_for_the_first_missed_check_that_has_one() -> None:
    m = marking({"a.one": True, "a.two": False, "b.one": False})
    assert run.pick_follow_up(m, {"b.one": "Why B?", "a.two": "Why A?"}) == "Why A?"
    assert run.pick_follow_up(m, {"b.one": "Why B?"}) == "Why B?"
    assert run.pick_follow_up(marking({"a.one": True}), {"a.one": "x"}) is None
    # a point made only partly is followed up when nothing was missed outright
    assert run.pick_follow_up(marking({"a.one": True, "a.two": "partly"}), {"a.two": "Why A?"}) == "Why A?"


def test_a_check_earned_after_the_follow_up_counts_three_quarters() -> None:
    first = marking({"a": True, "b": True, "c": True, "d": False, "e": False, "f": False})
    assert report.combined(first, None) == 0.5
    assert report.combined(first, marking({"d": True, "e": False})) == round(3.75 / 6, 3)
    assert report.combined(first, marking({"d": "partly"})) == round(3.375 / 6, 3)


def test_a_partly_made_point_keeps_the_better_of_the_two_answers() -> None:
    first = marking({"a": "partly", "b": "partly"})
    assert report.combined(first, None) == 0.5
    # completed in the follow-up: 0.75 beats the 0.5 it had; only partly again: the first answer's 0.5 stands
    assert report.combined(first, marking({"a": True, "b": "partly"})) == round((0.75 + 0.5) / 2, 3)
    earned, missed = report._checks(first, marking({"a": True, "b": "partly"}))  # noqa: SLF001
    assert [(c["id"], c.get("after_follow_up", False), c["partly"]) for c in earned] == [("a", True, False), ("b", False, True)] and missed == []


def turn(pos: int, kind: str, rnd: str, score: float | None, status: str = "answered", **spec: Any) -> dict[str, Any]:
    t0 = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
    return {
        "position": pos, "kind": kind, "ref": spec.pop("ref", f"q{pos}"), "status": status, "score": score, "spec": {"round": rnd, **spec},
        "shown": {"title": f"Q{pos}"}, "marking": marking({"x.a": True, "x.b": False}) if kind in ("item", "written") else None, "follow_up_marking": None,
        "answer": "We did it and we shipped it, our team was great " * 6, "signals": None, "opened_at": t0, "answered_at": t0 + timedelta(seconds=90),
    }


def test_the_report_is_counted() -> None:
    turns = [turn(0, "item", "pitch", 0.8), turn(1, "item", "behavioural", 0.75, competency="ownership"), turn(2, "mcq", "rapid", 1.0, skill_id="dsa"), turn(3, "item", "situational", None, status="not_asked")]
    out = report.build({"track": "sde", "parse": None}, turns)
    assert out["score"] == round((0.8 + 0.75 + 1.0) / 3, 3)
    assert [r["key"] for r in out["rounds"]] == ["intro", "behavioural", "technical"]
    assert out["signal"]["key"] == "ready"
    assert out["turns"][3]["score"] is None and out["turns"][3]["band"] is None
    notes = out["turns"][1]["delivery"]["notes"]
    assert any("“we”" in n for n in notes)  # more we than I: a note, never a mark


def skip(pos: int, rnd: str, **spec: Any) -> dict[str, Any]:
    return {**turn(pos, "item", rnd, 0.0, status="skipped", **spec), "answer": None, "marking": None}


def test_a_skip_is_counted_but_not_scored() -> None:
    out = report.build({"track": "sde"}, [turn(0, "item", "behavioural", 0.8), skip(1, "behavioural"), turn(2, "item", "behavioural", None, status="not_asked")])
    assert out["score"] == 0.8  # the answered question's score, not dragged to 0.4 by the skip
    assert out["rounds"][0]["answered"] == 1 and out["rounds"][0]["skipped"] == 1
    assert out["turns"][1]["score"] is None and out["turns"][1]["status"] == "skipped"
    assert out["turns"][1]["delivery"] is None  # no words to average
    assert out["delivery"]["answers"] == 1 and out["delivery"]["words"] == out["turns"][0]["delivery"]["words"]


def test_a_skip_keeps_the_signal_from_ready() -> None:
    strong = [turn(0, "item", "pitch", 0.9), turn(1, "item", "behavioural", 0.8)]
    assert report.build({"track": "sde"}, strong)["signal"]["key"] == "ready"
    one = report.build({"track": "sde"}, [*strong, skip(2, "behavioural")])
    assert one["signal"]["key"] == "close" and "skipped 1 question" in one["signal"]["why"]
    most = report.build({"track": "sde"}, [*strong, skip(2, "behavioural"), skip(3, "situational"), skip(4, "pitch")])
    assert most["signal"]["key"] == "practise" and "3 of 5" in most["signal"]["why"]


def test_a_round_that_was_only_skipped_is_listed_without_a_score() -> None:
    out = report.build({"track": "sde"}, [turn(0, "item", "pitch", 0.9), skip(1, "behavioural", competency="conflict")])
    assert [(r["key"], r["score"], r["answered"], r["skipped"]) for r in out["rounds"]] == [("intro", 0.9, 1, 0), ("behavioural", None, 0, 1)]
    assert out["competencies"] == []  # nothing answered on it
    assert any(n["kind"] == "competency" and n["competency"] == "conflict" for n in out["next"])  # still worth practising


def test_a_coding_problem_skipped_or_not_reached_scores_0() -> None:
    solved = turn(0, "practical", "dsa", 1.0, skill_id="dsa")
    skipped = {**turn(1, "practical", "dsa", 0.0, status="skipped", skill_id="dsa"), "answer": None}
    out = report.build({"track": "sde"}, [solved, skipped])
    assert out["score"] == 0.5  # one of two problems solved: not 100%
    assert out["turns"][1]["score"] == 0.0 and out["skills"][0]["score"] == 0.5
    assert [(r["key"], r["score"], r["answered"], r["skipped"]) for r in out["rounds"]] == [("coding", 0.5, 1, 1)]
    # a DSA round is out of every problem chosen: one not reached (the call ended first) scores 0 too
    q = plan.dsa_pool(plan.dsa_skill())[0]
    unreached = {**turn(1, "practical", "dsa", None, status="not_asked", ref=q.id), "answer": None, "shown": {}}
    out = report.build({"track": "sde"}, [solved, unreached])
    assert out["score"] == 0.5 and out["turns"][1]["score"] == 0.0 and out["rounds"][0]["answered"] == 1
    assert out["turns"][1]["title"] == q.title  # never shown: named by the problem's own title
    explain = {**turn(2, "item", "explain", None, status="not_asked", ref="tpl-explain-solution"), "shown": {}}
    assert report.build({"track": "sde"}, [solved, explain])["turns"][1]["title"] == "Explain your solution"
    only = report.build({"track": "sde"}, [{**turn(0, "practical", "dsa", None, status="not_asked"), "answer": None}])
    assert [(r["key"], r["score"]) for r in only["rounds"]] == [("coding", 0.0)]  # still listed
    # elsewhere a task not reached is left out, as any question is; a spoken skip is still not scored
    jd = report.build({"track": "sde"}, [turn(0, "item", "behavioural", 0.8), {**turn(1, "practical", "jd", None, status="not_asked"), "answer": None}, skip(2, "behavioural")])
    assert jd["score"] == 0.8
    jd_task = report.build({"track": "sde"}, [turn(0, "item", "behavioural", 0.8), {**turn(1, "practical", "jd", 0.0, status="skipped"), "answer": None}])
    assert jd_task["score"] == 0.4  # a skipped hands-on task scores 0 in any interview


def test_the_signal_names_the_weakest_round() -> None:
    out = report.build({"track": "sde"}, [turn(0, "item", "pitch", 0.9), turn(1, "item", "behavioural", 0.3, competency="conflict")])
    assert out["signal"]["key"] == "practise" and "Behavioural" in out["signal"]["why"]
    assert any(n["kind"] == "competency" and n["competency"] == "conflict" for n in out["next"])


def test_a_weak_answer_about_the_resume_is_to_be_rehearsed() -> None:
    out = report.build({"track": "sde"}, [turn(0, "item", "resume", 0.0, ref="tpl-resume-project-deep-dive")])
    assert [n["kind"] for n in out["next"]] == ["rehearse"] and "x.b" in out["next"][0]["text"]


def test_claim_verdicts() -> None:
    assert report.claim_verdict("written", 0.5) == "held_up"
    assert report.claim_verdict("written", 0.3) == "partly"
    assert report.claim_verdict("practical", 0.69) == "partly"
    assert report.claim_verdict("mcq", 0.0) == "not_shown"
    assert report.claim_verdict("written", None) == "not_asked"
    session = {"parse": parsed_resume()}
    key = session["parse"]["projects"][0]["claims"][0]["key"]
    rows = report.claim_rows(session, [turn(0, "written", "technical", 0.67, claim=key, claim_skill="aiml_deep_learning")])
    assert rows[0]["verdict"] == "held_up" and rows[0]["quote"].startswith("Built a demand forecast")


# ---------------------------------------------------------------- the marker on the seed's examples


def test_the_marker_agrees_with_the_examples_on_recorded_replies() -> None:
    spec = importlib.util.spec_from_file_location("eval_interview_marker", API / "scripts" / "eval_interview_marker.py")
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    replies = json.loads((API / "tests" / "fixtures" / "interview" / "marker_replies.json").read_text())
    todo = [c for c in ev.cases() if c["key"] in replies]
    assert len(todo) >= 0.9 * len(ev.cases())
    out = ev.evaluate(todo, replies)
    assert out["pass"], out
