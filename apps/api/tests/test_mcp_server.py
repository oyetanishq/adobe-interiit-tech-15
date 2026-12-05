"""Kibo as an MCP server (docs/mcp/README.md): the tokens a student makes, and what an assistant holding one can do
over POST /mcp. The tool lists need no database; the rest needs the throwaway database (see conftest.py) and is
skipped without it."""

from __future__ import annotations

import json
import socket
from typing import Any

import pytest

from api import engine, mcp_server, tools
from tests.test_plan_consent import _db, _login, student  # noqa: F401 - student is a fixture

ACCEPT = "application/json, text/event-stream"


# ---------------------------------------------------------------- without a database


def test_the_tool_lists_come_from_my_buddys_tools() -> None:
    read = {t.name for t in mcp_server.READ_TOOLS}
    propose = {t.name for t in mcp_server.PROPOSE_TOOLS}
    assert read == set(tools.READERS) | {"get_my_calendar", "get_notifications"}
    assert propose == tools.WRITE_NAMES | {tools.FIT_TOOL} == tools.PROPOSERS
    assert all(t.annotations.read_only_hint for t in mcp_server.READ_TOOLS)
    assert not any(t.annotations.destructive_hint for t in mcp_server.READ_TOOLS + mcp_server.PROPOSE_TOOLS)


def test_nothing_offered_accepts_or_writes_directly() -> None:
    names = {t.name for t in mcp_server.READ_TOOLS + mcp_server.PROPOSE_TOOLS}
    assert not any(w in n for n in names for w in ("accept", "reject", "apply", "decide"))
    # tools that write without a preview stay with My Buddy
    assert not names & {"add_calendar_item", "remember_this", "forget_this"}


def test_no_opentelemetry_middleware() -> None:
    assert mcp_server.server.middleware == []


def test_a_token_is_only_kept_as_its_hash() -> None:
    t = mcp_server.new_token()
    assert t.startswith(mcp_server.TOKEN_PREFIX) and len(t) > 40
    assert mcp_server.hash_token(t) != t and len(mcp_server.hash_token(t)) == 64


# ---------------------------------------------------------------- tokens


def _make(client: Any, name: str = "Laptop", propose: bool = False) -> dict[str, Any]:
    r = client.post("/api/me/mcp-tokens", json={"name": name, "propose": propose})
    assert r.status_code == 201, r.text
    return r.json()


def test_tokens_are_shown_once_and_stored_hashed(student: dict[str, Any]) -> None:
    c = student["client"]
    made = _make(c, "Claude Desktop", propose=True)
    assert made["scopes"] == ["read", "propose"] and made["token"].startswith("kibo_pat_")
    listed = c.get("/api/me/mcp-tokens").json()
    assert listed[0]["id"] == made["id"] and "token" not in listed[0]
    with _db() as db:
        row = db.execute("SELECT token_hash FROM mcp_tokens WHERE id = %s", (made["id"],)).fetchone()
    assert row["token_hash"] == mcp_server.hash_token(made["token"]) != made["token"]
    assert c.post("/api/me/mcp-tokens", json={"name": "  "}).status_code == 422


def test_admins_cant_make_tokens(api_client: Any) -> None:
    from api.config import get_settings

    s = get_settings()
    admin = _login(s.seed_admin_email, s.seed_admin_password)
    assert admin.post("/api/me/mcp-tokens", json={"name": "x"}).status_code == 403


# ---------------------------------------------------------------- the endpoint


def _rpc(client: Any, token: str | None, method: str, params: dict[str, Any] | None = None, **headers: str) -> Any:
    h = {"Accept": ACCEPT, **({"Authorization": f"Bearer {token}"} if token else {}), **headers}
    return client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}, headers=h)


def _call(client: Any, token: str, name: str, args: dict[str, Any] | None = None) -> tuple[Any, bool]:
    r = _rpc(client, token, "tools/call", {"name": name, "arguments": args or {}})
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    text = result["content"][0]["text"]
    try:
        return json.loads(text), bool(result.get("isError"))
    except json.JSONDecodeError:
        return text, bool(result.get("isError"))


def test_no_token_a_wrong_one_or_a_revoked_one_is_refused(api_client: Any, student: dict[str, Any]) -> None:
    assert _rpc(api_client, None, "tools/list").status_code == 401
    assert _rpc(api_client, "kibo_pat_not-a-real-token", "tools/list").status_code == 401
    made = _make(student["client"])
    assert _rpc(api_client, made["token"], "tools/list").status_code == 200
    assert student["client"].delete(f"/api/me/mcp-tokens/{made['id']}").status_code == 204
    with _db() as db:  # revoking deletes the token
        assert db.execute("SELECT 1 FROM mcp_tokens WHERE id = %s", (made["id"],)).fetchone() is None
    assert all(t["id"] != made["id"] for t in student["client"].get("/api/me/mcp-tokens").json())
    assert student["client"].delete(f"/api/me/mcp-tokens/{made['id']}").status_code == 404
    r = _rpc(api_client, made["token"], "tools/list")
    assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer")


