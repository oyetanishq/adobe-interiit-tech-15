"""Playground: run C++, Python, SQL or a notebook in the grader's sandbox and see the raw output.

Nothing is graded or stored as evidence. A run's token is tied to the student in Redis for an hour,
so nobody can read another student's run.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from api import grader
from api.db import redis_client
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/playground", tags=["playground"])

RUN_TTL = 3600


class RunIn(BaseModel):
    tool: str = Field(pattern="^(cpp|python|sql|notebook)$")
    code: str = Field(min_length=1, max_length=1_000_000)
    stdin: str = Field(default="", max_length=1_000_000)
    dataset: str = Field(default="empty", max_length=40)


@router.get("")
def info(user: CurrentStudent) -> dict[str, Any]:
    """What the page needs up front: whether the grader is up, and the SQL sample databases."""
    try:
        return {"available": True, "datasets": grader.run_datasets()}
    except grader.GraderError as exc:
        return {"available": False, "reason": str(exc), "datasets": ["empty"]}


@router.post("/runs", status_code=status.HTTP_202_ACCEPTED)
def start(body: RunIn, user: CurrentStudent) -> dict[str, Any]:
    try:
        token = grader.run(body.tool, body.code, body.stdin, body.dataset)
    except grader.GraderError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    redis_client.set(f"playground:{token}", user["id"], ex=RUN_TTL)
    return {"token": token}


@router.get("/runs/{token}")
def poll(token: str, user: CurrentStudent) -> dict[str, Any]:
    owner = redis_client.get(f"playground:{token}")
    if owner is None or int(owner) != user["id"]:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown run")
    try:
        st = grader.status(token)
        if st.get("status") == "completed":
            return {"status": "done", "output": grader.result(token).get("playground")}
    except grader.GraderError as exc:
        return {"status": "pending", "stage": "unreachable", "detail": str(exc)}
    if st.get("status") == "failed":
        return {"status": "failed", "error": (st.get("error") or {}).get("message") or "The run failed."}
    return {"status": "pending", "stage": st.get("status")}
