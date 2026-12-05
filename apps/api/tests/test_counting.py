"""Which answers count (api.answers), the skill check's movement (api.diagnostic), written grading (api.llm)
and timed sets (api.sets). The pure parts only: no database."""

import pytest

from api import answers, diagnostic, llm, sets


# ---------------------------------------------------------------- which answers count


def judge(**kw):
    base = {"kind": "mcq", "answer": "b", "response_ms": 5000, "status": "graded", "seen": False, "shown_as_example": False}
    return answers.judge(**{**base, **kw})


def test_a_first_careful_answer_counts():
    assert judge() is None
    assert judge(response_ms=None) is None  # checks that do not time each answer


def test_a_repeated_question_never_counts():
    assert judge(seen=True) == "repeat"


def test_a_question_seen_as_a_worked_example_never_counts():
    assert judge(shown_as_example=True) == "example"


def test_a_rushed_answer_does_not_count_but_not_sure_always_does():
    assert judge(response_ms=900) == "rushed"
    assert judge(response_ms=900, answer=answers.NOT_SURE) is None
    assert judge(status="failed") == "rushed"  # how a quick answer was stored before this rule
    assert judge(status="failed", answer=answers.NOT_SURE) is None


def test_a_quick_submit_of_a_task_is_not_a_guess():
    assert judge(kind="practical", answer="solution.py", response_ms=500) is None


# ---------------------------------------------------------------- the skill check


@pytest.mark.parametrize(
    ("confidence", "overall", "start"),
    [(0, None, 0), (1, None, 0), (2, None, 0), (3, None, 3), (4, None, 5), (-1, "beginner", 0), (-1, "intermediate", 3), (None, "advanced", 5), (None, None, 0)],
)
def test_three_ratings_give_three_starting_topics(confidence, overall, start):
    assert diagnostic._start(6, confidence, overall)[0] == start


def skill(n: int, start: int, budget: int = 3) -> dict:
    return {"skill_id": "s", "topics": [{"topic_id": f"t{i}"} for i in range(n)], "budget": budget, "lo": 0, "hi": n - 1, "cur": start, "tested": []}


def walk(n: int, start: int, outcomes: str, budget: int = 3) -> list[int]:
    """The topics a skill's check visits: P is a pass, M a miss."""
    sk = skill(n, start, budget)
    diag = {"skills": [sk], "turn": 0}
    seen = []
    for o in outcomes:
        if sk["cur"] is None:
            break
        seen.append(sk["cur"])
        diagnostic._close_topic(diag, sk, o == "P")
    return seen


def test_a_pass_moves_deeper_and_a_miss_moves_back():
    assert walk(6, 3, "PP") == [3, 5]  # middle, then the last
    assert walk(6, 3, "PM") == [3, 5, 4][:2]
    assert walk(6, 3, "PMP") == [3, 5, 4]
    assert walk(6, 3, "MMM") == [3, 1, 0]
    assert walk(6, 0, "M") == [0]  # nothing below the first topic
    assert walk(6, 0, "PPP") == [0, 3, 5]
    assert walk(6, 5, "MPM") == [5, 2, 4]
    assert walk(6, 5, "P") == [5]  # nothing above the last


def test_the_check_stops_at_the_skills_budget():
    assert walk(6, 0, "PPP", budget=1) == [0]
    assert walk(6, 0, "PPP", budget=2) == [0, 3]


def test_the_same_student_gets_the_same_order_and_two_students_differ():
    topic = "dsa.graphs"
    a1 = [q.id for q in diagnostic._pool(1, topic, set())]
    a2 = [q.id for q in diagnostic._pool(1, topic, set())]
    b = [q.id for q in diagnostic._pool(2, topic, set())]
    assert a1 == a2 and a1 != b and sorted(a1) == sorted(b)
    # a retake never repeats: questions already met are left out
    assert a1[0] not in [q.id for q in diagnostic._pool(1, topic, {a1[0]})]


# ---------------------------------------------------------------- timed sets


def test_a_coding_mock_passes_with_two_tasks_fully_solved():
    assert sets.score("coding_mock", [{"score": 1.0}, {"score": 1.0}, {"score": 0.4}])["passed"]
    assert not sets.score("coding_mock", [{"score": 1.0}, {"score": 0.9}, {"score": None}])["passed"]  # 90% is not every hidden test


def test_a_timed_quiz_passes_at_70_percent_and_unanswered_counts_as_wrong():
    assert sets.score("mixed_set", [{"score": 1.0}] * 9 + [{"score": 0.0}] * 3)["passed"]
    assert not sets.score("mixed_set", [{"score": 1.0}] * 8 + [{"score": None}] * 4)["passed"]
    assert sets.score("interview_set", [{"score": 0.8}, {"score": 0.8}, {"score": 0.7}])["passed"]
    assert not sets.score("interview_set", [{"score": 0.8}, {"score": 0.8}, {"score": None}])["passed"]


def test_every_goal_has_its_own_bar():
    assert {b.get("kind") or b["tasks"] for b in sets.GOAL_BARS["sde_backend"]} == {"coding_mock", "interview_set", "sql_set"}
    assert all(b.get("kind", "mixed_set") in sets.KINDS for bars in sets.GOAL_BARS.values() for b in bars)


