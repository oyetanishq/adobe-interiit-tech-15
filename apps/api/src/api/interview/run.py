"""Running an interview (docs/assessment/ai-interviewer.md, section 4): sessions and turns, kept in Postgres.

    start ─► (review what was read ─► confirm) ─► open turn ─► answer ─► mark ─► follow-up? ─► … ─► finish ─► report

- The plan is decided by code when the interview starts (plan.py) and saved as its turns; only follow-ups add to a
  turn, and code picks them: the first check the answer missed, in the guide's order, that has a follow-up written for
  it. At most one per question.
- Interview items are marked once by the guided marker (they never touch mastery). Bank written answers are marked
  twice and saved as ordinary attempts, as a timed set's are, so they count toward mastery under the usual rules.
  MCQs are marked against their key. A hands-on task is done on its own page; what was submitted after the turn
  opened is its answer, graded by the grader.
- Nothing the model writes is a score: llm.score_checks counts the checks whose quotes are really in the answer.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from psycopg.types.json import Jsonb

from api import answers, bank, engine, llm
from api.config import get_settings
from api.engine import Conn, kb
from api.interview import hints, items, parse, plan, report

MODES = ("resume", "hr", "jd", "opportunity", "dsa")
GRACE_S = 60  # a timed problem: a submission sent as its time ran out still counts
BANK_ROUND_LABELS = {"rapid": "Rapid-fire", "dsa": "Coding"}  # a bank question's round, as the room shows it
# What the marker reads with a follow-up answer: the first answer as context only, so its quotes come from the follow-up
FOLLOW_UP_CONTEXT = (
    "\n\nTHE STUDENT'S FIRST ANSWER (context only, so you know what they are talking about; quote only from their answer to the "
    "follow-up, the STUDENT ANSWER below):\n<<<\n{first}\n>>>\n\nFOLLOW-UP QUESTION: {question}"
)
EXPLAIN_REFERENCE = "\n\nREFERENCE SOLUTION (shown to the marker only; the student did not see it):\n{ref}\n\nTHE STUDENT'S SUBMITTED CODE:\n{code}"


class InterviewError(ValueError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- what the planner reads about the student


def context(db: Conn, uid: int, track: str, seed: str) -> plan.Context:
    asked_rows = db.execute(
        "SELECT t.ref, t.spec FROM interview_turns t JOIN interview_sessions s ON s.id = t.session_id "
        "WHERE s.user_id = %s AND t.kind = 'item' AND t.status IN ('answered', 'skipped')",
        (uid,),
    ).fetchall()
    practised: dict[str, int] = {}
    for r in asked_rows:
        if c := (r["spec"] or {}).get("competency"):
            practised[c] = practised.get(c, 0) + 1
    estimates: dict[str, float] = {}
    try:
        from api.mastery import student_state

        estimates = {tid: ts.estimate for tid, ts in student_state(db, uid).topics.items() if ts.answers}
    except (LookupError, KeyError, ValueError):
        pass  # no goal yet: every topic is unknown, asked at a typical placement level
    return plan.Context(
        track=track, seed=seed, met=answers.met(db, uid), asked={r["ref"] for r in asked_rows}, practised=practised, estimates=estimates, grader=bool(get_settings().grader_url)
    )


def _opportunities() -> dict[str, dict[str, Any]]:
    from api.routes.opportunities import _catalogue

    return {o["id"]: o for o in _catalogue().get("opportunities", [])}


def _seed(db: Conn, uid: int, mode: str) -> str:
    n = db.execute("SELECT count(*) AS n FROM interview_sessions WHERE user_id = %s AND mode = %s", (uid, mode)).fetchone()["n"]
    return f"{uid}:{mode}:{n}"


# ---------------------------------------------------------------- starting


def start(
    db: Conn, uid: int, mode: str, *, track: str | None = None, opportunity_id: str | None = None, text: str | None = None,
    file: tuple[str, bytes] | None = None, skills: list[str] | None = None, title: str | None = None, dsa: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A new interview. HR, opportunity and DSA interviews start at once; a resume or JD is read first and shown to
    the student to check (status 'review'). A DSA round's choices (`dsa`: topics, level, count, minutes, explain) are
    kept in the session's `parse`, as what the plan is made from."""
    if mode not in MODES:
        raise InterviewError("Unknown kind of interview")
    if track is not None and track not in items.TRACKS:
        raise InterviewError("Unknown track")
    seed = _seed(db, uid, mode)
    opp = None
    reading = None
    options = None
    name = None
    raw_text = None
    if mode == "dsa":
        if not get_settings().grader_url:
            raise InterviewError("The DSA round needs the code grader, and it isn't running")
        try:
            options = plan.dsa_options(dsa or {})
        except ValueError as exc:
            raise InterviewError(str(exc)) from None
        options["explain"] = options["explain"] and llm.enabled()  # an explanation can't be marked without the model
        track = "sde"
    elif mode == "hr":
        if not track:
            raise InterviewError("Choose a track")
    elif mode == "opportunity":
        opp = _opportunities().get(opportunity_id or "")
        if opp is None:
            raise InterviewError("Unknown opportunity")
        track = plan.opportunity_track(opp)
    else:
        if file is not None:
            name, data = file
            raw_text = parse.pdf_text(data) if name.lower().endswith(".pdf") or data[:4] == b"%PDF" else data.decode("utf-8", "replace")
        elif text:
            raw_text = text
        if raw_text:
            raw_text = parse.clean_input(raw_text)
            if not llm.enabled():
                raise InterviewError("Reading a resume or JD needs the model, and it isn't configured. Pick the role's skills instead.")
            reading = parse.read_resume(raw_text) if mode == "resume" else parse.read_jd(raw_text)
        elif mode == "jd" and skills:
            reading = parse.manual_jd(skills, title)
        else:
            raise InterviewError("Upload or paste your resume" if mode == "resume" else "Paste the job description, or pick the role's skills")
        track = track or reading["track"]
    with db.transaction():  # a plan that can't be made leaves no interview behind
        row = db.execute(
            "INSERT INTO interview_sessions (user_id, mode, track, opportunity_id, input_name, input_text, parse, seed, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (uid, mode, track, opportunity_id if opp else None, name, raw_text, Jsonb(reading or options) if reading or options else None, seed, "review" if reading else "running"),
        ).fetchone()
        sid = int(row["id"])
        if reading is None:
            _plan(db, uid, sid)
    return view(db, uid, sid)


