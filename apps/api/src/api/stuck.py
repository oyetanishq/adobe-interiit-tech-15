"""Stuck escalation with measured gain (strategy B12, handoff F-024).

Around each intervention on a topic (a worked example opened from Home, recorded by answers.note_method, or an
added practice set finished), compare the counted answers just before it with the ones just after it:

    mu_pre = (1 + c_pre) / (2 + n_pre),  mu_post = (1 + c_post) / (2 + n_post),  delta = mu_post - mu_pre

IMPROVED delta >= 0.15, NO GAIN |delta| < 0.10, WORSENED delta <= -0.10, else INCONCLUSIVE. A measurement needs
n_pre >= 3 and n_post >= 3 to count. Only counted answers are used (api/answers.py: first attempts, not rushed, not
shown as an example), so pre and post are independent items. The windows: at most WINDOW answers each, never
reaching past the intervention before or after (so two interventions never share an answer), and a practice set's
own answers (in the hours before it finished) belong to neither side.

After two measured interventions with no gain (NO GAIN or WORSENED) and no later improvement, on a topic not yet
mastered, escalate in this order, one step at a time, never repeating a method that failed:
  1. a different resource: the topic's next module on My Journey (or its practice tasks);
  2. a study circle on that topic (Study Circles matches peers who can help with it);
  3. a mentor, with the evidence attached.
A further failed measurement, or ADVANCE_DAYS without mastery after a step was offered, moves to the next step.
The buddy chat is never a step: Kibo's buddy does not teach topics.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from api import clock

IMPROVED, NO_GAIN, WORSENED, INCONCLUSIVE = "IMPROVED", "NO GAIN", "WORSENED", "INCONCLUSIVE"
MIN_N = 3
WINDOW = 10
SET_WINDOW = timedelta(hours=3)  # a practice set's own answers come in the hours before it is finished
FAILED_TO_ESCALATE = 2
ADVANCE_DAYS = 7
STEPS = ["resource", "circle", "mentor"]


def mu(correct: int, n: int) -> float:
    return (1 + correct) / (2 + n)


def judge(c_pre: int, n_pre: int, c_post: int, n_post: int) -> dict[str, Any]:
    """F-024's arithmetic for one intervention."""
    pre, post = mu(c_pre, n_pre), mu(c_post, n_post)
    delta = round(post - pre, 4)
    band = IMPROVED if delta >= 0.15 else NO_GAIN if abs(delta) < 0.10 else WORSENED if delta <= -0.10 else INCONCLUSIVE
    return {
        "mu_pre": round(pre, 4), "mu_post": round(post, 4), "delta": delta, "band": band,
        "c_pre": c_pre, "n_pre": n_pre, "c_post": c_post, "n_post": n_post,
        "enough": n_pre >= MIN_N and n_post >= MIN_N,
    }


@dataclass
class Answer:
    at: datetime
    correct: bool
    context: str = "practice"


@dataclass
class Intervention:
    at: datetime
    method: str  # "worked example" | "practice set"


def measure(answers: list[Answer], interventions: list[Intervention]) -> list[dict[str, Any]]:
    """One judgement per intervention on one topic, oldest first. `answers` are the topic's counted answers."""
    answers = sorted(answers, key=lambda a: a.at)
    ivs = sorted(interventions, key=lambda i: i.at)
    out = []
    for k, iv in enumerate(ivs):
        prev = ivs[k - 1].at if k else None
        nxt = ivs[k + 1].at if k + 1 < len(ivs) else None

        def own(a: Answer, iv: Intervention = iv) -> bool:
            return iv.method == "practice set" and a.context == "checkpoint" and iv.at - SET_WINDOW <= a.at <= iv.at

        pre = [a for a in answers if a.at <= iv.at and (prev is None or a.at > prev) and not own(a)][-WINDOW:]
        post = [a for a in answers if a.at > iv.at and (nxt is None or a.at <= nxt)][:WINDOW]
        out.append({
            "at": iv.at.isoformat(), "method": iv.method,
            **judge(sum(a.correct for a in pre), len(pre), sum(a.correct for a in post), len(post)),
        })
    return out


