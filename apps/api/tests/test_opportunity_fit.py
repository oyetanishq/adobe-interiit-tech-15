"""The opportunity fit score (api/opportunity_fit.py): goal fit, readiness, time, eligibility and the sentences
built from them. A hand-made student stands in for mastery, the record and the roadmap."""

from datetime import date

from api.opportunity_fit import GoalSkill, Student, next_cycle, score

TODAY = date(2026, 12, 1)  # a Tuesday


def student(**kw):
    skills = {
        "programming": GoalSkill("programming", "Programming", 0.4, 0.2, [3, 2, 3], minutes_left=60),
        "dsa": GoalSkill("dsa", "DSA", 0.4, 0.8, [1, 0, 0], minutes_left=600),
        "version_control_tooling": GoalSkill("version_control_tooling", "Git", 0.2, None, []),
    }
    base = dict(
        today=TODAY,
        goal_name="Backend SDE",
        goal_domain="sde",
        skills=skills,
        names={"programming": "Programming", "dsa": "DSA", "version_control_tooling": "Git", "web_backend": "Web"},
        year=3,
        programme="B.Tech Computer Science",
        cgpa=8.1,
        free=lambda start, end: 60 * ((end - start).days + 1),  # an hour a day
    )
    return Student(**{**base, **kw})


def item(**kw):
    base = {
        "id": "OPP-X",
        "domain": "sde",
        "required": {"programming": 2},
        "exercises": ["programming", "dsa"],
        "effort": {"prep": 60, "weekly": 120, "weeks": 2},
        "window": {"kind": "ongoing"},
        "source": {"checked": "2026-11-29"},
    }
    return {**base, **kw}


def test_goal_fit_is_the_weighted_share_of_what_is_left():
    # left: programming 0.4*0.2=0.08, dsa 0.4*0.8=0.32, git (untested) 0.2*1=0.2 -> total 0.6
    m = score(item(), student())
    assert m["fit"] == round(0.40 / 0.60, 3)
    assert [b["skill_id"] for b in m["builds"]] == ["dsa", "programming"]  # biggest gap first
    assert m["why"] == "This builds DSA and Programming: 67% of what's left for your Backend SDE goal."


def test_untested_skills_count_as_left_and_say_so():
    m = score(item(exercises=["version_control_tooling"]), student())
    assert m["fit"] == round(0.2 / 0.6, 3)
    assert "Git has no evidence yet, so all of it counts as left to do." in m["reasons"]


def test_other_domains_and_no_goal_have_no_fit():
    assert score(item(domain="chemical"), student())["fit"] == 0
    m = score(item(), student(goal_domain=None, goal_name=None, skills={}))
    assert m["fit"] == 0 and "Set a goal" in m["why"]


def test_readiness_is_the_share_of_each_required_level_shown():
    # programming topics shown at 3, 2, 3 against level 2 -> all full; dsa 1, 0, 0 against 2 -> 1/6
    m = score(item(required={"programming": 2, "dsa": 2}), student())
    assert m["readiness"] == round((1 + 1 / 6) / 2, 3)
    assert m["mode"] == "prepare"
    assert any(r.startswith("Your readiness is 58%. Act now needs 70%. DSA is at 17% of level 2.") for r in m["reasons"])
    assert m["next"][0] == "Build DSA (10 h of modules left) on your roadmap first."


def test_unknown_readiness_is_not_zero():
    m = score(item(required={"version_control_tooling": 1}), student())
    assert m["readiness"] is None
    assert any(r.startswith("Not tested yet: Git") for r in m["reasons"])
    m = score(item(required={"web_backend": 1}), student())  # outside the goal
    assert m["readiness"] is None
    m = score(item(required={"programming": 2, "web_backend": 1}), student())  # the measurable ones still count
    assert m["readiness"] == 1
    assert "Web isn't part of your goal, so we can't measure it." in m["reasons"]


def test_ready_eligible_and_it_fits_the_plan_means_act_now():
    m = score(item(), student())
    assert m["readiness"] == 1 and m["time"]["fits"] and m["eligible"]
    assert m["mode"] == "act"
    assert m["time"]["needed_minutes"] == 60 + 120 * 2


def test_not_enough_free_time_is_reported_with_the_numbers():
    m = score(item(effort={"prep": 600, "weekly": 900, "weeks": 2}), student(free=lambda a, b: 300, spare=lambda after: 600))
    assert m["time"] == {"needed_minutes": 2400, "free_minutes": 300, "borrowed_minutes": 0, "fits": False}
    assert m["mode"] == "later"
    assert any(r.startswith("It takes about 40 h. Your plan has 15 h free before") for r in m["reasons"])


def test_a_full_roadmap_can_borrow_its_spare_time():
    m = score(item(), student(free=lambda a, b: 60, spare=lambda after: 1000))
    assert m["time"] == {"needed_minutes": 300, "free_minutes": 60, "borrowed_minutes": 240, "fits": True}
    assert m["mode"] == "act"
    assert any("so 4 h of it comes from the spare time kept before your goal date" in r for r in m["reasons"])


def test_eligibility_from_the_record():
    rules = {"year": 4, "cgpa": 8.5, "age": 18, "team": [3, 3]}
    m = score(item(eligibility=rules), student())
    rows = {r["label"]: r["pass"] for r in m["eligibility"]}
    assert rows == {"Year 4 or above": False, "CGPA 8.5 or above": False, "18 or older": None, "Team of 3": None}
    assert not m["eligible"] and m["mode"] == "later"
    assert "Not eligible yet: year 4 or above (you are in year 3)." in m["reasons"]


def test_backlog_and_exam_clash_hold_it_back():
    exams = [{"name": "End-semester exams", "start": "2026-12-05", "end": "2026-12-15"}]
    m = score(item(), student(exams=exams))
    assert m["mode"] == "later"
    assert any("End-semester exams run 5 Dec 2026" in r for r in m["reasons"])
    assert score(item(), student(active_backlogs=1))["mode"] == "later"


def test_cycles():
    ongoing = next_cycle({"kind": "ongoing"}, 2, TODAY)
    assert ongoing["starts"] == date(2026, 12, 7) and ongoing["ends"] == date(2026, 12, 20)
    assert next_cycle({"kind": "announced", "note": "x"}, 2, TODAY) is None
    # March-April: this year's is past, so next year's; work starts the Monday after it closes
    annual = next_cycle({"kind": "annual", "months": [3, 4]}, 12, TODAY)
    assert (annual["opens"], annual["closes"], annual["confidence"]) == (date(2027, 3, 1), date(2027, 4, 30), "estimated")
    assert annual["starts"] == date(2027, 5, 3)
    # a window that wraps the year end (Nov-Jan) is still open today
    wrap = next_cycle({"kind": "annual", "months": [11, 1]}, 1, TODAY)
    assert wrap["opens"] == date(2026, 11, 1) and wrap["closes"] == date(2027, 1, 31)
    confirmed = {"opens": "2027-01-10", "closes": "2027-02-01", "starts": "2027-02-10", "ends": "2027-03-01"}
    assert next_cycle({"kind": "annual", "months": [1, 2], "confirmed": confirmed}, 3, TODAY)["confidence"] == "confirmed"


def test_estimated_or_far_windows_are_not_act_now():
    m = score(item(window={"kind": "annual", "months": [12, 12]}), student())
    assert m["mode"] == "later"
    assert "The window is based on past years. This year's dates aren't confirmed." in m["reasons"]