def confirm(db: Conn, uid: int, sid: int, remove: list[str], track: str | None = None) -> dict[str, Any]:
    """The student has checked what was read: take out what they removed, then plan and start."""
    s = _session(db, uid, sid)
    if s["status"] != "review":
        raise InterviewError("This interview has already started")
    if track is not None and track not in items.TRACKS:
        raise InterviewError("Unknown track")
    kept = parse.remove(s["parse"], remove)
    if s["mode"] == "jd" and not kept["must"]:
        raise InterviewError("Keep at least one skill the role needs")
    with db.transaction():
        db.execute("UPDATE interview_sessions SET parse = %s, track = COALESCE(%s, track), status = 'running' WHERE id = %s", (Jsonb(kept), track, sid))
        _plan(db, uid, sid)
    return view(db, uid, sid)


def _plan(db: Conn, uid: int, sid: int) -> None:
    s = _session(db, uid, sid)
    opp = _opportunities().get(s["opportunity_id"] or "") if s["opportunity_id"] else None
    turns = plan.build(s["mode"], context(db, uid, s["track"], s["seed"]), s["parse"], opp)
    if not turns:
        raise InterviewError("There are no questions for this interview yet")
    with db.transaction():
        for t in turns:
            db.execute(
                "INSERT INTO interview_turns (session_id, position, kind, ref, spec) VALUES (%s, %s, %s, %s, %s)",
                (sid, t["position"], t["kind"], t["ref"], Jsonb(t)),
            )
        db.execute("UPDATE interview_sessions SET plan = %s, started_at = now(), position = 0 WHERE id = %s", (Jsonb(turns), sid))


