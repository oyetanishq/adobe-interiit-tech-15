"""Practice: topic quizzes (MCQ, graded here), practicals (sent to the grader) and written answers (graded by
the LLM against the rubric). Every answer is saved as an attempt; api/answers.py decides which ones count as
evidence, and the roadmap reads those. A finished quiz or graded submission also leaves one `score` row for
the history pages."""

from __future__ import annotations

import json
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Response, UploadFile, status
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from api import answers, bank, engine, grader, library, llm, question_levels, stories
from api.db import Db, redis_client
from api.engine import kb
from api.mastery import STATE_LABEL, required_levels, student_state
from api.roadmap.state import clamp_minutes
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me", tags=["practice"])


def names(topic_id: str, skill_id: str | None = None) -> dict[str, str]:
    """The topic's and its skill's names, and the skill's id, for the trail at the top of the practice pages."""
    t = kb().topics.get(topic_id)
    skill = t.skill_id if t else (skill_id or "")
    return {"topic_name": t.name if t else topic_id, "skill_id": skill, "skill_name": kb().skills.get(skill, skill)}

QUIZ_TTL = 24 * 3600
# "Session length" from onboarding's practice settings sets how many questions a quiz asks
QUIZ_LENGTH = {"5–10 min": 3, "15–30 min": 5, "30+ min": 10}


def _score_event(db: Db, uid: int, topic_id: str, score: float, source: str, spent_minutes: int | None = None) -> None:
    """One row per sitting, for the topic's history and the streak. Mastery reads the answers, not this.
    `spent_minutes`: the sitting's measured active minutes (its answer times), for observed capacity (B7)."""
    payload: dict[str, Any] = {"topic_id": topic_id, "score": round(score, 3), "source": source}
    if spent_minutes is not None:
        payload["spent_minutes"] = spent_minutes
    engine.add_event(db, uid, "score", payload, source)


def _attempted(db: Db, uid: int) -> dict[str, dict[str, Any]]:
    rows = db.execute(
        "SELECT DISTINCT ON (question_id) question_id, correct, score, status FROM live_attempts WHERE user_id = %s AND context <> 'run' "
        "ORDER BY question_id, id DESC",
        (uid,),
    ).fetchall()
    return {r["question_id"]: r for r in rows}


@router.get("/practice/topics")
def topics(user: CurrentStudent, db: Db) -> list[dict[str, Any]]:
    """Goal topics that have practice in the bank, in skill and topic order."""
    variant = engine.settings_row(db, user["id"])["goal_variant_id"]
    req = required_levels(variant) if variant else {}
    counts = bank.counts_by_topic()
    out = []
    for t in sorted(kb().topics.values(), key=lambda t: (t.skill_id, t.order)):
        if t.topic_id in counts:
            out.append({"topic_id": t.topic_id, "name": t.name, "skill_id": t.skill_id, "skill": kb().skills.get(t.skill_id), "in_goal": t.topic_id in req, "counts": counts[t.topic_id]})
    return out


@router.get("/practice/topics/{topic_id}")
def topic(topic_id: str, user: CurrentStudent, db: Db) -> dict[str, Any]:
    if topic_id not in kb().topics:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown topic")
    done = _attempted(db, user["id"])
    t = kb().topics[topic_id]
    items = []
    for q in bank.topic_questions(topic_id):
        if q.kind == "mcq":
            continue  # MCQs are served as quizzes
        a = done.get(q.id)
        items.append({"id": q.id, "kind": q.kind, "software": q.software, "languages": q.languages, "title": q.title, "difficulty": q.difficulty, "last": a and {"score": a["score"], "status": a["status"]}, "story": bank.public_story(q)})
    return {
        "topic_id": topic_id,
        "name": t.name,
        "skill_id": t.skill_id,
        "skill": kb().skills.get(t.skill_id),
        "mcq_count": len(bank.topic_questions(topic_id, "mcq")),
        "items": items,
    }


# ---------------------------------------------------------------- the Practice page: every question


Many = Annotated[list[str], Query()]