def failed(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The measured interventions that did not help, since the last one that did."""
    out: list[dict[str, Any]] = []
    for r in results:
        if not r["enough"]:
            continue
        if r["band"] == IMPROVED:
            out = []  # it worked: start counting again
        elif r["band"] in (NO_GAIN, WORSENED):
            out.append(r)
    return out


def step(results: list[dict[str, Any]], mastered: bool, offered: dict[int, date], today: date) -> int | None:
    """Which escalation step is due (an index into STEPS), or None. `offered`: step -> the day it was offered."""
    if mastered:
        return None
    bad = failed(results)
    if len(bad) < FAILED_TO_ESCALATE:
        return None
    s = len(bad) - FAILED_TO_ESCALATE  # each further failed method moves one step on
    if offered:
        last = max(offered)
        moved_on = (today - offered[last]).days >= ADVANCE_DAYS
        s = max(s, last + 1 if moved_on else last)
    return min(s, len(STEPS) - 1)


def summary(bad: list[dict[str, Any]]) -> str:
    """The evidence in one line, for the student and a mentor."""
    parts = []
    for r in bad[-3:]:
        day = datetime.fromisoformat(r["at"]).strftime("%-d %b")
        parts.append(f"{r['method']} on {day}: {r['c_pre']} of {r['n_pre']} right before, {r['c_post']} of {r['n_post']} after")
    return "; ".join(parts)


def advice(kind: str, name: str, evidence: str, resource: dict[str, str] | None) -> dict[str, str]:
    """What each step says and where it leads. Content, peers or a mentor; never the buddy chat."""
    if kind == "resource":
        where = f"try “{resource['title']}”" if resource else "try the topic’s practice tasks"
        return {
            "text": f"Two approaches on {name} haven’t moved your answers yet, so {where} instead of another worked example.",
            "href": (resource or {}).get("href") or "/practice",
            "bell": f"{name}: two approaches haven’t helped yet ({evidence}). A different way in: {where}.",
        }
    if kind == "circle":
        return {
            "text": f"{name} is still not moving after a different resource. Classmates who know it can explain it another way: find a study circle.",
            "href": "/study-circles",
            "bell": f"{name} still isn’t moving after a different resource. Classmates in Study Circles who know it can help.",
        }
    return {
        "text": f"Ask a mentor or your course instructor about {name}, and take this evidence with you: {evidence}.",
        "href": "/mastery",
        "bell": f"Time to bring in a mentor for {name}. Show them this: {evidence}.",
    }


# ---------------------------------------------------------------- reading the student's data


def _naive(t: datetime) -> datetime:
    return t.astimezone(clock.zone()).replace(tzinfo=None) if t.tzinfo else t  # on engine_now's clock (api/clock.py)


def load(db: Any, uid: int) -> dict[str, list[dict[str, Any]]]:
    """topic -> its measured interventions, for every topic that had one."""
    from api import answers as ev

    by_topic: dict[str, list[Intervention]] = {}
    for topic, times in ev.methods(db, uid).items():
        by_topic.setdefault(topic, []).extend(Intervention(datetime.fromisoformat(t), "worked example") for t in times)
    rows = db.execute("SELECT payload->>'task_id' AS task, at FROM learner_events WHERE user_id = %s AND type = 'finished' AND payload ? 'task_id'", (uid,)).fetchall()
    for r in rows:
        task = r["task"] or ""
        if task.startswith("test-"):
            topic = task[len("test-"):].rsplit("-", 1)[0]  # test-<topic>-<n> (tools.overrides_for)
            by_topic.setdefault(topic, []).append(Intervention(_naive(r["at"]), "practice set"))
    if not by_topic:
        return {}
    answers: dict[str, list[Answer]] = {}
    for a in ev.all_answers(db, uid):
        if a["counted"] and a["topic_id"] in by_topic:
            answers.setdefault(a["topic_id"], []).append(Answer(_naive(a["at"]), bool(a["correct"]), a["context"]))
    return {topic: measure(answers.get(topic, []), ivs) for topic, ivs in by_topic.items()}


def offered(db: Any, uid: int) -> dict[str, dict[int, date]]:
    """topic -> step -> the day the bell offered it (the bell's trigger keys: escalate:<topic>:<step>)."""
    rows = db.execute("SELECT trigger_key, created_at FROM buddy_notifications WHERE user_id = %s AND trigger_key LIKE 'escalate:%%'", (uid,)).fetchall()
    out: dict[str, dict[int, date]] = {}
    for r in rows:
        parts = r["trigger_key"].split(":")
        topic, s = ":".join(parts[1:-1]), parts[-1]
        if topic and s.isdigit():
            out.setdefault(topic, {})[int(s)] = r["created_at"].date()
    return out


def _resource(kb: Any, state: Any, topic: str) -> dict[str, str] | None:
    """The topic's next module not yet finished: a different way in than the worked example."""
    for m in kb.chain.get(topic, []):
        if m.module_id not in state.finished_at:
            from urllib.parse import quote

            return {"title": m.title, "href": f"/journey?module={quote(m.module_id)}"}
    return None


def escalations(db: Any, uid: int, today: date) -> dict[str, dict[str, Any]]:
    """topic -> the escalation due now: {step, kind, text, href, bell, evidence, measured}. Empty when none is."""
    from api import engine
    from api.roadmap.state import build_state

    measured = load(db, uid)
    if not measured:
        return {}
    try:
        state = build_state(engine.kb(), engine.engine_profile(db, uid), engine.events(db, uid))
    except LookupError:
        return {}
    kb = engine.kb()
    seen = offered(db, uid)
    out = {}
    for topic, results in measured.items():
        ts = state.topics.get(topic)
        s = step(results, ts is not None and ts.status == "mastered", seen.get(topic, {}), today)
        if s is None:
            continue
        name = kb.topics[topic].name if topic in kb.topics else topic
        bad = failed(results)
        ev = summary(bad)
        out[topic] = {"topic_id": topic, "name": name, "step": s, "kind": STEPS[s], "evidence": ev, "measured": bad, **advice(STEPS[s], name, ev, _resource(kb, state, topic))}
    return out
