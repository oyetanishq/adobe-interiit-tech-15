"""A fake OpenAI-compatible model for stress tests (docs/stress-testing/README.md).

The api reaches it through LiteLLM (LLM_API_BASE=http://fakellm:9000/v1, LLM_MODEL=fake), so a run costs no tokens
and measures our code, not a provider. It answers every model call the api makes in the shape the api expects,
picked from the system prompt:

- a buddy turn (streamed, with tools): a message about hours gets a `set_hours` tool call first ("2 hours" sets
  2 hours Monday to Friday; no number sets 1), then a short reply
  once the tool result is back; anything else gets a short reply;
- the feelings check, consolidation, the memory profile, a call summary: small valid JSON;
- a bell notification: one line.

Speed and failures are set at run time, so a test can change them without restarting anything:

    POST /_control  {"delay_ms": 1500, "tokens_per_s": 60, "mode": "none", "fail_rate": 0.3}
    GET  /_stats    calls per kind and per outcome since the last reset
    POST /_reset    zero the counters and go back to the defaults

Modes: none, refuse (close the connection at once), timeout (never answer), bad_json (unreadable JSON and empty
tool arguments), cut_off (finish_reason "length"), http_500 (a 500 on `fail_rate` of the calls).

A consolidation reply creates one note per STRESS-<token> it finds in the transcript, so a race test can check
that every conversation's fact landed exactly once.

Standard library only; one thread per request.
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
import uuid
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

DEFAULTS: dict[str, Any] = {
    "delay_ms": int(os.environ.get("DELAY_MS", "0")),
    "tokens_per_s": float(os.environ.get("TOKENS_PER_S", "0")),  # 0 = all at once
    "mode": os.environ.get("FAKE_MODE", "none"),
    "fail_rate": float(os.environ.get("FAIL_RATE", "1.0")),
}
state: dict[str, Any] = dict(DEFAULTS)
stats: Counter[str] = Counter()
lock = threading.Lock()

REPLY = (
    "Here is where things stand. Your roadmap for this week is on track, and the next task is a short practice set. "
    "If you want to change your hours or your target date, tell me and I will prepare a preview for you to check."
)
HOURS = re.compile(r"\bhours?\b", re.I)
HOURS_N = re.compile(r"(\d+(?:\.\d+)?)\s*hours?\b", re.I)
TOKEN = re.compile(r"STRESS-[A-Za-z0-9]+")


def kind_of(body: dict[str, Any]) -> str:
    system = next((m.get("content") or "" for m in body.get("messages", []) if m.get("role") == "system"), "")
    if body.get("stream"):
        return "buddy"
    if "name the feeling" in system:
        return "feelings"
    if "long-term memory store" in system:
        return "consolidate"
    if "user profile that an assistant sees" in system:
        return "profile"
    if "notes for a study group's video call" in system:
        return "call_summary"
    if "writing ONE short notification" in system:
        return "bell"
    return "other"


def text_of(messages: list[dict[str, Any]]) -> str:
    return "\n".join(str(m.get("content") or "") for m in messages)


def json_reply(kind: str, body: dict[str, Any]) -> str:
    if state["mode"] == "bad_json":
        return "{not json"
    if kind == "feelings":
        return json.dumps({"feeling": "neutral", "crisis": False})
    if kind == "consolidate":
        tokens = sorted(set(TOKEN.findall(text_of(body.get("messages", [])))))
        ops = [
            {"op": "create", "type": "fact", "id": f"stress-{t[7:].lower()}", "facts": [f"The student mentioned {t}."],
             "aliases": [t.lower(), f"stress {t[7:].lower()}", "stress test"]}
            for t in tokens
        ]
        return json.dumps({"ops": ops})
    if kind == "profile":
        return json.dumps({"life_context": "A student using Kibo.", "communication_style": "Short, plain replies.", "autonomy": "Decides for themselves."})
    if kind == "call_summary":
        return json.dumps({"summary": "- Went over the week's topics.", "decisions": [], "action_items": [], "topics": []})
    if kind == "bell":
        return "A short task is waiting for you today."
    return json.dumps({"checks": [], "criteria": [], "score": 0})


def buddy_plan(body: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """The reply text and, for a turn that should call a tool first, the tool call."""
    messages = body.get("messages", [])
    last_user = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=-1)
    tool_done = any(m.get("role") == "tool" for m in messages[last_user + 1 :])
    names = {t.get("function", {}).get("name") for t in body.get("tools") or []}
    asked = str(messages[last_user].get("content") or "") if last_user >= 0 else ""
    if not tool_done and "set_hours" in names and body.get("tool_choice") != "none" and HOURS.search(asked):
        m = HOURS_N.search(asked)
        hours = float(m.group(1)) if m else 1.0
        args = "" if state["mode"] == "bad_json" else json.dumps({d: hours for d in ("mon", "tue", "wed", "thu", "fri")})
        return "", {"id": f"call_{uuid.uuid4().hex[:12]}", "type": "function", "function": {"name": "set_hours", "arguments": args}}
    if tool_done:
        return "I've prepared that change for you to review. Nothing changes until you accept it.", None
    return REPLY, None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args: Any) -> None:  # quiet
        pass

    def _send_json(self, code: int, data: Any) -> None:
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self) -> dict[str, Any]:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self) -> None:
        if self.path.startswith("/_stats"):
            with lock:
                self._send_json(200, {"state": state, "calls": dict(stats)})
        elif self.path.startswith("/health"):
            self._send_json(200, {"status": "ok"})
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path.startswith("/_control"):
            body = self._body()
            with lock:
                state.update({k: v for k, v in body.items() if k in DEFAULTS})
                self._send_json(200, state)
            return
        if self.path.startswith("/_reset"):
            with lock:
                state.clear()
                state.update(DEFAULTS)
                stats.clear()
            self._send_json(200, state)
            return
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self._send_json(404, {"error": "not found"})
            return
        body = self._body()
        kind = kind_of(body)
        mode = state["mode"]
        with lock:
            stats[f"{kind}"] += 1
        if mode == "refuse":
            with lock:
                stats[f"{kind}:refused"] += 1
            self.close_connection = True
            self.connection.close()
            return
        if mode == "timeout":
            with lock:
                stats[f"{kind}:timeout"] += 1
            time.sleep(3600)
            return
        if mode == "http_500" and random.random() < float(state["fail_rate"]):
            with lock:
                stats[f"{kind}:500"] += 1
            self._send_json(500, {"error": {"message": "fake provider error", "type": "server_error"}})
            return
        if state["delay_ms"]:
            time.sleep(state["delay_ms"] / 1000)
        finish = "length" if mode == "cut_off" else "stop"
        if body.get("stream"):
            self._stream(body, finish)
        else:
            content = json_reply(kind, body)
            self._send_json(200, completion(body, content, finish))

    def _stream(self, body: dict[str, Any], finish: str) -> None:
        text, call = buddy_plan(body)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        cid, model = f"chatcmpl-{uuid.uuid4().hex[:12]}", body.get("model", "fake")

        def emit(delta: dict[str, Any], reason: str | None = None) -> None:
            chunk = {"id": cid, "object": "chat.completion.chunk", "created": int(time.time()), "model": model,
                     "choices": [{"index": 0, "delta": delta, "finish_reason": reason}]}
            self._chunk(f"data: {json.dumps(chunk)}\n\n")

        emit({"role": "assistant", "content": ""})
        if call:
            emit({"tool_calls": [{"index": 0, **call}]})
            emit({}, "tool_calls")
        else:
            words = text.split(" ")
            pace = 1 / float(state["tokens_per_s"]) if state["tokens_per_s"] else 0
            for i, w in enumerate(words):
                emit({"content": (" " if i else "") + w})
                if pace:
                    time.sleep(pace)
            emit({}, finish)
        usage = {"id": cid, "object": "chat.completion.chunk", "created": int(time.time()), "model": model, "choices": [],
                 "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140}}
        self._chunk(f"data: {json.dumps(usage)}\n\n")
        self._chunk("data: [DONE]\n\n")
        self._chunk("")

    def _chunk(self, s: str) -> None:
        raw = s.encode()
        self.wfile.write(f"{len(raw):x}\r\n".encode() + raw + b"\r\n")
        self.wfile.flush()


def completion(body: dict[str, Any], content: str, finish: str) -> dict[str, Any]:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:12]}", "object": "chat.completion", "created": int(time.time()),
        "model": body.get("model", "fake"),
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
    }


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 512


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "9000"))
    print(f"fake model on :{port}", flush=True)
    Server(("0.0.0.0", port), Handler).serve_forever()
