"""Shared by the race tests: the stack's addresses, logging in, asking the buddy for a change of hours, and firing
requests at the same moment from many threads. docs/stress-testing/README.md has the plan."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

import httpx
import psycopg

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:18080")
FAKE = os.environ.get("FAKE_URL", "http://127.0.0.1:19000")
DB = os.environ.get("STRESS_DATABASE_URL", "postgresql://buddy:buddy@127.0.0.1:15432/buddy")
PASSWORD = os.environ.get("STUDENT_PASSWORD", "student123")
USERS = json.loads((Path(__file__).resolve().parents[1] / "k6" / "users.json").read_text())

if ":15432/" not in DB and not os.environ.get("STRESS_ALLOW_OTHER_DB"):
    raise SystemExit("refusing to run against a database other than the stress stack's")


def login(email: str) -> dict[str, str]:
    r = httpx.post(f"{BASE}/api/auth/login", json={"email": email, "password": PASSWORD}, timeout=30)
    r.raise_for_status()
    return dict(r.cookies)


def sse(body: str) -> list[tuple[str, Any]]:
    out = []
    for block in body.split("\n\n"):
        event, data = "message", []
        for line in block.split("\n"):
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].strip())
        if data:
            raw = "\n".join(data)
            try:
                out.append((event, json.loads(raw)))
            except json.JSONDecodeError:
                out.append((event, raw))
    return out


def propose_hours(cookies: dict[str, str], tries: tuple[float, ...] = (3, 1, 2, 4)) -> dict[str, Any]:
    """A pending set_hours proposal, made through a real chat turn with the fake model. The first number of hours
    that differs from the student's current ones gives a proposal."""
    httpx.post(f"{FAKE}/_reset", timeout=10)
    for hours in tries:
        r = httpx.post(f"{BASE}/api/me/chat", json={"message": f"Can I do only {hours:g} hours on weekdays from now on?"}, cookies=cookies, timeout=120)
        r.raise_for_status()
        for event, data in sse(r.text):
            if event == "proposal" and data.get("status") == "pending":
                return data
    raise RuntimeError("the buddy made no proposal")


def at_once(n: int, fn: Callable[[int], Any]) -> tuple[list[Any], float]:
    """Run fn(i) in n threads released together by a barrier. Returns the results in order and the wall time."""
    barrier = threading.Barrier(n)
    results: list[Any] = [None] * n

    def run(i: int) -> None:
        barrier.wait()
        try:
            results[i] = fn(i)
        except Exception as exc:  # noqa: BLE001 - a crash is a result too
            results[i] = exc

    threads = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    start = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results, time.perf_counter() - start


def db() -> psycopg.Connection:
    return psycopg.connect(DB, autocommit=True)


def plan_versions(conn: psycopg.Connection, uid: int) -> list[int]:
    return [r[0] for r in conn.execute("SELECT version FROM plans WHERE user_id = %s ORDER BY version", (uid,)).fetchall()]


def write_result(path: str | None, result: dict[str, Any]) -> None:
    text = json.dumps(result, indent=2, default=str)
    print(text)
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text + "\n")