# ---------------------------------------------------------------- reading the state


def _session(db: Conn, uid: int, sid: int) -> dict[str, Any]:
    s = db.execute("SELECT * FROM interview_sessions WHERE id = %s AND user_id = %s", (sid, uid)).fetchone()
    if s is None:
        raise LookupError("No such interview")
    return s


def _turns(db: Conn, sid: int) -> list[dict[str, Any]]:
    return db.execute("SELECT * FROM interview_turns WHERE session_id = %s ORDER BY position", (sid,)).fetchall()


def _turn(db: Conn, sid: int, pos: int) -> dict[str, Any]:
    t = db.execute("SELECT * FROM interview_turns WHERE session_id = %s AND position = %s", (sid, pos)).fetchone()
    if t is None:
        raise LookupError("No such question")
    return t


def _asked(t: dict[str, Any]) -> dict[str, Any]:
    """What a turn shows and how it is marked, from its spec: the item with its slots filled, or the bank question."""
    spec = t["spec"]
    if t["kind"] == "item":
        it = items.get(t["ref"])
        if it is None:
            raise InterviewError("This question was removed from the seed")
        f = items.filled(it, spec.get("slots"))
        return {
            "title": items.fill(it.title, spec.get("slots") or {}),
            "round": it.round,
            "round_label": items.ROUNDS[it.round],
            "statement_md": f["statement_md"],
            "guide": f["marking"],
            "follow_ups": f["follow_ups"],
            "competency": it.competency,
        }
    q = bank.get(t["ref"])
    if q is None:
        raise InterviewError("This question is no longer in the bank")
    return {"title": q.title, "round": spec.get("round"), "round_label": BANK_ROUND_LABELS.get(spec.get("round") or "", "Technical"), "statement_md": bank.statement(q), "guide": q.marking, "follow_ups": {}, "question": q}


def _shown(db: Conn, t: dict[str, Any], sid: int) -> dict[str, Any]:
    """What the student sees of a turn: never a guide, an answer key or a follow-up not yet asked. "Explain your
    solution" shows the student's own best submission, to talk through."""
    a = _asked(t)
    spec = t["spec"]
    out: dict[str, Any] = {
        "title": a["title"], "round": a["round"], "round_label": a["round_label"], "statement_md": a["statement_md"],
        "lead_in": spec.get("lead_in"), "time_s": spec.get("time_s"), "kind": t["kind"],
    }
    if t["kind"] == "mcq":
        out["options"] = a["question"].options
    if t["kind"] == "practical":
        q = a["question"]
        out |= {"question_id": q.id, "software": q.software, "languages": q.languages, "link": f"/practice/q/{q.id}?interview={sid}"}
        out |= {k: spec[k] for k in ("timed", "problem", "level") if spec.get(k) is not None}
    if spec.get("explains"):
        sub_ = db.execute(
            "SELECT a.answer, a.language FROM interview_turns x JOIN attempts a ON a.id = x.attempt_id WHERE x.session_id = %s AND x.ref = %s",
            (sid, spec["explains"]),
        ).fetchone()
        out |= {"explains": spec["explains"], "code": sub_["answer"] if sub_ else None, "language": sub_["language"] if sub_ else None}
    return out


def _public_turn(t: dict[str, Any]) -> dict[str, Any]:
    spec = t["spec"]
    return {"position": t["position"], "kind": t["kind"], "round": spec.get("round"), "status": t["status"], "title": (t["shown"] or {}).get("title")}