@router.get("/practice/library")
def practice_library(
    user: CurrentStudent,
    db: Db,
    q: Annotated[str, Query(max_length=200)] = "",
    scope: Literal["goal", "all"] = "goal",
    kind: Many = [],  # noqa: B006 - FastAPI copies a list default per request
    software: Many = [],  # noqa: B006
    language: Many = [],  # noqa: B006
    level: Annotated[list[int], Query()] = [],  # noqa: B006
    mine: Many = [],  # noqa: B006
    skill: Many = [],  # noqa: B006
    topic: Many = [],  # noqa: B006
    sort: Literal["course", "recent"] = "course",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=library.MAX_LIMIT)] = library.LIMIT,
) -> dict[str, Any]:
    """Every question in the bank, searched and filtered (docs/assessment/practice-library.md, section 4.1). "My goal" keeps the
    goal's topics; a student with no goal yet sees all. Each facet's counts apply every filter but its own."""
    uid = user["id"]
    variant = engine.settings_row(db, uid)["goal_variant_id"]
    goal = frozenset(required_levels(variant)) if variant else None
    applied = scope if goal is not None else "all"
    filters = library.Filters(
        q=q,
        goal=goal if applied == "goal" else None,
        kind=frozenset(kind),
        software=frozenset(software),
        language=frozenset(language),
        level=frozenset(level),
        mine=frozenset(mine),
        skill=frozenset(skill),
        topic=frozenset(topic),
    )
    done = library.mine(db, uid)
    rows = library.index()
    hits, counts = library.search(rows, filters, done)
    # the same counts over every topic, before scope, search and filters: the most each choice can ever show, so the
    # page gives each count a slot that wide and no filter button moves while the counts change
    _, most = library.search(rows, library.Filters(), done)
    if sort == "recent":
        hits = library.recent(hits, done)
    page = hits[offset : offset + limit]
    sealed = library.sealed(db, uid) if any(r.kind == "mcq" and r.id in done for r in page) else set()

    def action(r: library.Row) -> str:
        """What the row's button does: open the item, review a met MCQ, wait for a check to end, or nothing yet."""
        if r.kind != "mcq":
            return "open"
        if r.id not in done:
            return "check"
        return "sealed" if r.id in sealed else "review"

    # each topic on the page: where it stands and how many of its quiz questions are new (its header)
    state = student_state(db, uid) if page else None
    today = engine.today_for(db, uid)
    topics: dict[str, dict[str, Any]] = {}
    for tid in dict.fromkeys(r.topic_id for r in page):
        ts = state.topics.get(tid) if state else None
        now = "refresh" if ts is not None and ts.needs_refresh(today) else state.status(tid) if state else "unknown"
        mcqs = bank.topic_questions(tid, "mcq")
        topics[tid] = {"state": now, "state_label": STATE_LABEL[now], "mcq": len(mcqs), "mcq_new": sum(1 for x in mcqs if x.id not in done)}

    names = {r.skill_id: r.skill_name for r in rows} | {r.topic_id: r.topic_name for r in rows}
    menu = lambda facet: sorted(  # noqa: E731
        ({"id": k, "name": names.get(k, k), "count": n} for k, n in counts[facet].items() if n or k in getattr(filters, facet)),
        key=lambda x: x["name"].lower(),
    )
    return {
        "total": len(hits),
        "offset": offset,
        "limit": limit,
        "scope": applied,
        "has_goal": goal is not None,
        "items": [{**r.public(), "in_goal": goal is not None and r.topic_id in goal, "mine": (done.get(r.id) or library.Mine()).public(), "action": action(r)} for r in page],
        "topics": topics,
        "facets": {
            **{facet: {str(k): n for k, n in counts[facet].items()} for facet in ("kind", "software", "language", "level", "mine")},
            "skill": menu("skill"),
            "topic": menu("topic"),
        },
        "most": {facet: {str(k): n for k, n in most[facet].items()} for facet in ("kind", "software", "language", "level", "mine")},
    }


# ---------------------------------------------------------------- quizzes


class QuizIn(BaseModel):
    topic_id: str
    count: int | None = Field(default=None, ge=3, le=10)  # left out: the student's session length decides
    task_id: str | None = None  # an extra task from the roadmap ("add more tests")


