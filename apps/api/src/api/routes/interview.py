"""Interview Studio (api/interview, docs/assessment/ai-interviewer.md): five kinds of mock interview, marked against guides
written before any interview runs.

    GET    /api/me/interview                                  modes, tracks, opportunities, past interviews
    POST   /api/me/interview/sessions                         start one (a resume or JD is read first: status review)
    POST   /api/me/interview/sessions/{id}/confirm            after checking what was read: plan and start
    GET    /api/me/interview/sessions/{id}                    where it stands; opens the current question
    POST   /api/me/interview/sessions/{id}/turns/{n}/answer   a spoken or written answer
    POST   /api/me/interview/sessions/{id}/turns/{n}/follow-up
    POST   /api/me/interview/sessions/{id}/turns/{n}/choose   a rapid-fire MCQ
    POST   /api/me/interview/sessions/{id}/turns/{n}/task     has the hands-on task been submitted and graded?
                                                              (?final=true: a timed problem's time is up)
    POST   /api/me/interview/sessions/{id}/turns/{n}/hint     a hint on the open task: {code, language} as it stands
    POST   /api/me/interview/sessions/{id}/turns/{n}/skip
    POST   /api/me/interview/sessions/{id}/finish             end it now: the report
    DELETE /api/me/interview/sessions/{id}
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field

from api import engine, llm
from api.config import get_settings
from api.db import Db
from api.engine import kb
from api.interview import items, parse, plan, run
from api.routes.practice import resolve_attempt
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/interview", tags=["interview"])

MAX_UPLOAD = 4 * 1024 * 1024
GOAL_TRACKS = {"sde": "sde", "aiml": "aiml", "chemical": "chemical", "cbf": "finance"}


def _errors(fn, *args: Any, **kwargs: Any) -> Any:  # noqa: ANN001
    try:
        return fn(*args, **kwargs)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except parse.ReadError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except run.InterviewError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except llm.LLMDisabled as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - provider errors, timeouts, a reply that isn't JSON
        if exc.__class__.__module__.startswith(("litellm", "httpx", "openai")) or isinstance(exc, (ValueError, TimeoutError)):
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The model didn't answer, try again: {exc.__class__.__name__}") from None
        raise


@router.get("")
def catalogue(user: CurrentStudent, db: Db) -> dict[str, Any]:
    variant = (engine.settings_row(db, user["id"]) or {}).get("goal_variant_id") or ""
    opps = run._opportunities()  # noqa: SLF001
    counts = {r: len([i for i in items.every() if i.round == r]) for r in items.ROUNDS}
    return {
        "llm": llm.enabled(),
        "grader": bool(get_settings().grader_url),
        "default_track": GOAL_TRACKS.get(variant.split("_", 1)[0], "sde"),
        "tracks": [{"id": k, "name": v, "questions": len([i for i in items.every() if k in i.tracks])} for k, v in items.TRACKS.items()],
        "competencies": items.COMPETENCIES,
        "item_counts": counts,
        "opportunities": [
            {"id": o["id"], "name": o["name"], "type": o.get("type"), "domain": o.get("domain"), "format": items.FORMATS[items.opportunity_format(o.get("type", ""))],
             "required": {s: lvl for s, lvl in (o.get("required") or {}).items()}}
            for o in opps.values()
        ],
        "skills": [{"id": s, "name": n, "domain": s.split("_", 1)[0]} for s, n in kb().skills.items()],
        "dsa": plan.dsa_catalogue(),
        "history": run.history(db, user["id"]),
    }


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def start(
    user: CurrentStudent,
    db: Db,
    mode: str = Form(...),
    track: str | None = Form(None),
    opportunity_id: str | None = Form(None),
    text: str | None = Form(None),
    title: str | None = Form(None),
    skills: str | None = Form(None),  # comma-separated skill ids: a role's skills picked by hand
    file: UploadFile | None = File(None),
    # the DSA round: comma-separated topic ids (none: any), easy | medium | hard | rising, problems, minutes each
    topics: str | None = Form(None),
    level: str | None = Form(None),
    count: int | None = Form(None),
    minutes: int | None = Form(None),
    explain: bool | None = Form(None),
) -> dict[str, Any]:
    upload = None
    if file is not None and file.filename:
        data = await file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "That file is over 4 MB")
        upload = (file.filename, data)
    picked = [s for s in (skills or "").split(",") if s.strip()]
    dsa = {"topics": [x.strip() for x in (topics or "").split(",") if x.strip()], "level": level, "count": count, "minutes": minutes, "explain": explain} if mode == "dsa" else None
    return _errors(run.start, db, user["id"], mode, track=track or None, opportunity_id=opportunity_id, text=text, file=upload, skills=picked, title=title, dsa=dsa)


class ConfirmIn(BaseModel):
    remove: list[str] = Field(default_factory=list, max_length=200)
    track: str | None = None


@router.post("/sessions/{sid}/confirm")
def confirm(sid: int, body: ConfirmIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    return _errors(run.confirm, db, user["id"], sid, body.remove, body.track)


@router.get("/sessions/{sid}")
def session(sid: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    return _errors(run.view, db, user["id"], sid)


class AnswerIn(BaseModel):
    text: str = Field(min_length=1, max_length=6000)
    # how it was given, measured by the page: paste_share and cps (typing), first_input_ms, spoken_share (dictation)
    signals: dict[str, float] | None = None


@router.post("/sessions/{sid}/turns/{pos}/answer")
def answer(sid: int, pos: int, body: AnswerIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    if len(body.text.split()) < 3:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Say a little more: an answer needs at least a sentence")
    return _errors(run.answer, db, user["id"], sid, pos, body.text, body.signals)


class FollowUpIn(BaseModel):
    text: str | None = Field(default=None, max_length=4000)  # empty: pass on the follow-up


@router.post("/sessions/{sid}/turns/{pos}/follow-up")
def follow_up(sid: int, pos: int, body: FollowUpIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    return _errors(run.follow_up, db, user["id"], sid, pos, body.text)


class ChooseIn(BaseModel):
    option_id: str
    response_ms: int | None = Field(default=None, ge=0)


@router.post("/sessions/{sid}/turns/{pos}/choose")
def choose(sid: int, pos: int, body: ChooseIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    return _errors(run.choose, db, user["id"], sid, pos, body.option_id, body.response_ms)


@router.post("/sessions/{sid}/turns/{pos}/task")
def task(sid: int, pos: int, user: CurrentStudent, db: Db, final: bool = False) -> dict[str, Any]:
    return _errors(run.check_task, db, user["id"], sid, pos, resolve_attempt, final=final)


class HintIn(BaseModel):
    code: str = Field("", max_length=60000)
    language: str | None = Field(None, pattern=r"^(cpp|python|sql)$")


@router.post("/sessions/{sid}/turns/{pos}/hint")
def hint(sid: int, pos: int, body: HintIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    return _errors(run.hint, db, user["id"], sid, pos, body.code, body.language)


@router.post("/sessions/{sid}/turns/{pos}/skip")
def skip(sid: int, pos: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    return _errors(run.skip, db, user["id"], sid, pos)


@router.post("/sessions/{sid}/finish")
def finish(sid: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    return _errors(run.finish, db, user["id"], sid, resolve_attempt)


@router.delete("/sessions/{sid}", status_code=status.HTTP_204_NO_CONTENT)
def delete(sid: int, user: CurrentStudent, db: Db) -> Response:
    _errors(run.delete, db, user["id"], sid)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
