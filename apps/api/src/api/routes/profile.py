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

from api import engine
from api.db import Db
from api.engine import kb
from api.profiles import load_profile
from api.roadmap.replan import replan
from api.routes.dashboard import _save_state, _state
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


@router.post("/profile/week")
def change_week(body: WeekIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """New time for each day: saved, and the roadmap is re-planned from tomorrow keeping all its work (today
    stays as it is). Refused, with nothing saved, if the goal would no longer fit before the target date. Undo
    (the dashboard's /adjustments/{id}/undo) restores both the old roadmap and the old times."""
    uid = user["id"]
    minutes = body.weekday_minutes
    if any(m < 0 or m > 16 * 60 for m in minutes):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Each day is between 0 and 16 hours")
    if not any(minutes):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Give at least one day some time")
    before = list(engine.settings_row(db, uid)["weekday_minutes"])
    if minutes == before:
        raise HTTPException(status.HTTP_409_CONFLICT, "These are already your times")
    cur = engine.current_plan(db, uid)
    if cur is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No roadmap yet")
    tomorrow = engine.today_for(db, uid) + timedelta(days=1)
    shift = replan(kb(), engine.engine_profile(db, uid, {"weekday_minutes": minutes}), engine.events(db, uid), tomorrow, cur["plan"])["shift"]
    if not shift["offered"]:
        hours = round(shift["plan"]["summary"]["shortfall_minutes"] / 60, 1)
        when = date.fromisoformat(str(shift["plan"]["hard_date"])).strftime("%-d %b %Y")
        raise HTTPException(status.HTTP_409_CONFLICT, f"With these times your goal no longer fits before {when}: it needs {hours} more hours. Add some time, or ask My Buddy about moving the target date.")
    version = engine.save_plan(db, uid, shift["plan"], "Changed the time for each day")
    engine.update_settings(db, uid, weekday_minutes=minutes)
    finish = shift["finish_date"]
    record = {
        "id": secrets.token_hex(6),
        "kind": "move",
        "summary": "Changed your time for each day" + (f" · finish on {date.fromisoformat(finish).strftime('%-d %b')}" if finish else "") + ".",
        "at": engine.engine_now(db, uid),
        "from_version": cur["version"],
        "to_version": version,
        "settings_before": {"weekday_minutes": before},
        "changes": [{"title": ch["title"], "change": ch["change"], "reason": ch["reason"]} for ch in shift["plan"].get("changes", [])[:12]],
    }
    data = _state(db, uid)
    data["adjustments"].append(record)
    _save_state(db, uid, data)
    return engine.to_json({**record, "weekday_minutes": minutes, "previous_finish": cur["plan"]["summary"].get("finish_date"), "finish_date": finish})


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
