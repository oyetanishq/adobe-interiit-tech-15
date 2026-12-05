"""An interview's report (docs/assessment/ai-interviewer.md, section 6). Every number, band, verdict and note here is counted by
code from the turns; the model's only words in it are each answer's 2-3 sentences of feedback.

- A turn's score: the checks' credit / checks in the guide (a check made only "partly" earns half; one earned only
  after the follow-up earns FOLLOW_UP_CREDIT of it), 1 or 0 for an MCQ, the grader's marks for a task.
- Scores average the questions answered. A skipped question is left out of every score, like one not reached, but
  it is counted: any skip keeps the signal from Ready, and skipping more than half is Keep practising.
- Except a coding task (`zero`): skipped, it scores 0, as a wrong submission does, so skipping never beats trying;
  and a DSA round is scored out of every problem chosen, so one never reached scores 0 too.
- A round's score: the mean of its turns. Bands from fixed cut-offs. The overall signal from the rounds.
- A resume claim: held up, partly or not shown, from the score of the question that checked it.
- Delivery notes (never scored): words, "I" against "we", time to the first word, pasted text.
- A coding problem's notes (its score is the best submission's, less what hints cost): hidden tests passed,
  submissions, when the best was sent, the language, the time it had, the hints given.
"""

from __future__ import annotations

import re
from typing import Any

from api import answers, bank
from api.engine import kb
from api.interview import items

BANDS = [(0.75, "strong", "Strong"), (0.5, "good", "Good"), (0.25, "developing", "Developing"), (0.0, "not_yet", "Not yet")]
READY, CLOSE = 0.70, 0.50
FOLLOW_UP_CREDIT = 0.75  # of a check earned only after the follow-up (the hint)
# Which round a turn belongs to in the report
GROUPS = {
    "pitch": "intro", "motivation": "intro", "behavioural": "behavioural", "situational": "behavioural", "format": "selection",
    "resume": "resume", "jd": "role", "explain": "explain", "technical": "technical", "rapid": "technical", "dsa": "coding",
}
GROUP_LABELS = {
    "intro": "Introduction", "behavioural": "Behavioural", "selection": "Selection round", "resume": "Your resume", "role": "The role",
    "technical": "Technical", "coding": "Coding problems", "explain": "Explaining your code",
}
CLAIM_BARS = {"written": (0.5, 0.25), "item": (0.5, 0.25), "practical": (0.7, 0.4), "mcq": (1.0, 1.0)}
CLAIM_LABELS = {"held_up": "Held up", "partly": "Partly", "not_shown": "Not shown", "not_asked": "Not asked"}
I_WORDS = re.compile(r"\b(i|i'm|i've|i'd|me|my|myself)\b", re.I)
WE_WORDS = re.compile(r"\b(we|we're|we've|we'd|us|our|ourselves)\b", re.I)
SHORT = 40  # words: a spoken answer shorter than this is thin


def band(score: float | None) -> dict[str, str] | None:
    if score is None:
        return None
    for cut, key, label in BANDS:
        if score >= cut:
            return {"key": key, "label": label}
    return {"key": "not_yet", "label": "Not yet"}


def credit(check: dict[str, Any]) -> float:
    """A marked check's credit: 1, 0.5 for "partly", 0. (Marked before half points: 1 if found.)"""
    return float(check.get("credit", 1.0 if check.get("found") else 0.0))


def _late(first: dict[str, Any], follow: dict[str, Any] | None) -> dict[str, float]:
    """Per check, the credit the follow-up adds to the first answer's: FOLLOW_UP_CREDIT of what it earned, where that
    is more than the first answer had."""
    had = {c["id"]: credit(c) for c in first.get("checks") or []}
    return {c["id"]: FOLLOW_UP_CREDIT * credit(c) for c in (follow or {}).get("checks") or [] if FOLLOW_UP_CREDIT * credit(c) > had.get(c["id"], 0.0)}


def combined(first: dict[str, Any], follow: dict[str, Any] | None) -> float:
    """A guided answer's score with its follow-up: each check keeps the better of the two answers' credit, the
    follow-up's counting FOLLOW_UP_CREDIT."""
    checks = first.get("checks") or []
    late = _late(first, follow)
    return round(sum(late.get(c["id"], credit(c)) for c in checks) / (len(checks) or 1), 3)


