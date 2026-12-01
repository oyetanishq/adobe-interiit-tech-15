"""The student's own profile: academic record, buddy, and what Profile & settings shows and changes
(docs/fork-redesign, Phase 2)."""

from __future__ import annotations

import io
import secrets
from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response, UploadFile, status
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field

from api import capacity, engine, tools
from api.db import Db
from api.engine import kb
from api.profiles import load_profile
from api.roadmap.replan import replan
from api.routes.dashboard import _save_state, _state
from api.routes.plan import ProposalIn, apply_preview, option_view
from api.schemas import StudentProfile
from api.security import CurrentStudent, CurrentUser

router = APIRouter(prefix="/api/me", tags=["profile"])
# Profile photos are read by URL (an <img>), for the user and the admins
photos = APIRouter(prefix="/api/users", tags=["profile"])


@router.get("/profile")
def my_profile(user: CurrentUser, db: Db) -> StudentProfile:
    """The logged-in student's own profile and academic record. Read-only: admins make the edits."""
    student = load_profile(db, user["id"]) if user["role"] == "student" else None
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Only students have a profile")
    return StudentProfile.model_validate(student)


class BuddyIn(BaseModel):
    buddy: Literal["penguin", "rabbit", "fox", "dragon", "owl", "cat"]


@router.put("/buddy")
def set_buddy(body: BuddyIn, user: CurrentUser, db: Db) -> dict[str, str]:
    """Pick the companion character (any role; only students see it today)."""
    db.execute("UPDATE users SET buddy = %s WHERE id = %s", (body.buddy, user["id"]))
    return {"buddy": body.buddy}


class WeekIn(BaseModel):
    weekday_minutes: list[int] = Field(min_length=7, max_length=7)


