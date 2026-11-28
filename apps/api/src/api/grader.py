"""Client for the practical grader (apps/grader, apps/executor). It runs as its own services in compose.

Submissions are asynchronous: submit returns a token, the API polls it while the browser polls us, and the
finished result is copied into `attempts` (the grader forgets results after 24 hours).
"""

from __future__ import annotations

from typing import Any

import httpx

from api.config import get_settings


class GraderError(RuntimeError):
    pass


def _url(path: str) -> str:
    base = get_settings().grader_url.rstrip("/")
    if not base:
        raise GraderError("Practical grading is not configured (GRADER_URL)")
    return f"{base}{path}"


def _unwrap(resp: httpx.Response) -> Any:
    try:
        body = resp.json()
    except ValueError as exc:
        raise GraderError(f"grader answered {resp.status_code}") from exc
    if not body.get("success", False):
        raise GraderError(body.get("error") or body.get("code") or f"grader answered {resp.status_code}")
    return body.get("data")


def challenge(challenge_id: str) -> dict[str, Any]:
    try:
        return _unwrap(httpx.get(_url(f"/api/v1/challenges/{challenge_id}"), timeout=10))
    except httpx.HTTPError as exc:
        raise GraderError("The grader is not reachable") from exc


def file(challenge_id: str, name: str) -> httpx.Response:
    try:
        return httpx.get(_url(f"/api/v1/challenges/{challenge_id}/files/{name}"), timeout=30)
    except httpx.HTTPError as exc:
        raise GraderError("The grader is not reachable") from exc


def submit(challenge_id: str, filename: str, content: bytes, language: str | None = None) -> str:
    """Queue a submission. For a coding task, `language` (cpp or python) picks the executor; without it the
    grader goes by the file extension."""
    data = {"challenge_id": challenge_id}
    if language:
        data["language"] = language
    try:
        resp = httpx.post(
            _url("/api/v1/submissions"),
            data=data,
            files={"file": (filename, content)},
            timeout=60,
        )
    except httpx.HTTPError as exc:
        raise GraderError("The grader is not reachable") from exc
    return _unwrap(resp)["token"]


def status(token: str) -> dict[str, Any]:
    try:
        return _unwrap(httpx.get(_url(f"/api/v1/submissions/{token}/status"), timeout=10))
    except httpx.HTTPError as exc:
        raise GraderError("The grader is not reachable") from exc


def result(token: str) -> dict[str, Any]:
    try:
        return _unwrap(httpx.get(_url(f"/api/v1/submissions/{token}/result"), timeout=10))
    except httpx.HTTPError as exc:
        raise GraderError("The grader is not reachable") from exc


def run(tool: str, code: str, stdin: str = "", dataset: str = "empty") -> str:
    """Queue a playground run (cpp, python, sql or notebook). Poll it with `status` and read it with `result`."""
    try:
        resp = httpx.post(_url("/api/v1/runs"), json={"tool": tool, "code": code, "stdin": stdin, "dataset": dataset}, timeout=30)
    except httpx.HTTPError as exc:
        raise GraderError("The grader is not reachable") from exc
    return _unwrap(resp)["token"]


def run_datasets() -> list[str]:
    try:
        return _unwrap(httpx.get(_url("/api/v1/runs/datasets"), timeout=10))["datasets"]
    except httpx.HTTPError as exc:
        raise GraderError("The grader is not reachable") from exc
