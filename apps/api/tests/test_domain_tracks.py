"""Domain goals made of tracks (docs/roadmap/domain-roadmaps.md): pure engine tests on the four generated domains."""

from __future__ import annotations

from datetime import date

import pytest

from api.engine import kb
from api.roadmap import tracks as T
from api.roadmap.build import build_plan, goal_items
from api.roadmap.coverage import owned_modules
from api.roadmap.kb import KBError
from api.roadmap.state import build_state
from api.roadmap.verify import verify
from tests.test_evidence import TODAY, profile

DOMAINS = ("sde", "aiml", "cbf", "chemical")
BACKEND = "sde:foundations+backend"


def topic(domain: str, skill: str) -> str:
    """A graph skill's topic id in the engine (its area prefix is found, not spelled out). A skill merged into a
    shared topic (docs/roadmap/shared-skills.md) resolves to that topic through its alias."""
    found = next((t for t, d in kb().topic_domain.items() if d == domain and t.endswith(f".{skill}")), None)
    if found is not None:
        return found
    return kb().resolve(next(a for a in kb().aliases if a.startswith(f"{domain}_") and a.endswith(f".{skill}")))


def topic_order(plan: dict) -> list[str]:
    out: list[str] = []
    for d in plan["days"]:
        for e in d["entries"]:
            mid = e.get("module_id") if e["kind"] != "semester" else None  # a course's own modules are not the goal's order
            if mid and kb().modules[mid].topic_id not in out:
                out.append(kb().modules[mid].topic_id)
    return out


@pytest.mark.parametrize("domain", DOMAINS)
def test_every_domain_lists_one_base_goal_that_plans_and_verifies(domain: str) -> None:
    gid = f"{domain}:foundations"
    assert gid in kb().variants and dict.__contains__(kb().variants, gid)
    p = profile(gid)
    plan = build_plan(kb(), p, [], TODAY)
    assert plan["modules"] and verify(kb(), p, [], plan) == []
    assert {kb().modules[m].topic_id for m in plan["modules"]} <= kb().variants[gid].only_topics


@pytest.mark.parametrize("domain", DOMAINS)
def test_every_module_of_a_domain_has_a_resource_with_a_format(domain: str) -> None:
    mods = kb().domain_modules(domain)
    assert mods
    missing = [m for m in mods if not kb().resources.get(m) and not m.endswith(".self_study")]
    assert missing == []
    assert all(r.format for m in mods for r in kb().resources.get(m, []))



@pytest.mark.parametrize("gid", [*(f"{d}:foundations" for d in DOMAINS), BACKEND])
def test_the_study_order_leaves_a_skill_only_when_nothing_of_it_is_ready(gid: str) -> None:
    """Skills of equal weight used to take turns (the first topic of each, then the second of each), so one skill's
    topics were scattered over the roadmap and its island on My Journey was numbered 1, 4, 10. The order now stays
    on a skill while one of its modules of the same stage is ready, and moves on only when prerequisites say so."""
    K = kb()
    variant = K.variants[gid]
    p = profile(gid)
    items, edges = goal_items(K, variant, build_state(K, p, []), owned_modules(K, p, TODAY, date.fromisoformat(p["goal"]["hard_date"])))
    needs: dict[str, set[str]] = {}
    for a, b in edges:
        needs.setdefault(b, set()).add(a)
    skill = lambda mid: K.topics[K.modules[mid].topic_id].skill_id  # noqa: E731
    stage = lambda mid: variant.stages.get(K.modules[mid].topic_id, 99)  # noqa: E731
    order = [it.module_id for it in items]
    placed: set[str] = set()
    for prev, mid in zip(order, order[1:]):
        placed.add(prev)
        if skill(mid) == skill(prev):
            continue
        left = [m for m in order if m not in placed and m != mid and skill(m) == skill(prev) and stage(m) <= stage(mid) and needs.get(m, set()) <= placed]
        assert left == [], f"{gid}: moved from {prev} to {mid} with {left} of the same skill ready"