@router.post("/quiz")
def start_quiz(body: QuizIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    pool = bank.topic_questions(body.topic_id, "mcq")
    if not pool:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No quiz questions for this topic yet")
    done = _attempted(db, uid)
    met = answers.met(db, uid)
    style = engine.settings_row(db, uid)["practice_style"] or {}
    count = body.count or QUIZ_LENGTH.get(style.get("len", ""), 5)
    # which question levels: the module's place in its topic (a module check), or the module the student is on
    module_id = body.task_id if body.task_id and question_levels.module_band(body.task_id) else None
    levels = question_levels.module_band(module_id) if module_id else question_levels.topic_band(body.topic_id, student_state(db, uid).finished_at)
    wrong = {qid for qid, a in done.items() if not a.get("correct")}
    # new questions first (only a first attempt counts), inside the band, easiest first; then practice
    picked = question_levels.pick(pool, count, levels=levels, met=met, wrong=wrong, seed=f"{uid}:{body.topic_id}:{module_id or ''}:{count}", module_id=module_id)
    quiz_id = secrets.token_urlsafe(9)
    state = {"user_id": uid, "topic_id": body.topic_id, "task_id": body.task_id, "questions": [q.id for q in picked], "answers": {}}
    redis_client.set(f"quiz:{quiz_id}", json.dumps(state), ex=QUIZ_TTL)
    return {"quiz_id": quiz_id, "topic_id": body.topic_id, **names(body.topic_id), "questions": [bank.public(q) for q in picked], "new": sum(1 for q in picked if q.id not in met)}


class QuizAnswer(BaseModel):
    question_id: str
    option_id: str
    response_ms: int | None = Field(default=None, ge=0)


# one answer's time counts toward the sitting up to this: a longer gap is idle time, as on the activity clock
IDLE_MS = 5 * 60 * 1000


@router.post("/quiz/{quiz_id}/answer")
def quiz_answer(quiz_id: str, body: QuizAnswer, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    raw = redis_client.get(f"quiz:{quiz_id}")
    state = json.loads(raw) if raw else None
    if state is None or state["user_id"] != uid:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Quiz expired")
    if body.question_id not in state["questions"] or body.question_id in state["answers"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Not a question of this quiz, or already answered")
    q = bank.get(body.question_id)
    assert q is not None
    context = "checkpoint" if state["task_id"] else "practice"
    graded = answers.save_mcq(db, uid, q, body.option_id, context, engine.engine_now(db, uid), body.response_ms)
    state["answers"][q.id] = graded["correct"]
    if body.response_ms is not None:  # the sitting's active time: the sum of its answer times
        state["ms"] = state.get("ms", 0) + min(body.response_ms, IDLE_MS)
    finished = len(state["answers"]) == len(state["questions"])
    score = None
    topic = None
    if finished:
        score = sum(state["answers"].values()) / len(state["questions"])
        _score_event(db, uid, state["topic_id"], score, "checkpoint quiz" if state["task_id"] else "practice quiz", clamp_minutes(state.get("ms", 0) / 60000))
        if state["task_id"]:
            engine.add_event(db, uid, "finished", {"task_id": state["task_id"]}, "student")
        redis_client.delete(f"quiz:{quiz_id}")
        topic = topic_standing(db, uid, state["topic_id"])
    else:
        redis_client.set(f"quiz:{quiz_id}", json.dumps(state), ex=QUIZ_TTL)
    return {**graded, "finished": finished, "score": score, "answered": len(state["answers"]), "total": len(state["questions"]), "topic": topic}


def topic_standing(db: Db, uid: int, topic_id: str) -> dict[str, Any]:
    """Where a topic stands now, in one line: shown after a quiz, so the student sees what their answers did."""
    from api.mastery import STATE_LABEL, student_state

    st = student_state(db, uid)
    ts = st.topics.get(topic_id)
    status = "refresh" if ts is not None and ts.needs_refresh(engine.today_for(db, uid)) else st.status(topic_id)
    tasks = len(bank.topic_questions(topic_id, "practical")) + len(bank.topic_questions(topic_id, "written"))
    return {"state": status, "state_label": STATE_LABEL[status], "reason": st.why(topic_id), "task_count": tasks}


# ---------------------------------------------------------------- practicals and written answers


def _question(qid: str) -> bank.Question:
    q = bank.get(qid)
    if q is None or q.kind == "mcq":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown question")
    return q


MCQ_UNMET = "This question comes up in a check first, so your first answer can count"
MCQ_SEALED = "This question is part of a check or timed set you haven't finished: its answer shows when that ends"


def _met_mcq(db: Db, uid: int, qid: str) -> bank.Question:
    """A multiple-choice question the student may review or answer again: one they have met (answered, or seen as a
    worked example), outside a check or timed set still running. Any other MCQ is asked only in a check, where a first
    answer counts (docs/assessment/practice-library.md, section 2)."""
    q = bank.get(qid)
    if q is None or q.kind != "mcq":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown question")
    if qid not in answers.met(db, uid):
        raise HTTPException(status.HTTP_409_CONFLICT, MCQ_UNMET)
    if qid in library.sealed(db, uid):
        raise HTTPException(status.HTTP_409_CONFLICT, MCQ_SEALED)
    return q


def _mcq_review(db: Db, uid: int, q: bank.Question) -> dict[str, Any]:
    """The student's answers to an MCQ they have met, the right option and the explanation."""
    rows = db.execute("SELECT id, answer, correct, at FROM live_attempts WHERE user_id = %s AND question_id = %s AND kind = 'mcq' ORDER BY id", (uid, q.id)).fetchall()
    counted = {a["id"]: a["counted"] for a in answers.all_answers(db, uid) if a["question_id"] == q.id}
    return {
        "answers": [{"option_id": r["answer"], "correct": bool(r["correct"]), "counted": counted.get(r["id"], False), "at": r["at"]} for r in rows],
        "correct_option_id": q.answer,
        "explanation": q.explanation,
        "example": q.id in answers.examples(db, uid),
    }


@router.get("/questions/{qid}")
def question(qid: str, user: CurrentStudent, db: Db) -> dict[str, Any]:
    found = bank.get(qid)
    if found is not None and found.kind == "mcq":  # only one the student has met, to review it
        q = _met_mcq(db, user["id"], qid)
        return engine.to_json({**bank.public(q), **names(q.topic_id, q.skill_id), "grader": None, "attempts": [], "review": _mcq_review(db, user["id"], q)})
    q = _question(qid)
    out = {**bank.public(q), **names(q.topic_id, q.skill_id)}
    out["grader"] = None
    if q.kind == "practical":
        try:
            ch = grader.challenge(qid)
            same = ch.get("version") == q.version
            out["grader"] = {
                "available": same,
                **({} if same else {"reason": grader.OUT_OF_STEP}),
                "formats": ch.get("submission", {}).get("formats", []),
                "max_size_mb": ch.get("submission", {}).get("max_size_mb"),
                "rubric": ch.get("rubric", []),
                "files": [{"name": f["name"], "size": f.get("size")} for f in ch.get("files", [])],
            }
        except grader.GraderError as exc:
            out["grader"] = {"available": False, "reason": str(exc)}
    elif q.kind == "written":
        out["grader"] = {"available": llm.enabled(), "reason": None if llm.enabled() else "The LLM is not configured"}
    rows = db.execute(
        "SELECT id, status, score, created_at FROM attempts WHERE user_id = %s AND question_id = %s AND context <> 'run' ORDER BY id DESC LIMIT 5",
        (user["id"], qid),
    ).fetchall()
    out["attempts"] = engine.to_json(rows)
    if q.story and q.kind == "practical":  # a SQL story chapter: its hints revealed so far (more on request)
        out["story_hints"] = stories.hint_state(q, len(_hint_times(db, user["id"], [qid]).get(qid, [])))
    return out


class McqAgain(BaseModel):
    option_id: str
    response_ms: int | None = Field(default=None, ge=0)


@router.post("/questions/{qid}/mcq")
def answer_mcq_again(qid: str, body: McqAgain, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Answer a met MCQ again from the Practice page. It is a repeat (or a worked example), so it is saved as
    practice and never counts; the answer and explanation come back at once."""
    uid = user["id"]
    q = _met_mcq(db, uid, qid)
    if body.option_id not in {o["id"] for o in q.options}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Not an option of this question")
    graded = answers.save_mcq(db, uid, q, body.option_id, "practice", engine.engine_now(db, uid), body.response_ms)
    return {**graded, "review": engine.to_json(_mcq_review(db, uid, q))}


@router.post("/questions/{qid}/hint")
def reveal_hint(qid: str, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """A SQL story chapter's next hint, one at a time (docs/assessment/sql-game/sql-case-room.md). Before the chapter is solved
    each one lowers its case score; after, they're free."""
    q = _question(qid)
    if not q.story or q.kind != "practical":
        raise HTTPException(status.HTTP_409_CONFLICT, "This task has no hints")
    total = len(q.story.get("hints") or [])
    have = len(_hint_times(db, user["id"], [qid]).get(qid, []))
    if have < total:
        db.execute(
            "INSERT INTO story_hints (user_id, question_id, step, at) VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
            (user["id"], qid, have + 1, engine.engine_now(db, user["id"])),
        )
        have += 1
    return stories.hint_state(q, have) or {"shown": [], "total": 0}


@router.get("/questions/{qid}/files/{name}")
def question_file(qid: str, name: str, user: CurrentStudent) -> Response:
    _question(qid)
    try:
        resp = grader.file(qid, name)
    except grader.GraderError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    if resp.status_code != 200:
        raise HTTPException(resp.status_code, "File not found")
    return Response(resp.content, media_type=resp.headers.get("content-type", "application/octet-stream"), headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _upload_language(q: bank.Question, filename: str) -> str | None:
    """The language of an uploaded coding-task file, from its extension (the grader checks it again)."""
    if q.software != "code":
        return None
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    lang = {"cpp": "cpp", "cc": "cpp", "cxx": "cpp", "py": "python"}.get(ext)
    return lang if lang in q.languages else None


@router.post("/questions/{qid}/submit", status_code=status.HTTP_202_ACCEPTED)
async def submit(qid: str, file: UploadFile, user: CurrentStudent, db: Db) -> dict[str, Any]:
    q = _question(qid)
    if q.kind != "practical":
        raise HTTPException(status.HTTP_409_CONFLICT, "Not a practical")
    content = await file.read()
    language = _upload_language(q, file.filename or "")
    try:
        grader.check_version(qid, q.version)
        token = grader.submit(qid, file.filename or "submission", content, language)
    except grader.GraderError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    row = db.execute(
        "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, status, grader_token, language, at, signals) "
        "VALUES (%s, %s, 'practical', %s, 'practice', %s, 'pending', %s, %s, %s, %s) RETURNING id",
        (user["id"], qid, q.topic_id, file.filename, token, language, engine.engine_now(db, user["id"]), Jsonb({"runs": _runs(db, user["id"], qid)})),
    ).fetchone()
    return {"attempt_id": row["id"], "status": "queued"}


def _runs(db: Db, uid: int, qid: str) -> int:
    """Runs from the editor before a submit: a level-3 task passed at once with none is "unverified"."""
    return int(db.execute("SELECT count(*) AS n FROM attempts WHERE user_id = %s AND question_id = %s AND context = 'run'", (uid, qid)).fetchone()["n"])


def resolve_attempt(db: Db, uid: int, a: dict[str, Any]) -> dict[str, Any]:
    """Ask the grader about a pending submission. Once it has finished, the result is copied into the
    attempt and scored. Returns the attempt as it now stands, with `stage` while it is still pending."""
    if a["status"] != "pending" or not a["grader_token"]:
        return a
    try:
        st = grader.status(a["grader_token"])
    except grader.GraderError as exc:
        return {**a, "stage": "unreachable", "detail": str(exc)}
    stage = st.get("status")
    if stage == "completed":
        res = grader.result(a["grader_token"])
        pct = (res.get("report") or {}).get("percentage")
        score = (pct or 0) / 100
        db.execute("UPDATE attempts SET status = 'graded', score = %s, correct = %s, result = %s WHERE id = %s", (score, answers.passes("practical", score), json.dumps(res), a["id"]))
        if a["context"] != "run":  # a run from the editor is practice, not evidence
            _score_event(db, uid, a["topic_id"], score, "practical")
    elif stage == "failed":
        db.execute("UPDATE attempts SET status = 'failed', result = %s WHERE id = %s", (json.dumps(st), a["id"]))
    else:
        return {**a, "stage": stage}
    return db.execute("SELECT * FROM attempts WHERE id = %s", (a["id"],)).fetchone()


@router.get("/attempts/{attempt_id}")
def attempt(attempt_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Poll a practical. Once the grader finishes, the result is copied here and scored."""
    uid = user["id"]
    a = db.execute("SELECT * FROM attempts WHERE id = %s AND user_id = %s", (attempt_id, uid)).fetchone()
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown attempt")
    a = resolve_attempt(db, uid, a)
    if a["status"] == "pending":
        return {"id": a["id"], "status": "pending", "run": a["context"] == "run", "stage": a.get("stage"),
                **({"detail": a["detail"]} if a.get("detail") else {})}
    help_ = _story_help(db, uid, a)
    if a["context"] == "run":
        return engine.to_json({"id": a["id"], "status": a["status"], "run": True, "score": None, "result": _samples_only(a["result"]), "story_help": help_})
    out = {"id": a["id"], "status": a["status"], "run": False, "score": a["score"], "result": a["result"], "story_help": help_}
    if a["status"] == "graded":
        # a task counts at its first full submit, and again a day later up to three times (answers.practical_retry)
        mine = next((x for x in answers.all_answers(db, uid) if x["id"] == a["id"]), None)
        out |= {"counted": bool(mine and mine["counted"]), "why": answers.WHY.get((mine or {}).get("why") or "")}
    return engine.to_json(out)


@router.get("/attempts/{attempt_id}/preview")
def attempt_preview(attempt_id: int, user: CurrentStudent, db: Db) -> Response:
    """The 3D model of the student's own graded CAD submission, as STL (the grader drops it after a while: 404)."""
    a = db.execute("SELECT grader_token FROM attempts WHERE id = %s AND user_id = %s", (attempt_id, user["id"])).fetchone()
    if a is None or not a["grader_token"]:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown attempt")
    try:
        resp = grader.preview(a["grader_token"])
    except grader.GraderError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    if resp.status_code != 200:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The 3D preview is no longer available")
    return Response(resp.content, media_type="model/stl", headers={"Cache-Control": "private, max-age=3600"})


def _story_help(db: Db, uid: int, a: dict[str, Any]) -> dict[str, Any] | None:
    """A story chapter's run or submit that missed: what differs on the sample, the known mistake it matches, and
    the hints revealed so far (api/stories.py)."""
    q = bank.get(a["question_id"])
    if q is None or not q.story or not stories.missed(a):
        return None
    return stories.story_help(q, a["result"], len(_hint_times(db, uid, [q.id]).get(q.id, [])))


def _story_history(db: Db, uid: int, qids: list[str]) -> dict[str, list[dict[str, Any]]]:
    """Each story question's attempts by this student, runs included, in order (api/stories.record)."""
    rows = db.execute(
        "SELECT id, question_id, context, status, score, at FROM live_attempts WHERE user_id = %s AND question_id = ANY(%s) ORDER BY id",
        (uid, qids),
    ).fetchall()
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(r["question_id"], []).append(r)
    return out


def _hint_times(db: Db, uid: int, qids: list[str]) -> dict[str, list[Any]]:
    rows = db.execute(
        "SELECT question_id, at FROM story_hints WHERE user_id = %s AND question_id = ANY(%s) ORDER BY step", (uid, qids)
    ).fetchall()
    out: dict[str, list[Any]] = {}
    for r in rows:
        out.setdefault(r["question_id"], []).append(r["at"])
    return out


@router.get("/practice/cases")
def cases(user: CurrentStudent, db: Db) -> list[dict[str, Any]]:
    """The SQL story cases (docs/assessment/sql-game/sql-story-questions.md): chapters in order, each with this student's state."""
    qids = [q.id for qs in stories.case_questions().values() for q in qs]
    return stories.board(_story_history(db, user["id"], qids))


@router.get("/practice/cases/{case_id}")
def case_room(case_id: str, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """One case's room (docs/assessment/sql-game/sql-case-room.md): chapters, tables, and what solving them has revealed."""
    qids = [q.id for q in stories.case_questions().get(case_id, [])]
    room = stories.room(case_id, _story_history(db, user["id"], qids), _hint_times(db, user["id"], qids))
    if room is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There's no such case")
    return engine.to_json(room)


def _samples_only(result: dict[str, Any] | None) -> dict[str, Any] | None:
    """What a run shows: the compiler and the sample tests (or the sample dataset), with their data; for a
    notebook, its cells. Hidden tests and marks stay hidden."""
    if not result:
        return result
    visual = result.get("visual") or {}
    kind = visual.get("kind")
    if kind == "sql":
        shown = {"kind": kind, "engine": visual.get("engine"), "datasets": [d for d in visual.get("datasets", []) if d.get("visible")]}
    elif kind == "notebook":
        shown = {k: visual.get(k) for k in ("kind", "version", "completed", "cells")}
    else:
        tests = [t for t in visual.get("tests", []) if t.get("group") == "sample" or t.get("visible")]
        shown = {"kind": kind, "language": visual.get("language"), "compiler": visual.get("compiler"), "tests": tests}
    return {"error": result.get("error"), "visual": shown}


class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=1_000_000)  # a notebook is its .ipynb JSON
    mode: str = Field(pattern="^(run|submit)$")
    language: str | None = Field(default=None, pattern="^(cpp|python)$")  # coding tasks only


@router.post("/questions/{qid}/code", status_code=status.HTTP_202_ACCEPTED)
def submit_code(qid: str, body: CodeIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Work from the in-page editor: a program (C++ or Python), a SQL query or a notebook. `run` grades it
    but shows only the samples and is not evidence; `submit` is a full graded submission, the same as
    uploading the file."""
    q = _question(qid)
    if q.software not in bank.EDITOR:
        raise HTTPException(status.HTTP_409_CONFLICT, "This task is answered by uploading a file")
    language = None
    if q.software == "code":
        language = body.language or (q.languages[0] if q.languages else "cpp")
        if language not in q.languages:
            raise HTTPException(status.HTTP_409_CONFLICT, f"This task can't be solved in {language}")
        filename = bank.LANGUAGE_FILES[language]
    else:
        filename = bank.EDITOR_FILES[q.software]
    try:
        grader.check_version(qid, q.version)
        token = grader.submit(qid, filename, body.code.encode(), language)
    except grader.GraderError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    context = "run" if body.mode == "run" else "practice"
    signals = None if body.mode == "run" else Jsonb({"runs": _runs(db, user["id"], qid)})
    row = db.execute(
        "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, status, grader_token, language, at, signals) "
        "VALUES (%s, %s, 'practical', %s, %s, %s, 'pending', %s, %s, %s, %s) RETURNING id",
        (user["id"], qid, q.topic_id, context, body.code[:20_000], token, language, engine.engine_now(db, user["id"]), signals),
    ).fetchone()
    return {"attempt_id": row["id"], "status": "queued", "mode": body.mode, "language": language}


class WrittenIn(BaseModel):
    text: str = Field(min_length=20, max_length=6000)
    signals: dict[str, float] | None = None  # paste_share and cps, measured by the page (answers.pasted)


@router.post("/questions/{qid}/written")
def written(qid: str, body: WrittenIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    q = _question(qid)
    if q.kind != "written":
        raise HTTPException(status.HTTP_409_CONFLICT, "Not a written question")
    try:
        graded = llm.grade_written(bank.statement(q), body.text, q.marking)
    except llm.LLMDisabled as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    except Exception as exc:  # noqa: BLE001 - provider errors, timeouts, bad JSON
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Grading failed, try again: {exc.__class__.__name__}") from None
    uid = user["id"]
    at = engine.engine_now(db, uid)
    signals = {k: float(v) for k, v in (body.signals or {}).items() if k in ("paste_share", "cps")} or None
    why = answers.verdict(db, uid, q, None, None, at, signals=signals)
    answers.save_written(db, uid, q, body.text, graded, at, signals=signals)
    _score_event(db, uid, q.topic_id, graded["score"], "written answer (LLM-graded against the rubric)")
    return {**graded, "counted": why is None, "why": answers.WHY.get(why or "")}
