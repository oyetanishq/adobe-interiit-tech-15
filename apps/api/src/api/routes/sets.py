"""Timed sets: coding mocks, mock-interview sets and timed quizzes (api/sets.py). They are the goal's own
evidence on Mastery. A set's tasks are answered on their usual pages; a timed quiz is answered here."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from api import engine, sets
from api.db import Db
from api.routes.practice import resolve_attempt
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/sets", tags=["sets"])


class StartIn(BaseModel):
    kind: str
    skill_id: str | None = None  # for a skill's timed quiz


@router.get("")
def list_sets(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The set in progress (if any) and the finished ones, newest first."""
    uid = user["id"]
    open_ = sets.running(db, uid)
    current = sets.view(db, uid, open_["id"], resolve_attempt) if open_ else None
    done = [
        {"id": s["id"], "kind": s["kind"], "title": sets.KINDS[s["kind"]]["title"], "ref": s["ref"], "finished_at": s["finished_at"], "result": {k: v for k, v in s["result"].items() if k != "items"}}
        for s in reversed(sets.finished_sets(db, uid))
    ]
    return engine.to_json({"running": current if current and not current["finished"] else None, "finished": done})


@router.post("", status_code=status.HTTP_201_CREATED)
def start_set(body: StartIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        return engine.to_json(sets.start(db, user["id"], body.kind, body.skill_id))
    except sets.SetError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("/{set_id}")
def get_set(set_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        return engine.to_json(sets.view(db, user["id"], set_id, resolve_attempt))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


class SetAnswer(BaseModel):
    question_id: str
    option_id: str
    response_ms: int | None = Field(default=None, ge=0)  # from the question shown to this answer


@router.post("/{set_id}/answer")
def answer_set(set_id: int, body: SetAnswer, user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        return sets.answer(db, user["id"], set_id, body.question_id, body.option_id, body.response_ms)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except sets.SetError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.post("/{set_id}/finish")
def finish_set(set_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Hand the set in before the time is up. Whatever is unanswered counts as zero."""
    try:
        return engine.to_json(sets.finish(db, user["id"], set_id, resolve_attempt))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