def view(db: Conn, uid: int, sid: int) -> dict[str, Any]:
    """The interview as it stands. The current question is opened here (its clock starts) and what it shows is kept."""
    s = _session(db, uid, sid)
    out: dict[str, Any] = {
        "id": s["id"], "mode": s["mode"], "track": s["track"], "track_label": items.TRACKS.get(s["track"] or "", ""), "status": s["status"],
        "opportunity_id": s["opportunity_id"], "input_name": s["input_name"], "created_at": s["created_at"],
        "parse": s["parse"] if s["status"] == "review" else None,
    }
    if s["mode"] == "dsa" and s["parse"]:
        o = s["parse"]
        out["options"] = {**{k: o.get(k) for k in ("topics", "level", "count", "minutes", "explain")}, "topic_names": [kb().topics[x].name for x in o.get("topics") or [] if x in kb().topics]}
    if s["opportunity_id"]:
        o = _opportunities().get(s["opportunity_id"]) or {}
        out["opportunity"] = {"id": o.get("id"), "name": o.get("name"), "type": o.get("type"), "format": items.FORMATS[items.opportunity_format(o.get("type", ""))]}
    if s["status"] == "review":
        out["skills"] = {sid_: kb().skills[sid_] for sid_ in parse.skill_ids(s["parse"]) if sid_ in kb().skills}
        return out
    turns = _turns(db, sid)
    if s["status"] == "running" and s["position"] < len(turns):
        cur = turns[s["position"]]
        if cur["status"] == "waiting":
            shown = _shown(db, cur, sid)
            db.execute("UPDATE interview_turns SET status = 'open', opened_at = now(), shown = %s WHERE id = %s", (Jsonb(shown), cur["id"]))
            turns = _turns(db, sid)
            cur = turns[s["position"]]
        out["current"] = {**_public_turn(cur), "shown": cur["shown"], "follow_up": cur["follow_up"] if cur["status"] == "follow_up" else None, "opened_at": cur["opened_at"]}
        if cur["kind"] == "practical":
            out["current"]["hints"] = [{"n": h["n"], "text": h["text"], "cost": h["cost"]} for h in cur["hints"] or []]
            out["current"]["hint_costs"] = list(hints.COSTS)
    out["position"] = s["position"]
    out["total"] = len(turns)
    out["turns"] = [_public_turn(t) for t in turns]
    out["llm"] = llm.enabled()
    if s["status"] == "finished":
        out["result"] = s["result"]
    return engine.to_json(out)


# ---------------------------------------------------------------- answering


def _current(db: Conn, uid: int, sid: int, pos: int, kinds: set[str], statuses: set[str] = frozenset({"open"})) -> tuple[dict[str, Any], dict[str, Any]]:
    s = _session(db, uid, sid)
    if s["status"] != "running":
        raise InterviewError("This interview isn't running")
    if pos != s["position"]:
        raise InterviewError("That isn't the current question")
    t = _turn(db, sid, pos)
    if t["status"] not in statuses:
        raise InterviewError("This question is already answered" if t["status"] in ("answered", "skipped") else "Open the question first")
    if t["kind"] not in kinds:
        raise InterviewError("This question is answered another way")
    return s, t


NOTHING_TO_EXPLAIN = "Nothing was submitted for the problem, so there was no solution to walk through"


def _advance(db: Conn, uid: int, s: dict[str, Any], unexplained: str | None = None) -> None:
    """On to the next turn. `unexplained`: a task left with nothing submitted, so "explain your solution" to it, if it
    comes next, isn't asked (left out of the score, with the reason kept)."""
    total = db.execute("SELECT count(*) AS n FROM interview_turns WHERE session_id = %s", (s["id"],)).fetchone()["n"]
    nxt = s["position"] + 1
    if unexplained and nxt < total:
        t = db.execute("SELECT id, spec FROM interview_turns WHERE session_id = %s AND position = %s", (s["id"], nxt)).fetchone()
        if t and t["spec"].get("explains") == unexplained:
            db.execute("UPDATE interview_turns SET status = 'not_asked', marking = %s WHERE id = %s", (Jsonb({"not_asked": NOTHING_TO_EXPLAIN}), t["id"]))
            nxt += 1
    db.execute("UPDATE interview_sessions SET position = %s WHERE id = %s", (nxt, s["id"]))
    if nxt >= total:
        finish(db, uid, s["id"])


