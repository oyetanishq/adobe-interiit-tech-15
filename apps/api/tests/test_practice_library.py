"""The Practice page: every question, searched and filtered (api/library.py, routes/practice.py; docs/assessment/practice-library.md).

Search and filters run on the fixture bank without a database; the routes run against the throwaway database (skipped
without one, see conftest.py)."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from typing import Any

import pytest

from api import bank, library
from api.library import Filters, Mine
from tests.seeded import plain_students

GRAPHS = "dsa.graphs"
# what a row may carry: never a statement, options, answer, explanation, marking guide, files, clue or hints
PUBLIC = {"id", "kind", "software", "languages", "level", "title", "topic_id", "topic_name", "skill_id", "skill_name", "story"}


def rows() -> list[library.Row]:
    return library.index()


def find(f: Filters, done: dict[str, Mine] | None = None) -> tuple[list[library.Row], dict[str, Any]]:
    return library.search(rows(), f, done or {})


# ---------------------------------------------------------------- the list


def test_every_question_is_listed_once_in_course_order():
    rs = rows()
    assert len(rs) == len(bank.bank().questions) == len({r.id for r in rs})
    assert [r.order for r in rs] == sorted(r.order for r in rs)


def test_a_row_never_carries_what_stays_on_the_server():
    for r in rows():
        out = r.public()
        assert set(out) == PUBLIC
        if out["story"]:
            assert set(out["story"]) <= {"case_id", "case_title", "chapter"}


def test_the_list_is_rebuilt_with_the_bank():
    first = rows()
    bank.reload()
    assert rows() is not first and len(rows()) == len(first)


# ---------------------------------------------------------------- search and filters


def test_search_needs_every_word_in_any_case():
    title = next(r for r in rows() if len(r.title.split()) >= 2).title
    words = title.split()[:2]
    hits, _ = find(Filters(q=" ".join(words).upper()))
    assert hits and all(all(w.lower() in r.text for w in words) for r in hits)
    assert not find(Filters(q=f"{words[0]} zzqxnotaword"))[0]


def test_search_reads_the_topic_and_skill_too():
    r = next(r for r in rows() if r.topic_id == GRAPHS)
    hits, _ = find(Filters(q=r.topic_name))
    assert {h.id for h in hits} >= {x.id for x in rows() if x.topic_id == GRAPHS}


def test_each_filter_keeps_only_its_choices():
    assert all(r.kind == "written" for r in find(Filters(kind=frozenset({"written"})))[0])
    assert [r.id for r in find(Filters(level=frozenset({1, 3})))[0]] == [r.id for r in rows() if r.level in (1, 3)]
    assert all(r.topic_id == GRAPHS for r in find(Filters(topic=frozenset({GRAPHS})))[0])
    coding = find(Filters(language=frozenset({"python"})))[0]
    assert coding and all(r.software == "code" and "python" in r.languages for r in coding)
    both = find(Filters(kind=frozenset({"mcq"}), topic=frozenset({GRAPHS})))[0]
    assert both and [r.id for r in both] == [r.id for r in rows() if r.kind == "mcq" and r.topic_id == GRAPHS]


def _sql(n: int, case: str | None = None, chapter: int | None = None) -> library.Row:
    """A SQL task, or a chapter of a SQL case: the fixture bank has no SQL cases."""
    story = {"case_id": case, "case_title": f"The {case} case", "chapter": chapter} if case else None
    title = f"Case file {chapter}: query {n}" if case else f"SQL query {n}"
    return library.Row(id=f"sql-{n}", kind="practical", software="sql", languages=(), level=1, title=title, topic_id="core_data.sql_querying",
                       topic_name="SQL querying", skill_id="core_data", skill_name="Data and databases", story=story, order=(n,), text=f"{title} {case or ''}".lower())


def test_sql_case_rooms_are_the_sql_case_files_again_counted_as_cases():
    sql = [_sql(1), _sql(2, "leak", 1), _sql(3, "leak", 2), _sql(4, "leak", 3), _sql(5, "board", 1), _sql(6, "board", 2)]
    rooms, counts = library.search(sql, Filters(software=frozenset({library.CASE_ROOM})), {})
    assert [r.id for r in rooms] == ["sql-2", "sql-3", "sql-4", "sql-5", "sql-6"]  # every case file, nothing else
    # a case file is still a SQL task too; the Type menu counts the cases (one row each on the page), not their files
    assert counts["software"] == {"sql": 6, library.CASE_ROOM: 2}
    _, one = library.search(sql, Filters(q="board"), {})
    assert one["software"] == {"sql": 2, library.CASE_ROOM: 1}
    _, none = library.search(sql, Filters(q="SQL query 1"), {})
    assert library.CASE_ROOM not in none["software"]


def test_a_facets_counts_ignore_its_own_filter_but_apply_the_others():
    everything, all_counts = find(Filters())
    hits, counts = find(Filters(kind=frozenset({"mcq"})))
    # the kind counts are what each kind would give, as if kind were not chosen
    assert counts["kind"] == all_counts["kind"]
    assert sum(all_counts["kind"].values()) == len(everything)
    # every other facet counts only the MCQs
    assert sum(counts["level"].values()) == sum(1 for r in hits if r.level is not None)
    assert counts["topic"][GRAPHS] == sum(1 for r in hits if r.topic_id == GRAPHS)


def test_my_goal_keeps_the_goal_topics():
    goal = frozenset({GRAPHS})
    hits, counts = find(Filters(goal=goal))
    assert hits and {r.topic_id for r in hits} == {GRAPHS}
    assert set(counts["topic"]) == {GRAPHS}


def test_mine_is_new_tried_or_passed():
    mcqs = [r for r in rows() if r.topic_id == GRAPHS and r.kind == "mcq"]
    done = {mcqs[0].id: Mine(state="passed", at="2025-08-01T10:00:00"), mcqs[1].id: Mine(state="tried", at="2025-08-02T10:00:00")}
    topic = frozenset({GRAPHS})
    assert [r.id for r in find(Filters(topic=topic, mine=frozenset({"passed"})), done)[0]] == [mcqs[0].id]
    assert [r.id for r in find(Filters(topic=topic, mine=frozenset({"tried"})), done)[0]] == [mcqs[1].id]
    new, counts = find(Filters(topic=topic, mine=frozenset({"new"})), done)
    assert mcqs[0].id not in {r.id for r in new} and counts["mine"]["passed"] == 1 and counts["mine"]["tried"] == 1
    # recently tried: the last answered first, then the rest in course order
    order = library.recent(find(Filters(topic=topic), done)[0], done)
    assert [r.id for r in order[:2]] == [mcqs[1].id, mcqs[0].id]


# ---------------------------------------------------------------- the routes

_n = itertools.count(3)


@pytest.fixture
def student(api_client: Any) -> Iterator[dict[str, Any]]:
    from datetime import timedelta as td

    from fastapi.testclient import TestClient

    from api import engine
    from api.config import get_settings
    from api.db import connect
    from api.main import app

    profiles = plain_students()
    p = profiles[next(_n) % len(profiles)]
    with connect() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        for table in ("plans", "learner_events", "attempts", "checks", "assessment_sets"):
            db.execute(f"DELETE FROM {table} WHERE user_id = %s", (uid,))
        engine.update_settings(db, uid, goal_variant_id="sde_entry_level", hard_date=engine.today_for(db, uid) + td(days=300), mode="full", weekday_minutes=[180, 180, 180, 180, 180, 300, 300], include_semester=False)
        engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": p["email"], "password": get_settings().seed_student_password}).status_code == 200
    yield {"id": uid, "client": c}


def test_the_library_lists_the_goal_and_never_an_answer(student: dict[str, Any]) -> None:
    from api.mastery import required_levels

    c = student["client"]
    r = c.get("/api/me/practice/library")
    assert r.status_code == 200, r.text
    page = r.json()
    goal = set(required_levels("sde_entry_level"))
    assert page["scope"] == "goal" and page["has_goal"] and page["total"] > 0
    assert len(page["items"]) == min(library.LIMIT, page["total"])
    for item in page["items"]:
        assert item["topic_id"] in goal and item["in_goal"]
        assert set(item) == PUBLIC | {"in_goal", "mine", "action"}
        assert item["mine"]["state"] == "new" and item["action"] == ("check" if item["kind"] == "mcq" else "open")
    assert set(page["topics"]) == {i["topic_id"] for i in page["items"]}
    everything = c.get("/api/me/practice/library", params={"scope": "all", "limit": 1}).json()
    assert everything["total"] == len(bank.bank().questions) > page["total"]


def test_filters_and_paging_through_the_route(student: dict[str, Any]) -> None:
    c = student["client"]
    params = {"scope": "all", "kind": ["written", "practical"], "limit": 7}
    first = c.get("/api/me/practice/library", params=params).json()
    second = c.get("/api/me/practice/library", params={**params, "offset": 7}).json()
    assert first["total"] == second["total"] == sum(1 for q in bank.bank().questions.values() if q.kind != "mcq") > 14
    items = first["items"] + second["items"]
    assert len({i["id"] for i in items}) == len(items) == 14 and all(i["kind"] != "mcq" for i in items)
    assert first["facets"]["kind"]["mcq"] > 0  # what picking Quiz too would add
    # the most each choice can show is the same whatever is picked, in either scope, and no count goes past it
    unfiltered = c.get("/api/me/practice/library", params={"scope": "all", "limit": 1}).json()
    assert first["most"] == unfiltered["most"] == {facet: unfiltered["facets"][facet] for facet in first["most"]}
    narrow = c.get("/api/me/practice/library", params={"scope": "goal", "kind": "written", "level": 1, "q": "data", "limit": 1}).json()
    assert narrow["scope"] == "goal"
    assert narrow["most"] == first["most"]
    for page in (first, narrow):
        for facet, most in page["most"].items():
            assert all(n <= most[k] for k, n in page["facets"][facet].items()), facet
    assert c.get("/api/me/practice/library", params={"limit": 101}).status_code == 422


def test_an_unmet_mcq_is_asked_only_in_a_check(student: dict[str, Any]) -> None:
    c = student["client"]
    q = bank.topic_questions(GRAPHS, "mcq")[0]
    r = c.get(f"/api/me/questions/{q.id}")
    assert r.status_code == 409 and q.statement_md[:40] not in r.text and (q.explanation or "zz")[:40] not in r.text
    assert c.post(f"/api/me/questions/{q.id}/mcq", json={"option_id": q.answer}).status_code == 409


def test_a_met_mcq_can_be_reviewed_and_answered_again_without_counting(student: dict[str, Any]) -> None:
    from api import answers
    from api.db import connect

    c = student["client"]
    quiz = c.post("/api/me/quiz", json={"topic_id": GRAPHS, "count": 3}).json()
    first = quiz["questions"][0]
    q = bank.get(first["id"])
    wrong = next(o["id"] for o in q.options if o["id"] != q.answer)
    assert c.post(f"/api/me/quiz/{quiz['quiz_id']}/answer", json={"question_id": q.id, "option_id": wrong, "response_ms": 30_000}).json()["counted"]

    detail = c.get(f"/api/me/questions/{q.id}").json()
    assert (detail["skill_id"], detail["topic_id"]) == (q.skill_id, GRAPHS)  # the trail's links
    review = detail["review"]
    assert review["correct_option_id"] == q.answer and review["explanation"] == q.explanation
    assert [(a["option_id"], a["correct"], a["counted"]) for a in review["answers"]] == [(wrong, False, True)]
    row = next(i for i in c.get("/api/me/practice/library", params={"topic": GRAPHS, "kind": "mcq", "limit": 100}).json()["items"] if i["id"] == q.id)
    assert row["action"] == "review" and row["mine"]["state"] == "tried"

    with connect() as db:
        before = answers.met(db, student["id"])
    again = c.post(f"/api/me/questions/{q.id}/mcq", json={"option_id": q.answer, "response_ms": 20_000})
    assert again.status_code == 200, again.text
    body = again.json()
    assert body["correct"] and not body["counted"] and body["explanation"] == q.explanation
    assert [a["counted"] for a in body["review"]["answers"]] == [True, False]
    with connect() as db:
        assert answers.met(db, student["id"]) == before  # the checks' unseen questions are the same
    row = next(i for i in c.get("/api/me/practice/library", params={"topic": GRAPHS, "kind": "mcq", "limit": 100}).json()["items"] if i["id"] == q.id)
    assert row["mine"]["state"] == "passed"
    assert c.post(f"/api/me/questions/{q.id}/mcq", json={"option_id": "Z"}).status_code == 422


def test_an_answer_inside_a_running_check_stays_sealed_until_it_ends(student: dict[str, Any]) -> None:
    c = student["client"]
    check = c.post("/api/me/checks", json={"topic_id": GRAPHS, "purpose": "practice"}).json()
    q = bank.get(check["item"]["id"])
    r = c.post(f"/api/me/checks/{check['check_id']}/answer", json={"question_id": q.id, "option_id": q.answer, "response_ms": 30_000})
    assert r.status_code == 200, r.text
    if r.json()["status"] == "done":
        pytest.skip("the check ended after one answer")
    sealed = c.get(f"/api/me/questions/{q.id}")
    assert sealed.status_code == 409
    if q.explanation:
        assert q.explanation[:40] not in sealed.text
    row = next(i for i in c.get("/api/me/practice/library", params={"topic": GRAPHS, "kind": "mcq", "limit": 100}).json()["items"] if i["id"] == q.id)
    assert row["action"] == "sealed"
    c.post(f"/api/me/checks/{check['check_id']}/finish")
    assert c.get(f"/api/me/questions/{q.id}").status_code == 200
