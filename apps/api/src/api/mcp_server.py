"""Kibo as an MCP server (docs/mcp/README.md): a student's own assistant reads their roadmap and proposes changes.

POST /mcp speaks the Model Context Protocol over streamable HTTP, stateless, with JSON responses. Every request
carries a personal access token (`Authorization: Bearer kibo_pat_…`) that the student made on Profile →
Connected assistants (api/routes/mcp_tokens.py). The token says who the student is and what the assistant may do:

- read: the same read tools My Buddy has (tools.READ_TOOLS), and the student's calendar and bell.
- propose: also the write tools (tools.WRITE_TOOLS, make_it_fit). They only store a preview, through the same
  `tools.call` → `store_proposal` path the chat uses. A pending preview is put in the bell, where the student
  accepts or rejects it. No tool accepts, rejects or applies anything.

The endpoint only answers: it makes no outbound call (problem statement, section 6). Tokens are checked against our
own table, the tools call no model, and the SDK's OpenTelemetry middleware is taken out.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import anyio
import mcp_types as types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from psycopg.types.json import Jsonb
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from api import buddy_tools, engine, tools
from api.config import get_settings
from api.db import connect, redis_client
from api.engine import Conn

log = logging.getLogger(__name__)

TOKEN_PREFIX = "kibo_pat_"
SCOPES = ("read", "propose")
RATE_PER_MINUTE = 60
SCOPE_KEY = "kibo.mcp"  # where the gate leaves the caller on the ASGI scope, for the handlers
RESULT_LIMIT = {"read": 10000, "propose": 6000}  # characters, as My Buddy's tool results

BUDDY_READS = ("get_my_calendar", "get_notifications")
READ_SCHEMAS = tools.READ_TOOLS + [s for s in buddy_tools.SCHEMAS if s["function"]["name"] in BUDDY_READS]
PROPOSE_SCHEMAS = tools.WRITE_TOOLS + [tools.FIT_SCHEMA]
READ_NAMES = {s["function"]["name"] for s in READ_SCHEMAS}
PROPOSE_NAMES = {s["function"]["name"] for s in PROPOSE_SCHEMAS}
assert PROPOSE_NAMES == tools.PROPOSERS  # every write tool MCP offers stores a preview, nothing else

INSTRUCTIONS = """\
Kibo is a student's learning buddy. These tools read the student's own roadmap, mastery, courses, calendar and
academic record, as computed by Kibo's code. Quote their numbers; don't recompute them.
Tools named in the 'propose' set never change anything: each stores a preview card in Kibo. Tell the student what
the card would change and that they accept or reject it in Kibo, under the bell. Never say a change is done."""

PROPOSAL_NOTE = (
    "Kibo stored this as a preview. Nothing has changed. The student accepts or rejects it in Kibo, under the bell "
    "(review_url). The card contains only what this_card_contains_only says."
)
IMPOSSIBLE_NOTE = (
    "Not possible as asked; nothing was stored for the student to accept. Explain why in one or two sentences and "
    "offer the alternatives. When the student picks one, call make_it_fit."
)


# ---------------------------------------------------------------- tokens


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


@dataclass(frozen=True)
class Caller:
    token_id: int
    user_id: int
    scopes: frozenset[str]


def authenticate(token: str) -> Caller | None:
    """The student a live token belongs to, or None. Admins never have one (the routes refuse to make it), and a
    token outlives nothing: revoked (deleted), or its owner no longer a student, it stops working."""
    if not token.startswith(TOKEN_PREFIX):
        return None
    with connect() as db:
        row = db.execute(
            "SELECT t.id, t.user_id, t.scopes FROM mcp_tokens t JOIN users u ON u.id = t.user_id "
            "WHERE t.token_hash = %s AND u.role = 'student'",
            (hash_token(token),),
        ).fetchone()
        if row is None:
            return None
        db.execute(
            "UPDATE mcp_tokens SET last_used_at = now() WHERE id = %s AND (last_used_at IS NULL OR last_used_at < now() - interval '1 minute')",
            (row["id"],),
        )
    return Caller(row["id"], row["user_id"], frozenset(row["scopes"]))


def over_rate(token_id: int) -> bool:
    """True once a token has made more than RATE_PER_MINUTE calls this minute."""
    key = f"mcp:rate:{token_id}:{int(time.time() // 60)}"
    with redis_client.pipeline() as pipe:
        pipe.incr(key)
        pipe.expire(key, 120)
        count = pipe.execute()[0]
    return int(count) > RATE_PER_MINUTE


# ---------------------------------------------------------------- tools


def _tool(schema: dict[str, Any], read: bool) -> types.Tool:
    fn = schema["function"]
    return types.Tool(
        name=fn["name"],
        description=fn["description"],
        input_schema=fn["parameters"],
        annotations=types.ToolAnnotations(read_only_hint=read, destructive_hint=False, open_world_hint=False),
    )


READ_TOOLS = [_tool(s, True) for s in READ_SCHEMAS]
PROPOSE_TOOLS = [_tool(s, False) for s in PROPOSE_SCHEMAS]


def allowed(caller: Caller) -> list[types.Tool]:
    return READ_TOOLS + (PROPOSE_TOOLS if "propose" in caller.scopes else [])


def _review_url() -> str:
    origins = get_settings().cors_origins
    return origins[0] if origins else ""


def _to_bell(db: Conn, uid: int, out: dict[str, Any]) -> None:
    """Put a pending preview in the student's bell, where the card is accepted or rejected (the same card the
    chat shows). The bell's daily cap is the buddy's own and doesn't count these (proactive.allowed)."""
    label = str(out.get("this_card_contains_only") or "a change to your roadmap")
    body = f"Your assistant suggested: {label}. Nothing changes until you accept it."[:600]
    db.execute(
        "INSERT INTO buddy_notifications (user_id, family, kind, trigger_key, body, proposal_id) VALUES (%s, 'mcp', 'suggestion', %s, %s, %s) "
        "ON CONFLICT (user_id, trigger_key) DO NOTHING",
        (uid, f"mcp:{out['proposal_id']}", body, out["proposal_id"]),
    )


