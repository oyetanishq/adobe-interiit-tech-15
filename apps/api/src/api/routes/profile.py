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

from api import capacity, circles, engine, reset, tools
from api.hours import week_problem
from api.roadmap.daycap import PAUSE_MAX
from api.db import Db
from api.engine import kb
from api.profiles import load_profile
from api.roadmap.replan import replan
from api.routes.dashboard import _save_state, _state
from api.routes.plan import ProposalIn, apply_preview, option_view
from api.schemas import StudentProfile
from api.security import CurrentStudent, CurrentUser, current_session_id, password_hash, revoke_user_sessions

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
    if problem := week_problem(minutes):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    before = list(engine.settings_row(db, uid)["weekday_minutes"])
    if minutes == before:
        raise HTTPException(status.HTTP_409_CONFLICT, "These are already your times")
    return _week_proposal(db, uid, minutes, before, "Changed the time for each day")


def _week_proposal(db: Any, uid: int, minutes: list[int], before: list[int], label: str, more: dict[str, Any] | None = None) -> dict[str, Any]:
    """Store a new week as a proposal (re-planned from tomorrow, keeping all the work). Nothing changes until it is
    accepted with POST /profile/week."""
    out = _settings_proposal(db, uid, "week", {"weekday_minutes": minutes}, {"weekday_minutes": before}, label, "With these times", more)
    return {**out, "weekday_minutes": minutes}


def _settings_proposal(db: Any, uid: int, tool: str, overrides: dict[str, Any], before: dict[str, Any], label: str, with_what: str,
                       more: dict[str, Any] | None = None) -> dict[str, Any]:
    """A settings change stored as a proposal: the roadmap re-planned from tomorrow with the new settings, keeping
    all the work (today stays as it is). Nothing changes until it is accepted; undo puts `before` back."""
    cur = engine.current_plan(db, uid)
    if cur is None:
        if engine.settings_row(db, uid).get("guidance_goal"):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No roadmap yet: these settings pace a roadmap, and you have only a guided goal. Add a tracked goal to use them.")
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No roadmap yet")
    tomorrow = engine.today_for(db, uid) + timedelta(days=1)
    shift = replan(kb(), engine.engine_profile(db, uid, overrides), engine.events(db, uid), tomorrow, cur["plan"])["shift"]
    tools.supersede(db, uid, [tool])
    extra = {**overrides, "settings_before": before, "finish_date": shift["finish_date"], **(more or {})}
    stored = tools.store_proposal(db, uid, cur, {"tool": tool, "args": overrides, "overrides": overrides}, label, shift["plan"], extra)
    message = None
    if stored["status"] != "pending":
        if not shift["offered"]:
            hours = round(shift["plan"]["summary"]["shortfall_minutes"] / 60, 1)
            when = date.fromisoformat(str(shift["plan"]["hard_date"])).strftime("%-d %b %Y")
            message = f"{with_what} your goal no longer fits before {when}: it needs {hours} more hours. Add some time, or ask My Buddy about moving the target date."
        else:
            message = stored["note"]
    return engine.to_json({
        **option_view(stored),
        "message": message,
        "previous_finish": cur["plan"]["summary"].get("finish_date"),
        "finish_date": shift["finish_date"],
        "changes_total": stored["changes_total"],
    })


class ExamPauseIn(BaseModel):
    on: bool
    before: int = Field(ge=0, le=PAUSE_MAX["before"])  # days before an exam with no roadmap tasks
    rest: int = Field(ge=0, le=PAUSE_MAX["rest"])  # days after it with no study at all
    ramp: int = Field(ge=0, le=PAUSE_MAX["ramp"])  # days to come back to full time


@router.post("/profile/exam-pause/preview")
def exam_pause_preview(body: ExamPauseIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """New exam-pause settings (docs/roadmap/exam-pause.md), as a preview like a change of daily times: the roadmap
    re-planned from tomorrow, applied only with POST /profile/exam-pause."""
    uid = user["id"]
    new = body.model_dump()
    old = dict(engine.settings_row(db, uid)["exam_pause"])
    if new == old:
        raise HTTPException(status.HTTP_409_CONFLICT, "These are already your settings")
    label = "Paused roadmap tasks around exams" if new["on"] else "Roadmap tasks go on through exams"
    out = _settings_proposal(db, uid, "exam_pause", {"exam_pause": new}, {"exam_pause": old}, label, "With these settings")
    return {**out, "exam_pause": new}


@router.post("/profile/exam-pause")
def change_exam_pause(body: ProposalIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Apply the previewed exam-pause settings and roadmap. Undo restores both."""
    uid = user["id"]
    applied = apply_preview(db, uid, body.proposal_id, {"exam_pause"})
    extra = applied["preview"]["extra"]
    finish = extra["finish_date"]
    summary = "Paused roadmap tasks around exams" if extra["exam_pause"]["on"] else "Roadmap tasks go on through exams"
    record = _adjustment(db, uid, applied, summary + (f" · finish on {date.fromisoformat(finish).strftime('%-d %b')}" if finish else "") + ".")
    return engine.to_json({**record, "exam_pause": extra["exam_pause"], "previous_finish": applied["preview"]["before"].get("finish_date"), "finish_date": finish})


def _adjustment(db: Any, uid: int, applied: dict[str, Any], summary: str) -> dict[str, Any]:
    """Record an applied settings change in the dashboard's adjustments, so it can be undone."""
    extra = applied["preview"]["extra"]
    record = {
        "id": secrets.token_hex(6),
        "kind": "move",
        "summary": summary,
        "at": engine.engine_now(db, uid),
        "from_version": applied["base_version"],
        "to_version": applied["version"],
        "settings_before": extra["settings_before"],
        "changes": [{"title": ch["title"], "change": ch["change"], "reason": ch["reason"]} for ch in applied["preview"]["plan"].get("changes", [])[:12]],
    }
    data = _state(db, uid)
    data["adjustments"].append(record)
    _save_state(db, uid, data)
    return record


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
    summary = ("Sized your week to the time you've been finding" if extra.get("capacity") else "Changed your time for each day") + (f" · finish on {date.fromisoformat(finish).strftime('%-d %b')}" if finish else "") + "."
    record = _adjustment(db, uid, applied, summary)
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


RESET_PHRASE = "delete my profile"


class ResetIn(BaseModel):
    phrase: str
    password: str


@router.post("/reset", status_code=status.HTTP_204_NO_CONTENT)
def reset_profile(body: ResetIn, user: CurrentStudent, db: Db, request: Request) -> None:
    """Delete profile (Danger zone): back to before onboarding, keeping the login and the academic record
    (api/reset.py). Needs the phrase and the password; other sessions are logged out, this one goes to onboarding."""
    if body.phrase.strip().lower() != RESET_PHRASE:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Type “{RESET_PHRASE}” to confirm.")
    row = db.execute("SELECT password_hash FROM users WHERE id = %s", (user["id"],)).fetchone()
    if row is None or not password_hash.verify(body.password, row["password_hash"]):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Your password is wrong.")
    for circle_id in reset.reset_profile(db, user["id"]):
        circles.publish(circle_id, {"type": "members"})  # tell the circle a member left
    revoke_user_sessions(user["id"], keep=current_session_id(request))