def _marker_statement(db: Conn, t: dict[str, Any], a: dict[str, Any]) -> str:
    """The task as the marker reads it. For "explain your solution", the reference solution and the student's own
    submitted code are added, so the marker can tell whether the explanation matches a correct approach."""
    statement = a["statement_md"]
    explains = t["spec"].get("explains")
    if not explains:
        return statement
    q = bank.get(explains)
    code = db.execute(
        "SELECT a.answer FROM interview_turns x JOIN attempts a ON a.id = x.attempt_id WHERE x.session_id = %s AND x.ref = %s",
        (t["session_id"], explains),
    ).fetchone()
    return statement + EXPLAIN_REFERENCE.format(ref=(q.editorial_md or q.statement_md if q else "")[:4000], code=((code or {}).get("answer") or "(none submitted)")[:4000])


def _signals(sig: dict[str, Any] | None) -> dict[str, Any] | None:
    keep = {k: float(v) for k, v in (sig or {}).items() if k in ("paste_share", "cps", "first_input_ms", "spoken_share") and isinstance(v, (int, float))}
    return keep or None


def pick_follow_up(marking: dict[str, Any], follow_ups: dict[str, str]) -> str | None:
    """The follow-up to ask, chosen by code: for the first check the answer missed, in the guide's order, that has
    one written for it; failing that, the first it made only partly. None when every check was earned whole."""
    missed = [c["id"] for c in marking.get("checks") or [] if not report.credit(c)] + [c["id"] for c in marking.get("checks") or [] if c.get("partly")]
    return next((follow_ups[c] for c in missed if c in follow_ups), None)


def answer(db: Conn, uid: int, sid: int, pos: int, text: str, signals: dict[str, Any] | None = None) -> dict[str, Any]:
    """A spoken or written answer. Marked now; a follow-up may be asked. The marks are shown in the report."""
    s, t = _current(db, uid, sid, pos, {"item", "written"})
    a = _asked(t)
    sig = _signals(signals)
    if not llm.enabled():
        raise InterviewError("Marking needs the model, and it isn't configured. Skip this question.")
    attempt_id = None
    if t["kind"] == "written":
        q = a["question"]
        marking = llm.grade_written_twice(bank.statement(q), text, q.marking)
        attempt_id = answers.save_written(db, uid, q, text, marking, engine.engine_now(db, uid), context="checkpoint", signals=sig)
        engine.add_event(db, uid, "score", {"topic_id": q.topic_id, "score": round(marking["score"], 3), "source": "interview"}, "interview")
    else:
        marking = llm.grade_written(_marker_statement(db, t, a), text, a["guide"], spoken=True)
    follow = pick_follow_up(marking, a["follow_ups"]) if t["kind"] == "item" else None
    db.execute(
        "UPDATE interview_turns SET answer = %s, marking = %s, score = %s, signals = %s, attempt_id = %s, answered_at = now(), "
        "status = %s, follow_up = %s WHERE id = %s",
        (text, Jsonb(marking), marking["score"], Jsonb(sig) if sig else None, attempt_id, "follow_up" if follow else "answered", follow, t["id"]),
    )
    if not follow:
        _advance(db, uid, s)
    return view(db, uid, sid)


def follow_up(db: Conn, uid: int, sid: int, pos: int, text: str | None) -> dict[str, Any]:
    """The answer to the follow-up, marked against the checks the first answer missed or made only partly (what it
    earns counts report.FOLLOW_UP_CREDIT). The marker reads the first answer too, so "that project" makes sense, but
    a point's quote must come from the follow-up answer. An empty answer passes: the first answer's score stands."""
    s, t = _current(db, uid, sid, pos, {"item"}, {"follow_up"})
    score = t["score"]
    marking = None
    if text and text.strip():
        a = _asked(t)
        missed = {c["id"] for c in t["marking"].get("checks") or [] if report.credit(c) < 1}
        guide = {**a["guide"], "criteria": [{**c, "checks": [ch for ch in c["checks"] if ch["id"] in missed]} for c in a["guide"]["criteria"]]}
        guide["criteria"] = [c for c in guide["criteria"] if c["checks"]]
        statement = _marker_statement(db, t, a) + FOLLOW_UP_CONTEXT.format(first=(t["answer"] or "")[:3000], question=t["follow_up"])
        marking = llm.score_checks(guide, text, llm.guided_reply(statement, guide, text, spoken=True), partial=True)
        score = report.combined(t["marking"], marking)
    db.execute(
        "UPDATE interview_turns SET follow_up_answer = %s, follow_up_marking = %s, score = %s, status = 'answered' WHERE id = %s",
        (text, Jsonb(marking) if marking else None, score, t["id"]),
    )
    _advance(db, uid, s)
    return view(db, uid, sid)