def run(caller: Caller, name: str, args: dict[str, Any]) -> tuple[str, bool]:
    """Run one tool for the caller. Returns the JSON text for the assistant and whether it is an error."""
    if name not in READ_NAMES and not (name in PROPOSE_NAMES and "propose" in caller.scopes):
        if name in PROPOSE_NAMES:
            return f"Error: {name} proposes a change, and this token may only read. The student can make a token that may propose.", True
        return f"Error: unknown tool {name}", True
    uid = caller.user_id
    try:
        with connect() as db:
            if name in BUDDY_READS:
                return tools.fit_json(engine.to_json(buddy_tools.HANDLERS[name](db, uid, None, **tools.current_ids(args))), RESULT_LIMIT["read"]), False
            out = tools.call(db, uid, name, args)
            if name in READ_NAMES:
                if isinstance(out, dict):
                    out = {k: v for k, v in out.items() if k != "card"}  # the web page's card; the rest is the same
                return tools.fit_json(engine.to_json(out), RESULT_LIMIT["read"]), False
            pending = out.get("status") == "pending"
            out = {k: v for k, v in out.items() if k != "instruction"}
            out["instruction"] = PROPOSAL_NOTE if pending else IMPOSSIBLE_NOTE
            if pending:
                out["review_url"] = _review_url()
                _to_bell(db, uid, out)
            return tools.fit_json(engine.to_json(out), RESULT_LIMIT["propose"]), False
    except tools.ToolError as exc:
        return f"Error: {exc}", True
    except LookupError as exc:  # no goal or no record yet
        return f"Error: not available for this student: {exc}", True
    except TypeError as exc:
        return f"Error: bad arguments for {name}: {exc}", True


# ---------------------------------------------------------------- the MCP server


def _caller(ctx: Any) -> Caller:
    caller = getattr(ctx.request, "scope", {}).get(SCOPE_KEY)
    if not isinstance(caller, Caller):  # the gate always sets it; a request can't reach here without one
        raise PermissionError("no MCP caller on the request")
    return caller


async def _list_tools(ctx: Any, _params: Any) -> types.ListToolsResult:
    return types.ListToolsResult(tools=allowed(_caller(ctx)))


async def _call_tool(ctx: Any, params: types.CallToolRequestParams) -> types.CallToolResult:
    caller = _caller(ctx)
    started = time.perf_counter()
    try:
        text, error = await anyio.to_thread.run_sync(run, caller, params.name, dict(params.arguments or {}))
    except Exception:
        log.exception("mcp tool %s failed (token %s)", params.name, caller.token_id)
        text, error = "Error: something went wrong in Kibo. Try again.", True
    log.info("mcp token=%s tool=%s ms=%d %s", caller.token_id, params.name, (time.perf_counter() - started) * 1000, "error" if error else "ok")
    return types.CallToolResult(content=[types.TextContent(text=text)], is_error=error)


server: Server[Any] = Server("kibo", version="1.0", title="Kibo", instructions=INSTRUCTIONS, on_list_tools=_list_tools, on_call_tool=_call_tool)
server.middleware = []  # no OpenTelemetry spans: nothing here may be exported anywhere

_manager: StreamableHTTPSessionManager | None = None


@asynccontextmanager
async def running() -> AsyncIterator[None]:
    """For the app's lifespan. A fresh manager each time, since one can only be run once (the tests start the app
    more than once)."""
    global _manager
    manager = StreamableHTTPSessionManager(
        app=server,
        json_response=True,
        stateless=True,
        # Host and Origin are checked by the gate below; the token is what really guards the endpoint
        security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    async with manager.run():
        _manager = manager
        try:
            yield
        finally:
            _manager = None


def _error(status: int, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": message}}, status_code=status, headers=headers)


async def _gate(scope: Scope, receive: Receive, send: Send) -> None:
    """The /mcp endpoint: check the Origin, the token and the rate, then hand over to the SDK."""
    if scope["type"] != "http":
        return
    headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
    origin = headers.get("origin")
    if origin and origin not in get_settings().cors_origins:
        # a web page calling localhost (DNS rebinding): MCP clients aren't browsers and send no Origin
        await _error(403, "This origin may not call Kibo's MCP endpoint.")(scope, receive, send)
        return
    auth = headers.get("authorization", "")
    token = auth[7:].strip() if auth[:7].lower() == "bearer " else ""
    caller = await anyio.to_thread.run_sync(authenticate, token) if token else None
    if caller is None:
        await _error(401, "Missing or invalid token. Make one in Kibo: Profile → Connected assistants.", {"WWW-Authenticate": 'Bearer realm="kibo"'})(scope, receive, send)
        return
    if await anyio.to_thread.run_sync(over_rate, caller.token_id):
        await _error(429, f"Too many calls: at most {RATE_PER_MINUTE} a minute.", {"Retry-After": "60"})(scope, receive, send)
        return
    if _manager is None:
        await _error(503, "Kibo's MCP endpoint isn't running yet.")(scope, receive, send)
        return
    scope[SCOPE_KEY] = caller
    await _manager.handle_request(scope, receive, send)


class _Endpoint:
    """`_gate` as an ASGI app object: given a plain function, Starlette's Route would call it as a request handler."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await _gate(scope, receive, send)


gate = _Endpoint()