def delivery(answer: str | None, signals: dict[str, Any] | None, seconds: float | None) -> dict[str, Any]:
    text = answer or ""
    words = len(text.split())
    i, we = len(I_WORDS.findall(text)), len(WE_WORDS.findall(text))
    notes = []
    if words and words < SHORT:
        notes.append(f"Short: {words} words. A good answer has a situation, what you did and how it ended.")
    if we > i and words >= SHORT:
        notes.append(f"More “we” ({we}) than “I” ({i}): say what you did yourself.")
    pasted = answers.pasted(signals)
    if pasted:
        notes.append("Mostly pasted in, so it doesn't count as evidence.")
    first = (signals or {}).get("first_input_ms")
    return {"words": words, "i": i, "we": we, "seconds": round(seconds) if seconds is not None else None, "first_input_s": round(first / 1000) if isinstance(first, (int, float)) else None, "pasted": pasted, "notes": notes}


def task_notes(t: dict[str, Any], seconds: float | None) -> dict[str, Any] | None:
    """A coding or other hands-on task as it went, from what check_task kept."""
    if t["kind"] != "practical" or t["status"] != "answered":
        return None
    m = t.get("marking") or {}
    spec = t["spec"]
    return {
        "percentage": m.get("percentage"), "language": m.get("language"), "submits": m.get("submits"), "passed": m.get("passed"), "tests": m.get("tests"),
        "best_at_s": m.get("best_at_s"), "seconds": round(seconds) if seconds is not None else None, "limit_s": spec["time_s"] if spec.get("timed") else None,
        "level": spec.get("level"),
        # hints asked for: what each said, and what they took off the best submission's score
        "hints": [h["text"] for h in t.get("hints") or []], "hint_penalty": m.get("hint_penalty"), "raw_score": m.get("raw_score"),
    }


def _title(t: dict[str, Any]) -> str:
    """The question's title as shown; one never shown (not reached) by its own title."""
    shown = t.get("shown") or {}
    if shown.get("title"):
        return shown["title"]
    q = items.get(t["ref"]) if t["kind"] == "item" else bank.get(t["ref"])
    return (q.title if q else None) or t["ref"]