@router.post("/profile/week/preview")
def week_preview(body: WeekIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """New time for each day, as a preview: the roadmap re-planned from tomorrow keeping all its work (today stays
    as it is), stored as a proposal to accept with POST /profile/week. If the goal would no longer fit before the
    target date, the preview comes back "impossible" with the shortfall and what would make it fit."""
    uid = user["id"]
    minutes = body.weekday_minutes
    if any(m < 0 or m > 16 * 60 for m in minutes):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Each day is between 0 and 16 hours")
    if not any(minutes):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Give at least one day some time")
    before = list(engine.settings_row(db, uid)["weekday_minutes"])
    if minutes == before:
        raise HTTPException(status.HTTP_409_CONFLICT, "These are already your times")
    return _week_proposal(db, uid, minutes, before, "Changed the time for each day")


def _week_proposal(db: Any, uid: int, minutes: list[int], before: list[int], label: str, more: dict[str, Any] | None = None) -> dict[str, Any]:
    """Store a new week as a proposal (re-planned from tomorrow, keeping all the work). Nothing changes until it is
    accepted with POST /profile/week."""
    cur = engine.current_plan(db, uid)
    if cur is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No roadmap yet")
    tomorrow = engine.today_for(db, uid) + timedelta(days=1)
    overrides = {"weekday_minutes": minutes}
    shift = replan(kb(), engine.engine_profile(db, uid, overrides), engine.events(db, uid), tomorrow, cur["plan"])["shift"]
    tools.supersede(db, uid, ["week"])
    extra = {"weekday_minutes": minutes, "settings_before": {"weekday_minutes": before}, "finish_date": shift["finish_date"], **(more or {})}
    stored = tools.store_proposal(db, uid, cur, {"tool": "week", "args": overrides, "overrides": overrides}, label, shift["plan"], extra)
    message = None
    if stored["status"] != "pending":
        if not shift["offered"]:
            hours = round(shift["plan"]["summary"]["shortfall_minutes"] / 60, 1)
            when = date.fromisoformat(str(shift["plan"]["hard_date"])).strftime("%-d %b %Y")
            message = f"With these times your goal no longer fits before {when}: it needs {hours} more hours. Add some time, or ask My Buddy about moving the target date."
        else:
            message = stored["note"]
    return engine.to_json({
        **option_view(stored),
        "message": message,
        "weekday_minutes": minutes,
        "previous_finish": cur["plan"]["summary"].get("finish_date"),
        "finish_date": shift["finish_date"],
        "changes_total": stored["changes_total"],
    })


@router.get("/profile/capacity")
def my_capacity(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Observed weekly hours against the declared week (handoff F-026; api/capacity.py). Read-only."""
    return engine.to_json(capacity.capacity(db, user["id"]))


class CapacityIn(BaseModel):
    # what the student said when asked what is getting in the way: the question comes first, always
    constraint: str = Field(min_length=1, max_length=600)


@router.post("/profile/capacity/preview")
def capacity_preview(body: CapacityIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """After the student has answered the constraints question: a smaller week sized to the time they have been
    finding (C from F-026), stored as a preview. The declared week stays as it is until the student accepts it
    with POST /profile/week. Only offered at UNDER_CAPACITY (R < 0.60)."""
    uid = user["id"]
    cap = capacity.capacity(db, uid)
    if cap["band"] != "UNDER_CAPACITY":
        raise HTTPException(status.HTTP_409_CONFLICT, "Your week matches the time you have been finding: nothing to resize")
    before = [int(m) for m in engine.settings_row(db, uid)["weekday_minutes"]]
    minutes = capacity.scale_week(before, cap["capacity_minutes"])
    if minutes == before:
        raise HTTPException(status.HTTP_409_CONFLICT, "These are already your times")
    more = {"capacity": {k: cap[k] for k in ("band", "declared_minutes", "capacity_minutes", "ratio", "weeks")}, "constraint": body.constraint.strip()}
    out = _week_proposal(db, uid, minutes, before, "A lighter week, sized to the time you've been finding", more)
    return {**out, "capacity": cap}


@router.post("/profile/week")
def change_week(body: ProposalIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Apply the previewed times and roadmap (the proposal id from /profile/week/preview). Undo (the dashboard's
    /adjustments/{id}/undo) restores both the old roadmap and the old times."""
    uid = user["id"]
    applied = apply_preview(db, uid, body.proposal_id, {"week"})
    extra = applied["preview"]["extra"]
    finish = extra["finish_date"]
    record = {
        "id": secrets.token_hex(6),
        "kind": "move",
        "summary": ("Sized your week to the time you've been finding" if extra.get("capacity") else "Changed your time for each day") + (f" · finish on {date.fromisoformat(finish).strftime('%-d %b')}" if finish else "") + ".",
        "at": engine.engine_now(db, uid),
        "from_version": applied["base_version"],
        "to_version": applied["version"],
        "settings_before": extra["settings_before"],
        "changes": [{"title": ch["title"], "change": ch["change"], "reason": ch["reason"]} for ch in applied["preview"]["plan"].get("changes", [])[:12]],
    }
    data = _state(db, uid)
    data["adjustments"].append(record)
    _save_state(db, uid, data)
    return engine.to_json({**record, "weekday_minutes": extra["weekday_minutes"], "previous_finish": applied["preview"]["before"].get("finish_date"), "finish_date": finish})


# ---------------------------------------------------------------- profile photo

AVATAR_MAX_BYTES = 2 * 1024 * 1024  # what the browser may send; what's stored is far smaller
AVATAR_SIZE = 256
AVATAR_MAX_PIXELS = 40_000_000  # refuse anything bigger before decoding it (a "decompression bomb")


def _avatar_image(content: bytes) -> bytes:
    """Check an upload is a real JPEG, PNG or WebP, then re-encode it: square (cropped to the middle), 256 px,
    WebP. Nothing else from the file is kept, such as a phone photo's location."""
    try:
        with Image.open(io.BytesIO(content)) as probe:
            if probe.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValueError("format")
            if probe.width * probe.height > AVATAR_MAX_PIXELS:
                raise ValueError("size")
            probe.verify()
        with Image.open(io.BytesIO(content)) as im:  # verify() leaves the image unusable, so open it again
            im = ImageOps.exif_transpose(im)  # a phone photo stored on its side comes out upright
            im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
            im = ImageOps.fit(im, (AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            im.save(out, "WEBP", quality=85, method=6)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Use a JPEG, PNG or WebP photo") from None


@router.put("/avatar")
def upload_avatar(file: UploadFile, user: CurrentUser, db: Db) -> dict[str, int]:
    """Set the profile photo. Returns its new version, which the photo's URL carries."""
    content = file.file.read(AVATAR_MAX_BYTES + 1)
    if len(content) > AVATAR_MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Use a photo under 2 MB")
    image = _avatar_image(content)
    row = db.execute(
        "INSERT INTO user_avatars (user_id, image, content_type) VALUES (%s, %s, 'image/webp') "
        "ON CONFLICT (user_id) DO UPDATE SET image = EXCLUDED.image, content_type = EXCLUDED.content_type, updated_at = now() "
        "RETURNING (extract(epoch FROM updated_at) * 1000)::bigint AS avatar",
        (user["id"], image),
    ).fetchone()
    return {"avatar": row["avatar"]}


@router.delete("/avatar", status_code=status.HTTP_204_NO_CONTENT)
def remove_avatar(user: CurrentUser, db: Db) -> None:
    """Remove the profile photo: the initials show again."""
    db.execute("DELETE FROM user_avatars WHERE user_id = %s", (user["id"],))


@photos.get("/{user_id}/avatar")
def avatar(user_id: int, request: Request, user: CurrentUser, db: Db) -> Response:
    """A user's profile photo, for themselves or an admin. Its URL carries the version (?v=), so the browser can
    keep it for good; a new photo gets a new URL."""
    if user["id"] != user_id and user["role"] != "admin":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No photo")
    row = db.execute(
        "SELECT image, content_type, (extract(epoch FROM updated_at) * 1000)::bigint AS version FROM user_avatars WHERE user_id = %s", (user_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No photo")
    etag = f'"{row["version"]}"'
    headers = {"Cache-Control": "private, max-age=31536000, immutable", "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(content=bytes(row["image"]), media_type=row["content_type"], headers=headers)