def test_a_web_page_origin_is_refused(api_client: Any, student: dict[str, Any]) -> None:
    token = _make(student["client"])["token"]
    assert _rpc(api_client, token, "tools/list", Origin="http://evil.example").status_code == 403


def test_a_read_token_lists_and_runs_only_read_tools(api_client: Any, student: dict[str, Any]) -> None:
    token = _make(student["client"])["token"]
    r = _rpc(api_client, token, "tools/list")
    assert r.status_code == 200, r.text
    assert {t["name"] for t in r.json()["result"]["tools"]} == {t.name for t in mcp_server.READ_TOOLS}
    out, error = _call(api_client, token, "set_hours", {"mon": 2})
    assert error and "may only read" in out


def test_get_plan_over_mcp_is_what_my_buddy_reads(api_client: Any, student: dict[str, Any]) -> None:
    token = _make(student["client"])["token"]
    out, error = _call(api_client, token, "get_plan", {"days": 3})
    assert not error
    with _db() as db:
        assert out == json.loads(tools.fit_json(engine.to_json(tools.get_plan(db, student["id"], days=3)), 10000))
    out, error = _call(api_client, token, "find_resources")
    assert not error and "card" not in out
    out, error = _call(api_client, token, "get_notifications")
    assert not error, out


def test_a_proposal_is_a_preview_in_the_bell_and_the_plan_waits(api_client: Any, student: dict[str, Any]) -> None:
    token = _make(student["client"], propose=True)["token"]
    names = {t["name"] for t in _rpc(api_client, token, "tools/list").json()["result"]["tools"]}
    assert names == {t.name for t in mcp_server.READ_TOOLS + mcp_server.PROPOSE_TOOLS}
    with _db() as db:
        before = engine.current_plan(db, student["id"])["version"]
    out, error = _call(api_client, token, "set_hours", {"sat": 6})
    assert not error, out
    assert out["status"] == "pending" and out["instruction"] == mcp_server.PROPOSAL_NOTE and out["review_url"]
    with _db() as db:
        assert engine.current_plan(db, student["id"])["version"] == before  # nothing applied
        p = db.execute("SELECT status FROM proposals WHERE id = %s", (out["proposal_id"],)).fetchone()
        assert p["status"] == "pending"
    bell = student["client"].get("/api/me/notifications").json()["items"]
    mine = next(n for n in bell if (n["proposal"] or {}).get("id") == out["proposal_id"])
    assert mine["family"] == "mcp" and mine["kind"] == "suggestion"
    # the student accepts it in Kibo, through the same route as every card
    r = student["client"].post(f"/api/me/proposals/{out['proposal_id']}", json={"accept": True})
    assert r.status_code == 200, r.text
    with _db() as db:
        assert engine.current_plan(db, student["id"])["version"] > before


def test_a_tool_error_comes_back_as_an_error_result(api_client: Any, student: dict[str, Any]) -> None:
    token = _make(student["client"], propose=True)["token"]
    out, error = _call(api_client, token, "explain_module", {"module_id": "no-such-module"})
    assert error
    out, error = _call(api_client, token, "get_plan", {"nonsense": 1})
    assert error and "bad arguments" in out
    out, error = _call(api_client, token, "no_such_tool")
    assert error and "unknown tool" in out


def test_the_rate_limit_holds(api_client: Any, student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_server, "RATE_PER_MINUTE", 2)
    token = _make(student["client"])["token"]
    codes = [_rpc(api_client, token, "tools/list").status_code for _ in range(3)]
    assert codes == [200, 200, 429]


# ---------------------------------------------------------------- no outbound calls (problem statement, section 6)


def test_no_tool_reaches_outside(api_client: Any, student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """Every read tool and a write tool run with any connection to a host other than our own servers failing.
    Redis and the app's own HTTP clients (LiteLLM's included) go through Python sockets and are caught; Postgres is
    reached by libpq, on 127.0.0.1 here and on the compose network in the app."""
    token = _make(student["client"], propose=True)["token"]
    tried: list[Any] = []
    real = socket.socket.connect

    def connect(self: socket.socket, address: Any) -> Any:
        host = address[0] if isinstance(address, tuple) else address
        if isinstance(host, str) and host not in ("127.0.0.1", "::1", "localhost") and not host.startswith("/"):
            tried.append(address)
            raise OSError(f"outbound call to {address} in an MCP tool")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    for t in mcp_server.READ_TOOLS:
        args = {"query": "sql"} if t.name == "find_topic" else {"course": "CS"} if t.name == "get_course" else {"module_id": "x"} if t.name == "explain_module" else {}
        _call(api_client, token, t.name, args)
    _call(api_client, token, "set_hours", {"sun": 5})
    assert tried == []