def _checks(marking: dict[str, Any] | None, follow: dict[str, Any] | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not marking or not marking.get("checks"):
        return [], []
    better = _late(marking, follow)
    later = {c["id"]: c for c in (follow or {}).get("checks") or []}
    earned, missed = [], []
    for c in marking["checks"]:
        if c["id"] in better:
            f = later[c["id"]]
            earned.append({"id": c["id"], "earns": c.get("earns", ""), "quote": f.get("quote", ""), "after_follow_up": True, "partly": bool(f.get("partly"))})
        elif credit(c):
            earned.append({"id": c["id"], "earns": c.get("earns", ""), "quote": c.get("quote", ""), "partly": bool(c.get("partly"))})
        else:
            missed.append({"id": c["id"], "earns": c.get("earns", "")})
    return earned, missed


def claim_verdict(kind: str, score: float | None) -> str:
    if score is None:
        return "not_asked"
    held, partly = CLAIM_BARS.get(kind, (0.5, 0.25))
    return "held_up" if score >= held else "partly" if score >= partly else "not_shown"


def _mean(xs: list[float]) -> float | None:
    return round(sum(xs) / len(xs), 3) if xs else None


def zero(t: dict[str, Any]) -> bool:
    """A coding task that wasn't done, which scores 0: skipped, or a DSA round's problem never reached."""
    return t["kind"] == "practical" and (t["status"] == "skipped" or (t["status"] == "not_asked" and t["spec"].get("round") == "dsa"))


def build(session: dict[str, Any], turns: list[dict[str, Any]]) -> dict[str, Any]:
    """The report of a finished interview, from its turns (each with spec, shown, status, score, marking...)."""
    rows = []
    groups: dict[str, list[float]] = {}
    tally: dict[str, dict[str, int]] = {}  # per round: answered and skipped (a skip is counted here, never scored)
    comps: dict[str, list[float]] = {}
    skills: dict[str, list[float]] = {}
    for t in sorted(turns, key=lambda t: t["position"]):
        spec = t["spec"]
        score = 0.0 if zero(t) else None if t["status"] in ("not_asked", "waiting", "open", "skipped") else float(t["score"] or 0.0)
        group = GROUPS.get(spec.get("round", ""), "technical")
        if t["status"] == "skipped":
            tally.setdefault(group, {"answered": 0, "skipped": 0})["skipped"] += 1
        elif score is not None and t["status"] != "not_asked":
            tally.setdefault(group, {"answered": 0, "skipped": 0})["answered"] += 1
        if score is not None:
            groups.setdefault(group, []).append(score)
            tally.setdefault(group, {"answered": 0, "skipped": 0})  # a round whose only problem wasn't reached is still one
            if spec.get("competency"):
                comps.setdefault(spec["competency"], []).append(score)
            if spec.get("skill_id"):
                skills.setdefault(spec["skill_id"], []).append(score)
        earned, missed = _checks(t.get("marking"), t.get("follow_up_marking"))
        seconds = (t["answered_at"] - t["opened_at"]).total_seconds() if t.get("answered_at") and t.get("opened_at") else None
        q = bank.get(t["ref"]) if t["kind"] != "item" else None
        rows.append({
            "position": t["position"],
            "kind": t["kind"],
            "round": spec.get("round"),
            "group": group,
            "title": _title(t),
            "why": spec.get("why", ""),
            "status": t["status"],
            "not_asked": (t.get("marking") or {}).get("not_asked") if t["status"] == "not_asked" else None,
            "score": None if score is None else round(score, 3),
            "band": band(score),
            "earned": earned,
            "missed": missed,
            "feedback": (t.get("marking") or {}).get("feedback", ""),
            "follow_up": t.get("follow_up"),
            "correct": (t.get("marking") or {}).get("correct"),
            "explanation": (t.get("marking") or {}).get("explanation"),
            "question_id": q.id if q else None,
            "item_id": t["ref"] if t["kind"] == "item" else None,
            "competency": spec.get("competency"),
            "topic_id": q.topic_id if q else None,
            # how an answer was given: only for one that was (a skip has no words to average)
            "delivery": delivery(t.get("answer"), t.get("signals"), seconds) if t["kind"] in ("item", "written") and t["status"] == "answered" else None,
            "task": task_notes(t, seconds),
        })

    rounds = [{"key": g, "label": GROUP_LABELS[g], "score": _mean(groups.get(g, [])), "band": band(_mean(groups.get(g, []))), **n} for g, n in tally.items()]
    rounds.sort(key=lambda r: list(GROUP_LABELS).index(r["key"]))
    claims = claim_rows(session, turns)
    must = must_rows(session, turns)
    signal = overall(rounds, must, sum(r["skipped"] for r in rounds))
    spoken = [r["delivery"] for r in rows if r["delivery"]]
    asked = [r["score"] for r in rows if r["score"] is not None]
    return {
        "score": _mean(asked),
        "band": band(_mean(asked)),
        "signal": signal,
        "rounds": rounds,
        "turns": rows,
        "competencies": [{"key": c, "label": items.COMPETENCIES[c], "score": _mean(v), "band": band(_mean(v))} for c, v in sorted(comps.items())],
        "skills": [{"skill_id": s, "name": kb().skills.get(s, s), "score": _mean(v), "band": band(_mean(v))} for s, v in sorted(skills.items())],
        "claims": claims,
        "must": must,
        "delivery": {
            "answers": len(spoken),
            "words": round(sum(d["words"] for d in spoken) / len(spoken)) if spoken else 0,
            "i": sum(d["i"] for d in spoken),
            "we": sum(d["we"] for d in spoken),
            "pasted": sum(1 for d in spoken if d["pasted"]),
        },
        "next": next_steps(session, rows),
    }


def claim_rows(session: dict[str, Any], turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each resume claim the interview checked, with its verdict and the score behind it."""
    parse = session.get("parse") or {}
    if parse.get("kind") != "resume":
        return []
    quotes = {c["key"]: c for p in parse["projects"] for c in p["claims"]} | {c["key"]: c for e in parse["experience"] for c in e["claims"]}
    out = []
    for t in turns:
        spec = t["spec"]
        if not spec.get("claim_skill"):
            continue
        claim = quotes.get(spec.get("claim") or "")
        score = None if t["status"] in ("not_asked", "waiting", "open") else float(t["score"] or 0.0)
        verdict = claim_verdict(t["kind"], score)
        skill = kb().skills.get(spec["claim_skill"], spec["claim_skill"])
        if t["status"] == "skipped":
            detail = "You skipped the question that checked it"
        elif score is None:
            detail = "Time ran out before this was asked"
        elif t["kind"] == "mcq":
            detail = f"{'Right' if score >= 1 else 'Wrong'} on a {skill} question with a fixed answer"
        elif t["kind"] == "practical":
            detail = f"{round(score * 100)}% of the hidden tests on a {skill} task"
        else:
            marking = t.get("marking") or {}
            detail = f"Earned {marking.get('points', round(score * 6))} of {marking.get('out_of', 6)} checks on a {skill} question"
        out.append({"quote": claim["quote"] if claim else f"{skill}, listed on your resume", "quoted": bool(claim), "skill_id": spec["claim_skill"], "skill": skill, "verdict": verdict, "label": CLAIM_LABELS[verdict], "detail": detail, "position": t["position"]})
    return out


def must_rows(session: dict[str, Any], turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """For a JD or an opportunity: each skill it requires, and what this interview showed on it."""
    parse = session.get("parse") or {}
    required: list[tuple[str, str]] = []
    if parse.get("kind") == "jd":
        required = [(m["skill_id"], m["quote"]) for m in parse["must"]]
    elif session.get("opportunity"):
        required = [(s, f"level {lvl} of 3") for s, lvl in (session["opportunity"].get("required") or {}).items() if s in kb().skills]
    out = []
    for sid, quote in required:
        on = [t for t in turns if t["spec"].get("skill_id") == sid]
        mean = _mean([float(t["score"] or 0.0) for t in on if t["status"] == "answered"])
        skipped = any(t["status"] == "skipped" for t in on)
        state = ("not_shown" if skipped else "not_tested") if mean is None else "shown" if mean >= READY else "partly" if mean >= 0.4 else "not_shown"
        out.append({"skill_id": sid, "name": kb().skills.get(sid, sid), "quote": quote, "score": mean, "state": state})
    return out


def overall(rounds: list[dict[str, Any]], must: list[dict[str, Any]], skipped: int = 0) -> dict[str, str]:
    """The signal, from the rounds' scores (answered questions only) and the skips: any skip keeps it from Ready,
    and skipping more than half the questions asked is Keep practising, however the rest went."""
    scored = [r for r in rounds if r["score"] is not None]
    if not scored:
        return {"key": "none", "label": "Not enough answered", "why": "Answer at least one question to get a signal."}
    low = min(scored, key=lambda r: r["score"])
    missing = [m["name"] for m in must if m["state"] == "not_shown"]
    answered = sum(r["answered"] for r in rounds)
    if skipped > answered:
        return {"key": "practise", "label": "Keep practising", "why": f"You skipped {skipped} of {skipped + answered} questions: answer every question, even briefly."}
    if all(r["score"] >= READY for r in scored) and not missing and skipped:
        n = f"{skipped} question{'s' if skipped > 1 else ''}"
        return {"key": "close", "label": "Close", "why": f"Every answered round at {round(100 * READY)}% or more, but you skipped {n}: answer every question to be ready."}
    if all(r["score"] >= READY for r in scored) and not missing:
        return {"key": "ready", "label": "Ready", "why": f"Every round at {round(100 * READY)}% or more" + (" and every must-have skill shown" if must else "") + "."}
    if all(r["score"] >= CLOSE for r in scored):
        why = f"Every round at {round(100 * CLOSE)}% or more; {low['label']} is the one to lift ({round(100 * low['score'])}%)"
        return {"key": "close", "label": "Close", "why": why + (f", and {', '.join(missing)} wasn't shown." if missing else ".")}
    return {"key": "practise", "label": "Keep practising", "why": f"{low['label']} scored {round(100 * low['score'])}%: start there."}


def next_steps(session: dict[str, Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What to practise next: weak skills (a quiz on the topic) and weak competencies (more questions like it)."""
    out: list[dict[str, Any]] = []
    seen_topics: set[str] = set()
    def got(r: dict[str, Any]) -> float | None:  # a skipped question is practised like one missed
        return 0.0 if r["status"] == "skipped" else r["score"]

    for r in rows:
        if got(r) is None or not r["topic_id"] or r["topic_id"] in seen_topics:
            continue
        passed = got(r) >= 1 if r["kind"] == "mcq" else got(r) >= answers.pass_mark(r["kind"])
        if not passed:
            seen_topics.add(r["topic_id"])
            name = kb().topics[r["topic_id"]].name if r["topic_id"] in kb().topics else r["topic_id"]
            out.append({"kind": "topic", "topic_id": r["topic_id"], "text": f"Practise {name}: you {'skipped' if r['status'] == 'skipped' else 'missed'} it here", "link": f"/practice/{r['topic_id']}"})
    weak: dict[str, str] = {}
    for r in rows:
        if r["kind"] == "item" and got(r) is not None and got(r) < CLOSE and r["competency"] and r["competency"] not in weak:
            weak[r["competency"]] = r["item_id"]
    for comp, item_id in weak.items():
        more = [i.title for i in items.every() if i.competency == comp and i.id != item_id and i.round in ("behavioural", "situational")][:3]
        out.append({"kind": "competency", "competency": comp, "text": f"{items.COMPETENCIES[comp]}: answer with what you did, step by step, and how it ended", "titles": more})
    # a weak answer about your own resume or the role: rehearse it, starting with the first point it missed
    for r in rows:
        if r["kind"] == "item" and not r["competency"] and r["score"] is not None and r["score"] < CLOSE and r["missed"]:
            out.append({"kind": "rehearse", "text": f"Rehearse “{r['title']}”. Start with this: {r['missed'][0]['earns']}"})
    return out[:6]
