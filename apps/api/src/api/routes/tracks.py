"""The student's domain tracks (docs/domain-roadmaps/README.md): see them, and preview adding or removing one.

A preview is the usual proposal card (tools.propose); the student accepts it with POST /api/me/proposals/{id}.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from api import domain_goal, engine, tools
from api.db import Db
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me", tags=["tracks"])


@router.get("/tracks")
def my_tracks(user: CurrentStudent, db: Db) -> dict[str, Any]:
    out = domain_goal.summary(engine.settings_row(db, user["id"])["goal_variant_id"])
    if out is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No domain goal yet")
    return out


class FitIn(BaseModel):
    """What to change as well, when the change alone doesn't fit by the target date (the impossible card's
    alternatives): a later date, more minutes every day, or keeping the date and trimming optional work."""

    kind: Literal["later_date", "more_minutes", "compress"]
    date: str | None = None  # later_date: YYYY-MM-DD
    minutes: int | None = Field(default=None, ge=5, le=360)  # more_minutes: added to every day


class TrackChangeIn(BaseModel):
    op: Literal["add_track", "remove_track", "add_topic", "remove_topic"]
    ref: str  # a track id, or a topic id
    fit: FitIn | None = None


def _fix(db: Any, uid: int, fit: FitIn) -> dict[str, Any]:
    """The fit as one of the buddy's write tools, to go on the same card as the track change."""
    s = engine.settings_row(db, uid)
    if fit.kind == "later_date":
        if not fit.date:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A later date is needed")
        return {"tool": "change_deadline", "args": {"date": fit.date, "mode": "full"}}
    if fit.kind == "compress":
        return {"tool": "change_deadline", "args": {"date": str(s["hard_date"]), "mode": "compress"}}
    if not fit.minutes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "How many minutes a day?")
    hours = {d: round((m + fit.minutes) / 60, 4) for d, m in zip(tools.DAYS, s["weekday_minutes"], strict=True)}
    return {"tool": "set_hours", "args": hours}


def _fit_label(fit: FitIn) -> str:
    if fit.kind == "later_date":
        return f"target date {fit.date}"
    if fit.kind == "compress":
        return "trim optional work to keep the date"
    return f"{fit.minutes} more minutes every day"


@router.post("/tracks/preview")
def preview(body: TrackChangeIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """A preview card for one track or topic change; with `fit`, the change and what makes it fit on one card."""
    key = "track_id" if body.op.endswith("track") else "topic_id"
    try:
        if body.fit is None:
            out = tools.propose(db, user["id"], body.op, {key: body.ref})
        else:
            changes = [{"tool": body.op, "args": {key: body.ref}}, _fix(db, user["id"], body.fit)]
            out = tools.propose(db, user["id"], "change_several", {"changes": changes})
            label = out["label"].split(" + ")[0] + " + " + _fit_label(body.fit)
            db.execute("UPDATE proposals SET preview = jsonb_set(preview, '{label}', to_jsonb(%s::text)) WHERE id = %s", (label, out["proposal_id"]))
    except tools.ToolError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    row = db.execute("SELECT * FROM proposals WHERE id = %s", (out["proposal_id"],)).fetchone()
    return tools.public_proposal(row)
