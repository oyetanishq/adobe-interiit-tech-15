"""The student's domain goal (docs/roadmap/career-goals.md): their career goal and the tracks on top of it. See them, and
preview adding a track (at a depth), changing its depth, removing it, adding or removing a topic, or switching goal.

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
    op: Literal["add_track", "remove_track", "add_topic", "remove_topic", "set_goal"]
    ref: str  # a track id, a topic id, or (set_goal) a goal id from GET /tracks "goals"
    depth: Literal["basics", "working", "full"] | None = None  # add_track only
    fit: FitIn | None = None


def _change(body: TrackChangeIn) -> tuple[str, dict[str, Any]]:
    """The buddy's write tool and arguments for the change."""
    if body.op == "set_goal":
        return "change_goal", {"variant_id": body.ref}
    if body.op.endswith("track"):
        return body.op, {"track_id": body.ref, **({"depth": body.depth} if body.depth and body.op == "add_track" else {})}
    return body.op, {"topic_id": body.ref}


def _fix(db: Any, uid: int, fit: FitIn) -> dict[str, Any]:
    """The fit as one of the buddy's write tools, to go on the same card as the track change (tools.fit_change)."""
    try:
        return tools.fit_change(db, uid, fit.kind, fit.date, fit.minutes)
    except tools.ToolError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc).capitalize()) from None


def _fit_label(fit: FitIn) -> str:
    return tools.fit_label(fit.kind, fit.date, fit.minutes)


@router.post("/tracks/preview")
def preview(body: TrackChangeIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """A preview card for one track or topic change; with `fit`, the change and what makes it fit on one card."""
    tool, args = _change(body)
    try:
        if body.fit is None:
            out = tools.propose(db, user["id"], tool, args)
        else:
            changes = [{"tool": tool, "args": args}, _fix(db, user["id"], body.fit)]
            out = tools.propose(db, user["id"], "change_several", {"changes": changes})
            label = out["label"].split(" + ")[0] + " + " + _fit_label(body.fit)
            db.execute("UPDATE proposals SET preview = jsonb_set(preview, '{label}', to_jsonb(%s::text)) WHERE id = %s", (label, out["proposal_id"]))
    except tools.ToolError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    row = db.execute("SELECT * FROM proposals WHERE id = %s", (out["proposal_id"],)).fetchone()
    return tools.public_proposal(row)
