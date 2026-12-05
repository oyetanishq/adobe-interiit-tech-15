"""Career goals with add-on tracks (docs/roadmap/career-goals.md): pure engine tests on the four domains' goals.json."""

from __future__ import annotations

from dataclasses import replace

import pytest

from api.engine import kb
from api.roadmap import kb as K
from api.roadmap import tracks as T
from api.roadmap.build import build_plan
from api.roadmap.kb import Goal, GoalTopic, KBError
from api.roadmap.verify import verify
from tests.test_evidence import TODAY, profile

DOMAINS = ("sde", "aiml", "cbf", "chemical")
DS = "aiml:@data_scientist"


def career_goals() -> list[str]:
    return [f"{d}:@{g}" for d in DOMAINS for g in kb().domains[d].goals]


def test_every_domain_has_career_goals_listed_beside_the_basics() -> None:
    for d in DOMAINS:
        assert kb().domains[d].goals, f"{d} has no goals.json"
        for g in kb().domains[d].goals:
            assert dict.__contains__(kb().variants, f"{d}:@{g}")


@pytest.mark.parametrize("gid", career_goals())
def test_every_career_goal_plans_and_verifies(gid: str) -> None:
    p = profile(gid)
    plan = build_plan(kb(), p, [], TODAY)
    assert plan["modules"] and verify(kb(), p, [], plan) == []
    assert {kb().modules[m].topic_id for m in plan["modules"]} <= kb().variants[gid].only_topics


@pytest.mark.parametrize("gid", career_goals())
def test_a_goal_targets_take_their_importance_and_what_they_need_comes_with_them(gid: str) -> None:
    s = T.spec(gid)
    d = kb().domains[s.domain]
    v = kb().variants[gid]
    own = T.goal_targets(kb(), d, d.goals[s.goal])
    assert v.only_topics == T.closure(kb(), set(own))
    for tid, imp in own.items():
        assert v.topic_necessity[tid] >= T.NECESSITY[imp]
        if imp == "MUST":
            for pre in T.closure(kb(), {tid}):
                assert v.topic_necessity[pre] == 100, f"{pre} is needed by MUST {tid}"
    assert set(v.stages.values()) == {0}


def test_the_example_goal_brings_topics_in_from_tracks_skills_and_single_topics_less_the_excluded() -> None:
    """The goals.json example in docs/roadmap/career-goals.md (decision 1)."""
    d = kb().domains["aiml"]
    g = Goal(
        "example", "Data scientist", "",
        tracks=("foundations",),
        skills=(("aiml_classical_ml", "SHOULD", 2),),
        topics={
            "aiml_math_statistics.statistics_inference": GoalTopic("MUST"),
            "core_data.sql_querying": GoalTopic("MUST"),
            "aiml_classical_ml.ab_testing": GoalTopic("MUST"),
            "aiml_classical_ml.time_series_forecasting": GoalTopic("COULD"),
        },
        exclude=("aiml_classical_ml.glm_generative_classifiers",),
    )
    K._check_goals(kb(), replace(d, goals={"example": g}))
    got = T.goal_targets(kb(), d, g)
    for tid in d.tracks["foundations"].targets:
        assert got[tid] == d.tracks["foundations"].importance_of(tid)
    assert got["aiml_python_data.data_visualization"] == "SHOULD"
    assert got["aiml_classical_ml.decision_trees_ensembles"] == "SHOULD", "a tier-2 Classical ML topic, through skills"
    assert got["aiml_classical_ml.ml_fundamentals"] == "MUST", "Foundations' MUST beats the skill's SHOULD"
    assert got["aiml_classical_ml.ab_testing"] == "MUST", "a single topic overrides the skill's SHOULD"
    assert got["aiml_classical_ml.time_series_forecasting"] == "COULD", "tier 3, so only through topics"
    assert got["core_data.sql_querying"] == "MUST"
    assert "aiml_classical_ml.svm_kernels" not in got, "tier 3 is above the skill's level"
    assert "aiml_classical_ml.glm_generative_classifiers" not in got


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"tracks": ("nope",)}, "names track"),
        ({"skills": (("aiml_classical_ml", "VERY", 2),)}, "importance of skill"),
        ({"skills": (("aiml_reinforcement_learning", "MUST", 1),)}, "no aiml topic at level 1"),
        ({"topics": {"sde_web_development.backend_apis_nodejs": GoalTopic("MUST")}}, "not a aiml topic"),
        ({"topics": {"aiml_classical_ml.ab_testing": GoalTopic("MUST", level=1)}}, "leaves none of its modules"),
        ({"exclude": ("aiml_classical_ml.svm_kernels",)}, "none of its tracks or skills bring in"),
        ({"tracks": ("foundations",), "exclude": ("aiml_math_statistics.probability_basics",)}, "needs it first"),
        ({"suggested_tracks": ("nope",)}, "suggests track"),
        ({"goal_id": "nlp"}, "same id as a track"),
    ],
)
def test_a_bad_goal_is_refused_at_load_time(change: dict, message: str) -> None:
    d = kb().domains["aiml"]
    g = replace(Goal("bad", "Bad", "", topics={"aiml_classical_ml.ab_testing": GoalTopic("MUST")}), **change)
    with pytest.raises(KBError, match=message):
        K._check_goals(kb(), replace(d, goals={g.goal_id: g}))


