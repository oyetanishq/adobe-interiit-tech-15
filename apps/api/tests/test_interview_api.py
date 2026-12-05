"""Interview Studio through the API, against the throwaway database (skipped without one, see conftest.py). The
model is replaced: it ticks the checks it is told to, quoting the answer, and the real counting runs."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest

from api import bank, llm
from api.interview import parse
from tests.seeded import plain_students

_n = itertools.count(13)


@pytest.fixture
def student(api_client: Any) -> Iterator[dict[str, Any]]:
    from fastapi.testclient import TestClient

    from api.config import get_settings
    from api.db import connect
    from api.main import app

    profiles = plain_students()
    p = profiles[next(_n) % len(profiles)]
    with connect() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        db.execute("DELETE FROM interview_sessions WHERE user_id = %s", (uid,))
        db.execute("DELETE FROM attempts WHERE user_id = %s", (uid,))
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": p["email"], "password": get_settings().seed_student_password}).status_code == 200
    yield {"id": uid, "client": c}


def model(monkeypatch: pytest.MonkeyPatch, share: float) -> list[str]:
    """A stand-in marker that ticks the first `share` of a guide's checks, quoting the answer's opening words."""
    seen: list[str] = []

    def reply(statement_md: str, guide: dict[str, Any], answer: str, spoken: bool = False) -> dict[str, Any]:
        seen.append(statement_md)
        ids = [ch["id"] for crit in guide["criteria"] for ch in crit["checks"]]
        n = round(share * len(ids))
        return {"checks": [{"id": i, "found": k < n, "quote": answer[:40] if k < n else ""} for k, i in enumerate(ids)], "feedback": "Noted."}

    monkeypatch.setattr(llm, "enabled", lambda: True)
    monkeypatch.setattr(llm, "guided_reply", reply)
    return seen


ANSWER = "In my second year I led the fest app, I split the work, I set a deadline and I shipped it two days early."


def answer_all(c: Any, s: dict[str, Any], follow_up: str | None = None) -> dict[str, Any]:
    for _ in range(40):
        if s["status"] == "finished":
            return s
        cur = s["current"]
        pos = cur["position"]
        url = f"/api/me/interview/sessions/{s['id']}/turns/{pos}"
        if cur["status"] == "follow_up":
            r = c.post(f"{url}/follow-up", json={"text": follow_up})
        elif cur["kind"] in ("item", "written"):
            r = c.post(f"{url}/answer", json={"text": ANSWER, "signals": {"paste_share": 0, "cps": 4}})
        elif cur["kind"] == "mcq":
            q = bank.get(_ref(c, s, pos))
            r = c.post(f"{url}/choose", json={"option_id": q.answer, "response_ms": 20_000})
        else:
            r = c.post(f"{url}/skip")
        assert r.status_code == 200, r.text
        s = r.json()
    raise AssertionError("the interview didn't end")


def _ref(c: Any, s: dict[str, Any], pos: int) -> str:
    from api.db import connect

    with connect() as db:
        return db.execute("SELECT ref FROM interview_turns WHERE session_id = %s AND position = %s", (s["id"], pos)).fetchone()["ref"]


def test_an_hr_round_runs_with_follow_ups_and_ends_in_a_report(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    model(monkeypatch, 0.5)
    c = student["client"]
    cat = c.get("/api/me/interview").json()
    assert {t["id"] for t in cat["tracks"]} == {"sde", "aiml", "chemical", "finance", "business"} and cat["llm"]
    r = c.post("/api/me/interview/sessions", data={"mode": "hr", "track": "sde"})
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["status"] == "running" and s["total"] == 6 and s["current"]["position"] == 0
    shown = s["current"]["shown"]
    assert shown["statement_md"] and "marking" not in shown and "guide" not in shown  # no guide ever reaches the page
    again = c.get(f"/api/me/interview/sessions/{s['id']}").json()
    assert again["current"]["opened_at"] == s["current"]["opened_at"]  # opening twice keeps the clock
    first = c.post(f"/api/me/interview/sessions/{s['id']}/turns/0/answer", json={"text": ANSWER}).json()
    if first["current"]["status"] == "follow_up":  # half the checks missed: a follow-up written for one of them
        assert first["current"]["follow_up"] and first["current"]["position"] == 0
    s = answer_all(c, first, follow_up=ANSWER)
    rep = s["result"]
    assert s["status"] == "finished" and rep["score"] is not None and rep["signal"]["key"] in ("ready", "close", "practise")
    assert [r["key"] for r in rep["rounds"]] == ["intro", "behavioural"]
    assert all(t["status"] == "answered" for t in rep["turns"])
    followed = [t for t in rep["turns"] if t["follow_up"]]
    assert all(0.5 <= t["score"] <= 0.75 for t in followed)  # half earned at once, the rest at half credit
    hist = c.get("/api/me/interview").json()["history"]
    assert hist[0]["id"] == s["id"] and hist[0]["status"] == "finished"


def test_a_resume_is_read_checked_and_grilled(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    seen = model(monkeypatch, 1.0)
    resume = "Asha Rao\nProjects\nCanteenQ - campus food ordering app built with FastAPI and Redis\n- Reduced API response time by 60% with Redis caching\nSkills: Python, SQL"
    raw = {"projects": [{"name": "CanteenQ", "techs": [{"name": "FastAPI"}, {"name": "Redis"}], "claims": [{"quote": "Reduced API response time by 60% with Redis caching"}]}], "skills": [{"name": "Python"}, {"name": "Kotlin"}]}
    monkeypatch.setattr(parse, "_ask", lambda system, text: raw)
    c = student["client"]
    s = c.post("/api/me/interview/sessions", data={"mode": "resume", "text": resume}).json()
    assert s["status"] == "review" and s["parse"]["projects"][0]["name"] == "CanteenQ"
    assert any(d["value"] == "Kotlin" for d in s["parse"]["dropped"])  # not in the resume: dropped by code
    python = next(k["key"] for k in s["parse"]["skills"] if k["name"] == "Python")
    r = c.post(f"/api/me/interview/sessions/{s['id']}/confirm", json={"remove": [python]})
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["status"] == "running" and s["parse"] is None
    s = answer_all(c, s)
    assert any("CanteenQ" in st for st in seen)  # the templates were filled with the project's name
    assert s["result"]["signal"]["key"] == "ready"


def test_a_jd_interview_from_picked_skills_saves_ordinary_attempts(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    model(monkeypatch, 1.0)
    monkeypatch.setattr(llm, "grade_written_twice", lambda st, text, guide=None: {"score": 0.8, "points": 4, "out_of": 5, "criteria": [], "checks": [], "feedback": "Good.", "marked": 2})
    c = student["client"]
    r = c.post("/api/me/interview/sessions", data={"mode": "jd", "skills": "dsa,interview_communication", "title": "Software Engineer"})
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["status"] == "review"
    s = c.post(f"/api/me/interview/sessions/{s['id']}/confirm", json={"remove": []}).json()
    s = answer_all(c, s)
    from api.db import connect

    with connect() as db:
        rows = db.execute("SELECT kind, context FROM attempts WHERE user_id = %s", (student["id"],)).fetchall()
    assert rows and {r["context"] for r in rows} == {"checkpoint"}
    assert {m["skill_id"] for m in s["result"]["must"]} == {"dsa", "interview_communication"}


def test_skipping_finishing_early_and_the_rules(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    model(monkeypatch, 1.0)
    c = student["client"]
    s = c.post("/api/me/interview/sessions", data={"mode": "hr", "track": "finance"}).json()
    assert c.post(f"/api/me/interview/sessions/{s['id']}/turns/1/answer", json={"text": ANSWER}).status_code == 409  # not the current one
    s = c.post(f"/api/me/interview/sessions/{s['id']}/turns/0/skip").json()
    assert s["turns"][0]["status"] == "skipped" and s["current"]["position"] == 1
    s = c.post(f"/api/me/interview/sessions/{s['id']}/finish").json()
    rep = s["result"]
    assert rep["turns"][0]["score"] is None and all(t["status"] == "not_asked" for t in rep["turns"][2:])
    assert rep["score"] is None and rep["signal"]["key"] == "none"  # a skip is counted, not scored: nothing was answered
    assert sum(r["skipped"] for r in rep["rounds"]) == 1
    assert c.post("/api/me/interview/sessions", data={"mode": "hr"}).status_code == 409  # no track
    assert c.post("/api/me/interview/sessions", data={"mode": "opportunity", "opportunity_id": "nope"}).status_code == 409
    assert c.delete(f"/api/me/interview/sessions/{s['id']}").status_code == 204
    assert c.get(f"/api/me/interview/sessions/{s['id']}").status_code == 404


def test_without_the_model_hr_still_starts_but_answers_are_refused(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "enabled", lambda: False)
    c = student["client"]
    s = c.post("/api/me/interview/sessions", data={"mode": "hr", "track": "sde"}).json()
    r = c.post(f"/api/me/interview/sessions/{s['id']}/turns/0/answer", json={"text": ANSWER})
    assert r.status_code == 409 and "model" in r.json()["detail"]
    assert c.post("/api/me/interview/sessions", data={"mode": "resume", "text": "Asha Rao, B.Tech CSE. Projects: CanteenQ, a campus food ordering app built with FastAPI and Redis. " * 3}).status_code == 409


def test_a_hands_on_task_is_answered_by_what_was_submitted_after_it_opened(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from api.db import connect
    from api.interview import run

    model(monkeypatch, 1.0)
    monkeypatch.setattr(llm, "grade_written_twice", lambda st, text, guide=None: {"score": 0.8, "points": 4, "out_of": 5, "criteria": [], "checks": [], "feedback": "", "marked": 2})
    monkeypatch.setattr(run, "get_settings", lambda: SimpleNamespace(grader_url="http://grader"))
    c = student["client"]
    s = c.post("/api/me/interview/sessions", data={"mode": "jd", "skills": "dsa"}).json()
    s = c.post(f"/api/me/interview/sessions/{s['id']}/confirm", json={"remove": []}).json()
    for _ in range(20):  # pass on everything up to the task
        cur = s["current"]
        if cur["kind"] == "practical":
            break
        s = c.post(f"/api/me/interview/sessions/{s['id']}/turns/{cur['position']}/skip").json()
    cur = s["current"]
    assert cur["kind"] == "practical" and cur["shown"]["link"].endswith(f"?interview={s['id']}")
    url = f"/api/me/interview/sessions/{s['id']}/turns/{cur['position']}/task"
    assert c.post(url).json()["task"]["state"] == "not_submitted"
    q = bank.get(_ref(c, s, cur["position"]))
    with connect() as db:
        db.execute(
            "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, score, status, at) "
            "VALUES (%s, %s, 'practical', %s, 'practice', 'print(1)', 0.8, 'graded', now())",
            (student["id"], q.id, q.topic_id),
        )
    r = c.post(url).json()
    assert r["task"] == {"state": "graded", "score": 0.8}
    nxt = r["current"]
    assert nxt["position"] == cur["position"] + 1  # "explain your solution" comes next
    seen = model(monkeypatch, 1.0)
    assert c.post(f"/api/me/interview/sessions/{s['id']}/turns/{nxt['position']}/answer", json={"text": ANSWER}).status_code == 200
    assert "print(1)" in seen[0] and "REFERENCE SOLUTION" in seen[0]  # the marker reads the student's code and the reference


def test_a_dsa_round_counts_only_what_was_submitted_in_its_time(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from psycopg.types.json import Jsonb

    from api.db import connect
    from api.interview import run

    model(monkeypatch, 1.0)
    c = student["client"]
    monkeypatch.setattr(run, "get_settings", lambda: SimpleNamespace(grader_url=""))
    assert c.post("/api/me/interview/sessions", data={"mode": "dsa"}).status_code == 409  # no grader, no coding round
    monkeypatch.setattr(run, "get_settings", lambda: SimpleNamespace(grader_url="http://grader"))
    topic = c.get("/api/me/interview").json()["dsa"]["topics"][0]["id"]
    assert c.post("/api/me/interview/sessions", data={"mode": "dsa", "minutes": 2}).status_code == 409
    s = c.post("/api/me/interview/sessions", data={"mode": "dsa", "topics": topic, "count": 2, "minutes": 20, "explain": "true"}).json()
    assert s["status"] == "running" and s["total"] == 4 and s["options"]["minutes"] == 20 and s["options"]["topics"] == [topic]
    cur = s["current"]
    shown = cur["shown"]
    assert cur["kind"] == "practical" and shown["timed"] and shown["time_s"] == 1200 and shown["problem"] == 1 and shown["languages"]
    assert shown["round_label"] == "Coding"
    qid = shown["question_id"]
    url = f"/api/me/interview/sessions/{s['id']}/turns/0/task"

    def submit(after_s: int, score: float, code: str) -> None:
        with connect() as db:
            opened = db.execute("SELECT opened_at FROM interview_turns WHERE session_id = %s AND position = 0", (s["id"],)).fetchone()["opened_at"]
            tests = [{"verdict": "accepted", "visible": True}, {"verdict": "accepted", "visible": False}, {"verdict": "wrong_answer", "visible": False}]
            result = {"report": {"percentage": score * 100}, "visual": {"tests": tests}}
            db.execute(
                "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, score, status, at, created_at, result, language) "
                "VALUES (%s, %s, 'practical', %s, 'practice', %s, %s, 'graded', now(), %s, %s, 'cpp')",
                (student["id"], qid, topic, code, score, opened + timedelta(seconds=after_s), Jsonb(result)),
            )

    submit(20 * 60 + 120, 1.0, "too late")  # after the time and the minute's grace: doesn't count
    assert c.post(url).json()["task"]["state"] == "not_submitted"
    assert c.post(f"{url}?final=true").json()["task"]["state"] == "not_submitted"  # the time isn't up: no zero yet
    submit(300, 0.5, "int main() {}")
    r = c.post(url).json()
    assert r["task"] == {"state": "graded", "score": 0.5}
    nxt = r["current"]["shown"]
    assert nxt["explains"] == qid and nxt["code"] == "int main() {}" and nxt["language"] == "cpp"  # their code, to talk through
    s = c.post(f"/api/me/interview/sessions/{s['id']}/turns/1/answer", json={"text": ANSWER}).json()
    with connect() as db:  # the second problem's time ran out with nothing submitted
        db.execute("UPDATE interview_turns SET opened_at = now() - interval '21 minutes' WHERE session_id = %s AND position = 2", (s["id"],))
    r = c.post(f"/api/me/interview/sessions/{s['id']}/turns/2/task?final=true").json()
    assert r["task"] == {"state": "graded", "score": 0.0}
    assert r["status"] == "finished"  # nothing to explain: "explain your solution" to it isn't asked
    rep = r["result"]
    assert rep["turns"][0]["task"]["submits"] == 1 and rep["turns"][0]["task"]["limit_s"] == 1200
    assert (rep["turns"][0]["task"]["passed"], rep["turns"][0]["task"]["tests"]) == (1, 2)  # the hidden tests, not the sample
    assert rep["turns"][2]["score"] == 0 and rep["turns"][2]["status"] == "answered"
    assert rep["turns"][3]["status"] == "not_asked" and rep["turns"][3]["not_asked"].startswith("Nothing was submitted")
    assert [r["key"] for r in rep["rounds"]] == ["coding", "explain"]


def test_a_coding_round_is_scored_out_of_every_problem(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from psycopg.types.json import Jsonb

    from api.db import connect
    from api.interview import run

    model(monkeypatch, 1.0)
    monkeypatch.setattr(run, "get_settings", lambda: SimpleNamespace(grader_url="http://grader"))
    c = student["client"]
    topic = c.get("/api/me/interview").json()["dsa"]["topics"][0]["id"]

    def submit(sid: int, pos: int, qid: str, score: float) -> None:
        with connect() as db:
            db.execute(
                "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, score, status, at, created_at, result, language) "
                "VALUES (%s, %s, 'practical', %s, 'practice', 'code', %s, 'graded', now(), now(), %s, 'cpp')",
                (student["id"], qid, topic, score, Jsonb({"report": {"percentage": score * 100}})),
            )

    # problem 1 solved, problem 2 skipped: 50%, not 100%
    s = c.post("/api/me/interview/sessions", data={"mode": "dsa", "topics": topic, "count": 2, "explain": "false"}).json()
    submit(s["id"], 0, s["current"]["shown"]["question_id"], 1.0)
    s = c.post(f"/api/me/interview/sessions/{s['id']}/turns/0/task").json()
    s = c.post(f"/api/me/interview/sessions/{s['id']}/turns/1/skip").json()
    assert s["status"] == "finished" and s["result"]["score"] == 0.5

    # the call ends during problem 1 (submitted, "I'm done" never pressed) before problem 2: its best submission
    # counts, and problem 2, never reached, scores 0
    s = c.post("/api/me/interview/sessions", data={"mode": "dsa", "topics": topic, "count": 2, "explain": "false"}).json()
    submit(s["id"], 0, s["current"]["shown"]["question_id"], 0.6)
    submit(s["id"], 0, s["current"]["shown"]["question_id"], 0.8)
    r = c.post(f"/api/me/interview/sessions/{s['id']}/finish").json()
    assert [t["status"] for t in r["result"]["turns"]] == ["answered", "not_asked"]
    assert [t["score"] for t in r["result"]["turns"]] == [0.8, 0.0] and r["result"]["score"] == 0.4
    assert r["result"]["turns"][0]["task"]["submits"] == 2

    # nothing submitted when the call ends: 0
    s = c.post("/api/me/interview/sessions", data={"mode": "dsa", "topics": topic, "count": 1, "explain": "false"}).json()
    r = c.post(f"/api/me/interview/sessions/{s['id']}/finish").json()
    assert r["result"]["score"] == 0.0 and r["result"]["turns"][0]["status"] == "answered"


def test_hints_are_written_when_asked_and_cost_their_share(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from psycopg.types.json import Jsonb

    from api.db import connect
    from api.interview import hints, run

    model(monkeypatch, 1.0)
    monkeypatch.setattr(run, "get_settings", lambda: SimpleNamespace(grader_url="http://grader"))
    seen: list[tuple[int, list[str], str]] = []

    def write(n: int, statement: str, reference: str, earlier: list[str], code: str, language: str | None) -> tuple[str, bool]:
        seen.append((n, earlier, code))
        return f"Hint number {n}.", True

    monkeypatch.setattr(hints, "write", write)
    c = student["client"]
    s = c.post("/api/me/interview/sessions", data={"mode": "dsa", "count": 1, "explain": "false"}).json()
    cur = s["current"]
    assert cur["hints"] == [] and cur["hint_costs"] == [0.1, 0.15, 0.25]
    url = f"/api/me/interview/sessions/{s['id']}/turns/0"
    r = c.post(f"{url}/hint", json={"code": "int main() {}", "language": "cpp"}).json()
    assert r["hint"] == {"n": 1, "text": "Hint number 1.", "cost": 0.1} and r["current"]["hints"][0]["text"] == "Hint number 1."
    c.post(f"{url}/hint", json={"code": "int main() { return 1; }", "language": "cpp"})
    assert seen[1] == (2, ["Hint number 1."], "int main() { return 1; }")  # the model sees the earlier hints and the code now
    assert len(c.get(f"/api/me/interview/sessions/{s['id']}").json()["current"]["hints"]) == 2  # a reload shows them
    with connect() as db:
        opened = db.execute("SELECT opened_at FROM interview_turns WHERE session_id = %s AND position = 0", (s["id"],)).fetchone()["opened_at"]
        db.execute(
            "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, score, status, at, created_at, result, language) "
            "VALUES (%s, %s, 'practical', %s, 'practice', 'x', 1.0, 'graded', now(), %s, %s, 'cpp')",
            (student["id"], cur["shown"]["question_id"], bank.get(cur["shown"]["question_id"]).topic_id, opened, Jsonb({"report": {"percentage": 100}})),
        )
    r = c.post(f"{url}/task").json()
    assert r["task"] == {"state": "graded", "score": 0.75}  # 100%, less 10% and 15% for two hints
    rep = r["result"]["turns"][0]
    assert rep["score"] == 0.75 and rep["task"]["hints"] == ["Hint number 1.", "Hint number 2."] and rep["task"]["hint_penalty"] == 0.25 and rep["task"]["raw_score"] == 1.0
    assert c.post(f"{url}/hint", json={}).status_code == 409  # the problem is closed


def test_no_more_than_three_hints_and_none_without_the_model(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from api.db import connect
    from api.interview import hints, run

    model(monkeypatch, 1.0)
    monkeypatch.setattr(run, "get_settings", lambda: SimpleNamespace(grader_url="http://grader"))
    monkeypatch.setattr(hints, "write", lambda n, *a: (f"Hint {n}.", True))
    c = student["client"]
    s = c.post("/api/me/interview/sessions", data={"mode": "dsa", "count": 1}).json()
    url = f"/api/me/interview/sessions/{s['id']}/turns/0/hint"
    assert [c.post(url, json={}).status_code for _ in range(4)] == [200, 200, 200, 409]
    s = c.post("/api/me/interview/sessions", data={"mode": "dsa", "count": 1, "minutes": 10}).json()
    with connect() as db:  # the time ran out: no hint after it
        db.execute("UPDATE interview_turns SET opened_at = now() - interval '11 minutes' WHERE session_id = %s AND position = 0", (s["id"],))
    r = c.post(f"/api/me/interview/sessions/{s['id']}/turns/0/hint", json={})
    assert r.status_code == 409 and "time" in r.json()["detail"]
    s = c.post("/api/me/interview/sessions", data={"mode": "dsa", "count": 1}).json()
    monkeypatch.setattr(llm, "enabled", lambda: False)
    assert c.post(f"/api/me/interview/sessions/{s['id']}/turns/0/hint", json={}).status_code == 409


def test_an_opportunity_interview_starts_in_its_format(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    model(monkeypatch, 1.0)
    c = student["client"]
    opps = c.get("/api/me/interview").json()["opportunities"]
    if not opps:
        pytest.skip("no opportunities in this catalogue")
    for o in opps[:8]:
        r = c.post("/api/me/interview/sessions", data={"mode": "opportunity", "opportunity_id": o["id"]})
        assert r.status_code == 201, (o, r.text)
        s = r.json()
        assert s["status"] == "running" and s["opportunity"]["id"] == o["id"] and s["total"] >= 1