def test_adding_backend_pulls_in_what_it_needs_and_repeats_nothing() -> None:
    base = kb().variants["sde:foundations"].only_topics
    backend = kb().variants[BACKEND].only_topics
    added = backend - base
    assert base < backend
    # the backend targets, plus what they need first through hard links (JavaScript is not a backend target)
    assert {topic("sde", "databases_and_sql"), topic("sde", "backend_apis_nodejs"), topic("sde", "javascript_programming")} <= added
    assert topic("sde", "python_core_programming") not in added


def test_the_basics_come_first_then_each_track_in_the_order_it_was_added() -> None:
    gid = T.make_id(kb(), "sde", ["security", "backend"])
    assert gid == "sde:foundations+security+backend"
    v = kb().variants[gid]
    plan = build_plan(kb(), profile(gid), [], TODAY)
    order = topic_order(plan)
    stage = [v.stages[t] for t in order]
    assert stage == sorted(stage), "no topic of a later track comes before one of an earlier track"
    assert order.index(topic("sde", "python_core_programming")) < order.index(topic("sde", "cryptography")) < order.index(topic("sde", "backend_apis_nodejs"))


def test_goal_ids_are_canonical_and_checked() -> None:
    k = kb()
    assert T.make_id(k, "sde", ["backend", "foundations", "backend"]) == BACKEND
    db = topic("sde", "databases_and_sql")
    assert T.make_id(k, "sde", ["backend"], add=[db]) == BACKEND, "an added topic the tracks already plan is left out"
    with pytest.raises(KBError, match="no track"):
        T.make_id(k, "sde", ["nope"])
    with pytest.raises(KBError, match="not a topic of sde"):
        T.make_id(k, "sde", [], add=[topic("aiml", "linear_regression")])
    assert "sde:backend+foundations" not in k.variants, "a non-canonical id is not a goal"
    assert "sde:nope" not in k.variants and "nope" not in k.variants


def test_a_single_added_topic_comes_with_what_it_needs() -> None:
    react = topic("sde", "frontend_react_redux")
    gid = T.make_id(kb(), "sde", [], add=[react])
    v = kb().variants[gid]
    assert react in v.only_topics and topic("sde", "javascript_programming") in v.only_topics
    assert verify(kb(), profile(gid), [], build_plan(kb(), profile(gid), [], TODAY)) == []


def test_dropping_a_topic_another_target_needs_keeps_it_and_says_why() -> None:
    db = topic("sde", "databases_and_sql")
    sockets = topic("sde", "sockets_and_network_io")
    assert T.needed_by(kb(), BACKEND, sockets) == [] or sockets in T.targets(kb(), BACKEND)
    gid = T.make_id(kb(), "sde", ["backend"], drop=[sockets])
    assert sockets not in kb().variants[gid].only_topics or T.needed_by(kb(), gid, sockets)
    # databases is a target of Backend and needed by nothing else in it: dropping it takes it out
    gid2 = T.make_id(kb(), "sde", ["backend"], drop=[db])
    assert (db in kb().variants[gid2].only_topics) == bool(T.needed_by(kb(), gid2, db))


def test_listings_show_the_basics_and_the_career_goals_only() -> None:
    _ = kb().variants[BACKEND]  # built and cached
    assert BACKEND not in list(kb().variants)
    listed = {g for g in kb().variants if ":" in g}
    assert listed == {f"{d}:foundations" for d in DOMAINS} | {f"{d}:@{g}" for d in DOMAINS for g in kb().domains[d].goals}


DSA = "sde:foundations+dsa"


