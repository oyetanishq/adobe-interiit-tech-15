"""Opportunities catalogue (routes/opportunities.py): the seed file's shape and the saved bookmarks. No database:
a small fake stands in for the saved_opportunities table. The fit score has its own tests (test_opportunity_fit.py),
so here the student has no goal data and every match is null."""

import pytest
from fastapi import HTTPException

from api.routes import opportunities

USER = {"id": 7}
KEPT = {"id", "name", "domain", "type", "location", "about", "required", "exercises", "effort", "eligibility", "window", "source"}


@pytest.fixture(autouse=True)
def no_student_data(monkeypatch):
    monkeypatch.setattr(opportunities.opportunity_fit, "student", lambda *args: None)


class FakeRows(list):
    def fetchone(self):
        return self[0] if self else None


class FakeDb:
    """Just enough of saved_opportunities for the route's three statements."""

    def __init__(self, goal: str | None = None) -> None:
        self.saved: set[tuple[int, str]] = set()
        self.goal = goal

    def execute(self, sql: str, params: tuple):
        user_id = params[0]
        if "learner_settings" in sql:
            return FakeRows([{"goal_variant_id": self.goal}] if self.goal else [])
        if sql.lstrip().startswith("SELECT"):
            return [{"opportunity_id": oid} for uid, oid in sorted(self.saved) if uid == user_id]
        if "INSERT" in sql:
            self.saved.add((user_id, params[1]))
        elif "DELETE" in sql:
            self.saved.discard((user_id, params[1]))
        return []


def test_seed_items_keep_only_the_catalogue_fields():
    items = opportunities._seed_items()
    assert items, "data/knowledge_base/opportunities.json has no items"
    ids = [item["id"] for item in items]
    assert len(ids) == len(set(ids))
    for item in items:
        assert set(item) <= KEPT, f"{item['id']} has extra fields {set(item) - KEPT}"
        assert {"id", "name", "domain", "type", "window", "source"} <= set(item)
        assert 1 <= len(item["id"]) <= 40  # the saved_opportunities CHECK


def test_seed_items_carry_what_the_fit_score_reads():
    for item in opportunities._seed_items():
        assert item["exercises"] and all(isinstance(s, str) for s in item["exercises"]), item["id"]
        assert all(level in (1, 2, 3) for level in item["required"].values()), item["id"]
        effort = item["effort"]
        assert set(effort) == {"prep", "weekly", "weeks"} and effort["weeks"] >= 1, item["id"]


def test_eligibility_rules_have_the_shapes_the_fit_reads():
    """opportunity_fit.eligibility unpacks team as [min, max] and compares year and cgpa as numbers."""
    for item in opportunities._seed_items():
        rules = item.get("eligibility") or {}
        if "team" in rules:
            team = rules["team"]
            assert isinstance(team, list) and len(team) == 2 and all(isinstance(n, int) for n in team) and team[0] <= team[1], item["id"]
        for key in ("year", "age", "cgpa"):
            if key in rules:
                assert isinstance(rules[key], (int, float)) and not isinstance(rules[key], bool), (item["id"], key)


def test_catalogue_labels_domains_and_starts_unsaved():
    out = opportunities.catalogue(USER, FakeDb())
    assert len(out["items"]) == len(opportunities._seed_items())
    for item in out["items"]:
        assert item["saved"] is False
        assert item["domain_label"] == out["domains"][item["domain"]]
        assert "skills" not in item
        assert item["match"] is None


def test_save_then_unsave():
    db = FakeDb()
    first = opportunities._seed_items()[0]["id"]
    opportunities.save(first, USER, db)
    opportunities.save(first, USER, db)  # twice is the same as once
    saved = [item["id"] for item in opportunities.catalogue(USER, db)["items"] if item["saved"]]
    assert saved == [first]
    # another student's bookmarks are their own
    assert not any(item["saved"] for item in opportunities.catalogue({"id": 8}, db)["items"])
    opportunities.unsave(first, USER, db)
    opportunities.unsave(first, USER, db)  # removing a missing one is fine
    assert not any(item["saved"] for item in opportunities.catalogue(USER, db)["items"])


def test_saving_an_unknown_item_is_404():
    with pytest.raises(HTTPException) as caught:
        opportunities.save("OPP-NOPE", USER, FakeDb())
    assert caught.value.status_code == 404


@pytest.mark.parametrize(
    ("goal", "domain"),
    [("sde_backend", "sde"), ("sde_entry_level", "sde"), ("chemical_core_graduate_trainee", "chemical"), ("aiml_engineer", "aiml"), ("cbf:foundations", "cbf"), (None, None)],
)
def test_goal_domain_comes_from_the_goal_id(goal, domain):
    assert opportunities.catalogue(USER, FakeDb(goal))["goal_domain"] == domain


def test_exams_come_from_the_academic_calendar():
    exams = opportunities.catalogue(USER, FakeDb())["exams"]
    assert exams, "knowledge_base/calendar.json has no terms"
    assert [e["start"] for e in exams] == sorted(e["start"] for e in exams)
    assert all(e["start"] <= e["end"] for e in exams)
    assert {e["name"] for e in exams} == {"Mid-semester exams", "End-semester exams"}