def test_an_id_with_a_reserved_character_is_refused() -> None:
    d = kb().domains["aiml"]
    g = Goal("a@b", "Bad", "", topics={"aiml_classical_ml.ab_testing": GoalTopic("MUST")})
    with pytest.raises(KBError, match="BAD_GOALS"):
        K._check_goals(kb(), replace(d, goals={g.goal_id: g}))


def test_depths_count_from_the_track_own_lowest_tier() -> None:
    d = kb().domains["aiml"]
    tiers = sorted({kb().topics[x].level for x in d.tracks["nlp"].targets})
    basics = T.track_targets(kb(), d, "nlp", T.BASICS)
    assert basics and {kb().topics[x].level for x in basics} == {tiers[0]}
    assert set(T.track_targets(kb(), d, "nlp", T.FULL)) == set(d.tracks["nlp"].targets)
    for t in d.tracks:
        assert T.track_targets(kb(), d, t, T.BASICS), f"{t} at Basics is empty"
        assert T.depth_options(kb(), d, t)[-1] == T.FULL


def test_the_id_is_canonical() -> None:
    k = kb()
    d = k.domains["aiml"]
    assert T.make_id(k, "aiml", ["data_science"], goal="data_scientist") == DS, "an add-on the goal covers in full is left out"
    assert T.make_id(k, "aiml", ["nlp@1", "vision", "nlp@1"], goal="data_scientist") == "aiml:@data_scientist+nlp@1+vision"
    # a depth that takes the same topics as Full is written without @, and the shallowest of equal depths is kept
    for t in d.tracks:
        for dep in (T.BASICS, T.WORKING):
            got = T.make_id(k, "aiml", [f"{t}@{dep}"])
            assert got.endswith(t) or got.endswith(f"{t}@{T.canonical_depth(k, d, t, dep)}")
    with pytest.raises(KBError, match="no goal"):
        T.make_id(k, "aiml", [], goal="nope")
    with pytest.raises(KBError, match="depth"):
        T.make_id(k, "aiml", ["nlp@7"], goal="data_scientist")
    assert "aiml:@data_scientist+nlp@3" not in k.variants, "not canonical: Full has no @"
    assert "aiml:nlp+@data_scientist" not in k.variants


def test_an_addon_comes_after_the_goal_and_is_at_most_should() -> None:
    k = kb()
    gid = T.make_id(k, "aiml", ["nlp"], goal="data_scientist")
    v, goal = k.variants[gid], k.variants[DS]
    added = v.only_topics - goal.only_topics
    assert added
    assert all(v.topic_necessity[t] <= T.ADDON_CAP for t in added), "an add-on never outranks the goal"
    assert all(v.stages[t] == 1 for t in added) and all(v.stages[t] == 0 for t in goal.only_topics)
    assert all(v.topic_necessity[t] == goal.topic_necessity[t] for t in goal.only_topics), "the goal's own topics keep theirs"
    assert v.name == "Data scientist + NLP and LLMs"


def test_basics_takes_less_than_full() -> None:
    k = kb()
    basics, full = k.variants["aiml:@data_scientist+nlp@1"], k.variants["aiml:@data_scientist+nlp"]
    assert basics.only_topics < full.only_topics
    assert basics.name == "Data scientist + NLP and LLMs (basics)"


def test_two_addons_keep_the_order_they_were_added_in() -> None:
    k = kb()
    v = k.variants["aiml:@data_scientist+vision+nlp@1"]
    d = k.domains["aiml"]
    vision_only = T.closure(k, set(d.tracks["vision"].targets)) - k.variants[DS].only_topics
    assert vision_only and all(v.stages[t] == 1 for t in vision_only)
    assert max(v.stages.values()) == 2


def test_added_and_dropped_topics_work_on_a_career_goal_as_on_tracks() -> None:
    k = kb()
    ts = "aiml_classical_ml.time_series_forecasting"
    dropped = T.make_id(k, "aiml", [], drop=[ts], goal="data_scientist")
    assert dropped == f"{DS};drop={ts}" and ts not in k.variants[dropped].only_topics
    rl = "aiml_reinforcement_learning.policy_gradient_rl"
    if rl in k.topics:
        added = T.make_id(k, "aiml", [], add=[rl], goal="data_scientist")
        assert k.variants[added].topic_necessity[rl] == 100, "a topic the student asked for is MUST"


def test_spec_reads_back_what_make_id_writes() -> None:
    s = T.spec("aiml:@data_scientist+nlp@1+vision;add=x;drop=y")
    assert (s.domain, s.goal, s.tracks, s.depth("nlp"), s.depth("vision"), s.add, s.drop) == (
        "aiml", "data_scientist", ("nlp", "vision"), T.BASICS, T.FULL, ("x",), ("y",),
    )
    assert T.parse("aiml:@data_scientist+nlp@1") == ("aiml", ["nlp"], [], [])
    assert T.is_career_goal(DS) and not T.is_career_goal("aiml:foundations")
    for bad in ("aiml:@", "aiml:@ds+nlp@9", "aiml:@ds;what=1"):
        with pytest.raises(KBError):
            T.spec(bad)


def test_an_old_track_id_can_take_a_depth_too() -> None:
    k = kb()
    v = k.variants["sde:foundations+system_design@1"]
    assert v.only_topics < k.variants["sde:foundations+system_design"].only_topics