def test_a_track_marks_what_is_optional_and_a_prerequisite_is_as_necessary_as_what_needs_it() -> None:
    """tracks.json's `importance` makes a target SHOULD or COULD; any other target is MUST. A topic that is only in
    the goal because targets need it first is as necessary as the most necessary of them."""
    K = kb()
    v = K.variants[DSA]
    nec = lambda skill: v.necessity(K.topics[topic("sde", skill)])  # noqa: E731
    assert nec("graph_traversal") == T.NECESSITY["MUST"], "a target tracks.json doesn't mark is MUST"
    assert nec("computer_systems_intro") == T.NECESSITY["SHOULD"]
    assert nec("competitive_programming_practice") == T.NECESSITY["COULD"]
    assert nec("python_core_programming") == T.NECESSITY["MUST"], "a prerequisite of MUST targets stays MUST"
    for e in K.edges:
        if e.src in v.only_topics and e.dst in v.only_topics:
            assert v.necessity(K.topics[e.src]) >= v.necessity(K.topics[e.dst]), f"{e.src} is less necessary than {e.dst}, which needs it"
    for gs in v.skills.values():  # a skill is as necessary as its most necessary topic
        assert gs.necessity == max(v.necessity(K.topics[t]) for t in v.only_topics if K.topics[t].skill_id == gs.skill_id)


def test_a_topic_added_by_hand_is_a_must_have() -> None:
    cp = topic("sde", "competitive_programming_practice")
    gid = T.make_id(kb(), "sde", [], add=[cp])
    assert kb().variants[gid].necessity(kb().topics[cp]) == T.NECESSITY["MUST"]


def test_every_domain_goal_has_optional_work_to_trim() -> None:
    """B1: every domain-goal module used to be MUST, so compress and the lighter day had nothing they could cut."""
    for gid in (*(f"{d}:foundations" for d in ("sde", "aiml", "chemical")), DSA, "cbf:foundations+personal_finance"):
        p = profile(gid)
        items, _ = goal_items(kb(), kb().variants[gid], build_state(kb(), p, []), owned_modules(kb(), p, TODAY, date.fromisoformat(p["goal"]["hard_date"])))
        assert {it.cls for it in items} - {"MUST"}, f"{gid}: everything is MUST"


def test_compress_fits_a_domain_goal_by_trimming_optional_work_only() -> None:
    from datetime import date, timedelta

    full = build_plan(kb(), profile(DSA), [], TODAY)
    assert full["status"] == "fits"
    p = profile(DSA)
    p["goal"]["hard_date"] = (date.fromisoformat(full["summary"]["finish_date"]) - timedelta(days=45)).isoformat()
    assert build_plan(kb(), p, [], TODAY)["status"] != "fits", "the earlier date doesn't fit as it is"
    plan = build_plan(kb(), p, [], TODAY, mode="compress")
    assert plan["status"] == "fits", plan.get("notes")
    assert verify(kb(), p, [], plan) == []
    trimmed = [m for m in plan["modules"].values() if m["form"] != "full"] if isinstance(plan["modules"], dict) else [m for m in plan["modules"] if m["form"] != "full"]
    assert trimmed and all(m["class"] != "MUST" for m in trimmed)


def test_a_goal_change_says_the_goal_changed_not_what_the_evidence_shows() -> None:
    """B4: modules a goal, track or topic change took out were listed as "skipped: No evidence yet"."""
    from api.roadmap.replan import diff
    from tests.test_evidence import answers

    k = kb()
    cp = topic("sde", "competitive_programming_practice")

    def changes(old: str, new: str, events: list | None = None) -> list[dict]:
        prev, nxt = build_plan(k, profile(old), [], TODAY), build_plan(k, profile(new), events or [], TODAY)
        return [c for c in diff(k, prev, nxt, build_state(k, profile(new), events or [])) if c["change"] in ("removed", "skipped")]

    dropped = changes(DSA, T.make_id(k, "sde", ["dsa"], drop=[cp]))
    assert {c["reason"] for c in dropped} == {"the student took this topic out of the goal", "only a topic the student took out needed it"}
    assert {c["reason"] for c in changes(DSA, "sde:foundations")} == {"the goal no longer includes it: a track was taken out"}
    switched = changes(DSA, "aiml:foundations")
    assert switched and all(c["change"] == "removed" and c["reason"].startswith("not part of the new goal: ") for c in switched)
    # same goal, the skill check covers a topic's first module: that one is still a skip, with what was shown
    graphs = topic("sde", "graph_traversal")
    shown = changes(DSA, DSA, answers(graphs, "CCC", source="diagnostic"))
    assert shown and all(c["change"] == "skipped" for c in shown)