def choose(db: Conn, uid: int, sid: int, pos: int, option_id: str, response_ms: int | None = None) -> dict[str, Any]:
    """A rapid-fire MCQ: saved as an ordinary attempt (a rushed guess doesn't count, answers.py)."""
    s, t = _current(db, uid, sid, pos, {"mcq"})
    q = bank.get(t["ref"])
    assert q is not None
    graded = answers.save_mcq(db, uid, q, option_id, "checkpoint", engine.engine_now(db, uid), response_ms)
    att = db.execute("SELECT id FROM attempts WHERE user_id = %s AND question_id = %s ORDER BY id DESC LIMIT 1", (uid, q.id)).fetchone()
    db.execute(
        "UPDATE interview_turns SET answer = %s, marking = %s, score = %s, attempt_id = %s, answered_at = now(), status = 'answered', signals = %s WHERE id = %s",
        (option_id, Jsonb({**graded, "chosen": option_id}), 1.0 if graded["correct"] else 0.0, att["id"] if att else None, Jsonb({"response_ms": response_ms}) if response_ms is not None else None, t["id"]),
    )
    _advance(db, uid, s)
    return view(db, uid, sid)


def check_task(db: Conn, uid: int, sid: int, pos: int, resolve: Callable[[Conn, int, dict[str, Any]], dict[str, Any]], final: bool = False) -> dict[str, Any]:
    """Has the task been submitted since the question opened? The best graded submission is the turn's answer;
    one still being graded is waited for. `resolve` asks the grader about a pending submission.

    A timed problem (the DSA round) counts only what was submitted before its time ran out (GRACE_S after it, for one
    sent at the last moment). `final`, once that time is up: with nothing submitted, the problem scores 0."""
    s, t = _current(db, uid, sid, pos, {"practical"})
    tries = _tries(db, uid, t, resolve)
    graded = [a for a in tries if a["status"] == "graded"]
    out = view(db, uid, sid)
    if not graded:
        if any(a["status"] == "pending" for a in tries):
            return {**out, "task": {"state": "grading"}}
        deadline = _deadline(t)
        if not (final and deadline is not None and _now() >= deadline - timedelta(seconds=5)):
            return {**out, "task": {"state": "not_submitted"}}
        _mark_nothing(db, t, tries, "nothing submitted in time")  # the time is up: 0, as in a real coding round
        _advance(db, uid, s, unexplained=t["ref"])
        return {**view(db, uid, sid), "task": {"state": "graded", "score": 0.0}}
    score = _mark_best(db, t, graded, len(tries))
    _advance(db, uid, s)
    return {**view(db, uid, sid), "task": {"state": "graded", "score": score}}


def _deadline(t: dict[str, Any]) -> datetime | None:
    """When a timed problem's time runs out (None: an untimed task)."""
    return t["opened_at"] + timedelta(seconds=t["spec"]["time_s"]) if t["spec"].get("timed") else None