# ---------------------------------------------------------------- written answers with a marking guide

GUIDE = {"criteria": [
    {"id": "a", "rubric": "Say what happened.", "checks": [{"id": "a.1", "earns": "Names the problem.", "not_enough": ""}, {"id": "a.2", "earns": "Names their role.", "not_enough": ""}]},
    {"id": "b", "rubric": "Say how it ended.", "checks": [{"id": "b.1", "earns": "Gives the result.", "not_enough": ""}, {"id": "b.2", "earns": "Gives one lesson.", "not_enough": ""}]},
]}
ANSWER = "The nightly test kept failing. I owned the retry module.  It passed fifty runs after my fix."


def test_points_are_counted_in_code_from_the_checks_found():
    reply = {"checks": [{"id": "a.1", "found": True, "quote": "The nightly test kept failing"}, {"id": "a.2", "found": True, "quote": "I owned the retry module"},
                        {"id": "b.1", "found": True, "quote": "it passed fifty   runs after my fix"}, {"id": "b.2", "found": False, "quote": ""}], "feedback": "Add a lesson."}
    out = llm.score_checks(GUIDE, ANSWER, reply)
    assert (out["points"], out["out_of"], out["score"]) == (3, 4, 0.75)
    assert [c["met"] for c in out["criteria"]] == ["yes", "partly"]
    assert "Gives one lesson." in out["criteria"][1]["comment"]


def test_a_point_needs_a_quote_that_is_really_in_the_answer():
    reply = {"checks": [{"id": "a.1", "found": True, "quote": "The nightly test kept failing"}, {"id": "a.2", "found": True, "quote": "I led the whole team to success"},
                        {"id": "b.1", "found": True, "quote": ""}, {"id": "b.2", "found": True, "quote": "fix"}]}
    out = llm.score_checks(GUIDE, ANSWER, reply)
    assert [c["found"] for c in out["checks"]] == [True, False, False, False]  # invented, empty and too short to prove anything


def test_a_quote_may_differ_in_punctuation_and_fillers():
    spoken = "Uh, the nightly test kept failing, so I, um, owned the retry module."
    assert llm.quoted("the nightly test kept failing so I owned the retry module", spoken)
    assert llm.quoted("“The nightly test kept failing… so I owned the retry module.”", spoken)


def test_a_quote_shortened_with_dots_needs_every_piece_in_order():
    said = "You create an account, then you link your GitHub repo. Whenever you open a new PR it searches for bugs and writes a summary."
    assert llm.quoted("you create an account ... whenever you open a new PR ... it searches for bugs", said)
    assert not llm.quoted("whenever you open a new PR ... you create an account", said)  # out of order
    assert not llm.quoted("you create an account ... I built the bug finder", said)  # a piece that isn't there
    assert not llm.quoted("you ... built ... the bug finder", said)  # single words picked out: never enough


def test_half_points_only_where_the_marking_allows_them():
    reply = {"checks": [{"id": "a.1", "found": True, "quote": "The nightly test kept failing"}, {"id": "a.2", "found": "partly", "quote": "I owned the retry module"},
                        {"id": "b.1", "found": "partly", "quote": "I led the team"}, {"id": "b.2", "found": False, "quote": ""}]}
    half = llm.score_checks(GUIDE, ANSWER, reply, partial=True)
    assert [c["credit"] for c in half["checks"]] == [1.0, 0.5, 0.0, 0.0]  # b.1's quote isn't in the answer
    assert (half["points"], half["score"]) == (1.5, 0.375) and half["checks"][1]["partly"] and not half["checks"][1]["found"]
    assert [c["met"] for c in half["criteria"]] == ["partly", "no"] and "Only partly: Names their role." in half["criteria"][0]["comment"]
    assert llm.score_checks(GUIDE, ANSWER, reply)["points"] == 1  # a bank task: "partly" is no point


def test_a_check_the_model_left_out_is_not_found():
    assert llm.score_checks(GUIDE, ANSWER, {"checks": []})["points"] == 0


def test_the_drafted_marking_guides_are_well_formed():
    from api import bank, questions

    qs = bank.build(questions.records()).questions  # the test seed (the old bank's questions), read without a database
    guided = [q for q in qs.values() if q.marking]
    assert len(guided) == len([q for q in qs.values() if q.kind == "written"]) == 60  # every written task
    for q in guided:
        ids = [ch["id"] for c in q.marking["criteria"] for ch in c["checks"]]
        assert len(ids) == len(set(ids)) == 6, q.id
        assert {e["label"] for e in q.marking["examples"]} == {"strong", "middle", "weak"}, q.id
        assert all(set(e["found"]) <= set(ids) for e in q.marking["examples"]), q.id
        assert "marking" not in bank.public(q)  # the guide never goes to the browser


def test_the_grading_is_found_in_a_messy_reply():
    reply = '<reasoning>Check {a.1}: the answer says {"x": 1}.</reasoning>\n{\n{"checks": [{"id": "a.1", "found": true, "quote": "q"}], "feedback": "f"}'
    assert llm._reply_json(reply)["checks"][0]["id"] == "a.1"
    assert llm._reply_json('Here it is: {"criteria": [], "score": 0.5} thanks')["score"] == 0.5
    with pytest.raises(ValueError):
        llm._reply_json("no json here")