def _tries(db: Conn, uid: int, t: dict[str, Any], resolve: Callable[[Conn, int, dict[str, Any]], dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The task's submissions since it opened (a timed problem's: until its time ran out, and GRACE_S after for one
    sent at the last moment), a pending one asked about through `resolve` when there is one."""
    sql = "SELECT * FROM live_attempts WHERE user_id = %s AND question_id = %s AND context <> 'run' AND created_at >= %s"
    args: list[Any] = [uid, t["ref"], t["opened_at"]]
    deadline = _deadline(t)
    if deadline is not None:
        sql += " AND created_at <= %s"
        args.append(deadline + timedelta(seconds=GRACE_S))
    tries = db.execute(sql + " ORDER BY id", args).fetchall()
    return [resolve(db, uid, a) if resolve and a["status"] == "pending" else a for a in tries]


def _mark_nothing(db: Conn, t: dict[str, Any], tries: list[dict[str, Any]], why: str) -> None:
    """The task closes at 0: nothing was submitted (or graded) in its time."""
    db.execute(
        "UPDATE interview_turns SET answer = %s, marking = %s, score = 0, answered_at = now(), status = 'answered' WHERE id = %s",
        (why, Jsonb({"percentage": 0, "submits": len(tries), **({"hints": len(t["hints"])} if t["hints"] else {})}), t["id"]),
    )


def _mark_best(db: Conn, t: dict[str, Any], graded: list[dict[str, Any]], submits: int) -> float:
    """The task closes with its best graded submission, less what its hints cost; returns its score."""
    best = max(graded, key=lambda a: (a["score"] or 0.0, a["id"]))
    raw = best["score"] or 0.0
    taken = hints.penalty(len(t["hints"] or []))  # each hint asked for costs its share of the problem's score
    score = round(raw * (1 - taken), 4)
    report_ = (best["result"] or {}).get("report") or {}
    tests = ((best["result"] or {}).get("visual") or {}).get("tests") or []
    hidden = [x for x in tests if not x.get("visible")]  # as the room shows them: the samples were seen before submitting
    marking = {
        "percentage": report_.get("percentage"),
        "language": best.get("language"),
        "submits": submits,
        "best_at_s": round((best["created_at"] - t["opened_at"]).total_seconds()),
        **({"raw_score": raw, "hints": len(t["hints"]), "hint_penalty": taken} if t["hints"] else {}),
        **({"passed": sum(1 for x in hidden if x.get("verdict") == "accepted"), "tests": len(hidden)} if hidden else {}),
    }
    db.execute(
        "UPDATE interview_turns SET answer = %s, marking = %s, score = %s, attempt_id = %s, answered_at = now(), status = 'answered' WHERE id = %s",
        (f"submission #{best['id']}", Jsonb(marking), score, best["id"], t["id"]),
    )
    return score


def hint(db: Conn, uid: int, sid: int, pos: int, code: str = "", language: str | None = None) -> dict[str, Any]:
    """A hint on the open hands-on task, written by the model now (hints.write) from the problem, its reference
    solution, the hints already given and the student's code as it stands. Code decides whether one may be given
    (fewer than hints.MAX so far, and a timed problem's time not up) and what it costs (hints.COSTS, taken off the
    task's score when it is graded)."""
    s, t = _current(db, uid, sid, pos, {"practical"})
    given = t["hints"] or []
    if t["spec"].get("timed") and _now() >= t["opened_at"] + timedelta(seconds=t["spec"]["time_s"]):
        raise InterviewError("The time for this problem is up")
    if len(given) >= hints.MAX:
        raise InterviewError(f"That's all {hints.MAX} hints for this problem")
    if not llm.enabled():
        raise InterviewError("Hints are written by the language model, which isn't configured")
    q = bank.get(t["ref"])
    if q is None:
        raise LookupError("No such task")
    n = len(given) + 1
    text, written = hints.write(n, bank.statement(q), q.editorial_md or "", [h["text"] for h in given], code, language)
    h = {"n": n, "text": text, "cost": hints.COSTS[n - 1], "at_s": round((_now() - t["opened_at"]).total_seconds()), "written": written}
    # only if no other hint was added meanwhile (two asked at once): the count stays at most hints.MAX
    done = db.execute(
        "UPDATE interview_turns SET hints = hints || %s WHERE id = %s AND status = 'open' AND jsonb_array_length(hints) = %s",
        (Jsonb([h]), t["id"], len(given)),
    ).rowcount
    if not done:
        raise InterviewError("A hint was just given for this problem")
    return {**view(db, uid, sid), "hint": {k: h[k] for k in ("n", "text", "cost")}}


def skip(db: Conn, uid: int, sid: int, pos: int) -> dict[str, Any]:
    """Pass on the current question: it scores 0, as an unanswered question in a real interview does."""
    s, t = _current(db, uid, sid, pos, {"item", "written", "mcq", "practical"}, {"open", "follow_up"})
    if t["status"] == "follow_up":
        return follow_up(db, uid, sid, pos, None)
    db.execute("UPDATE interview_turns SET status = 'skipped', score = 0, answered_at = now() WHERE id = %s", (t["id"],))
    _advance(db, uid, s, unexplained=t["ref"] if t["kind"] == "practical" else None)
    return view(db, uid, sid)


# ---------------------------------------------------------------- finishing


def finish(db: Conn, uid: int, sid: int, resolve: Callable[[Conn, int, dict[str, Any]], dict[str, Any]] | None = None) -> dict[str, Any]:
    """End the interview: the report is counted and kept. A hands-on task open when it ends closes as if its time ran
    out: its best submission so far counts (one still being graded is asked about through `resolve`), or it scores
    0. Questions not reached are left out of the score, except a DSA round's problems (report.build)."""
    s = _session(db, uid, sid)
    if s["status"] == "finished":
        return view(db, uid, sid)
    if s["status"] == "review":
        raise InterviewError("This interview hasn't started")
    for t in db.execute("SELECT * FROM interview_turns WHERE session_id = %s AND kind = 'practical' AND status = 'open'", (sid,)).fetchall():
        tries = _tries(db, uid, t, resolve)
        graded = [a for a in tries if a["status"] == "graded"]
        if graded:
            _mark_best(db, t, graded, len(tries))
        else:
            _mark_nothing(db, t, tries, "nothing submitted before the interview ended")
    db.execute("UPDATE interview_turns SET status = 'not_asked' WHERE session_id = %s AND status IN ('waiting', 'open', 'follow_up') AND answer IS NULL", (sid,))
    # a follow-up left unanswered: the first answer stands
    db.execute("UPDATE interview_turns SET status = 'answered' WHERE session_id = %s AND status = 'follow_up'", (sid,))
    opp = _opportunities().get(s["opportunity_id"] or "") if s["opportunity_id"] else None
    result = report.build({**s, "opportunity": opp}, _turns(db, sid))
    with db.transaction():
        db.execute("UPDATE interview_sessions SET status = 'finished', finished_at = now(), result = %s WHERE id = %s", (Jsonb(json.loads(json.dumps(engine.to_json(result)))), sid))
        db.execute("DELETE FROM interview_claims WHERE session_id = %s", (sid,))
        for c in result["claims"]:
            db.execute("INSERT INTO interview_claims (session_id, quote, skill_id, position, verdict) VALUES (%s, %s, %s, %s, %s)", (sid, c["quote"], c["skill_id"], c["position"], c["verdict"]))
    return view(db, uid, sid)


def history(db: Conn, uid: int) -> list[dict[str, Any]]:
    rows = db.execute(
        "SELECT id, mode, track, opportunity_id, status, created_at, finished_at, result->'score' AS score, result->'signal' AS signal, "
        "(SELECT count(*) FROM interview_turns t WHERE t.session_id = s.id) AS total FROM interview_sessions s WHERE user_id = %s ORDER BY id DESC LIMIT 30",
        (uid,),
    ).fetchall()
    opps = _opportunities()
    return engine.to_json([{**r, "track_label": items.TRACKS.get(r["track"] or "", ""), "opportunity": (opps.get(r["opportunity_id"] or "") or {}).get("name")} for r in rows])


def delete(db: Conn, uid: int, sid: int) -> None:
    _session(db, uid, sid)
    db.execute("DELETE FROM interview_sessions WHERE id = %s AND user_id = %s", (sid, uid))
