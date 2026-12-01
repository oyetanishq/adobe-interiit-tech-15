"""Coming back after a break (strategy B19; handoff F-057 and F-058).

When a student returns after ABSENCE_DAYS or more without any activity, Home shows a calm "welcome back" card:
an optional question about what got in the way, and one small first task. No guilt words, no count of what was
missed; when earlier work is still open, the card links to the existing reschedule preview (nothing changes until
the student picks an option there).

Activity is anything the student did on the app's own clock (engine.today_for, so the demo clock works):
learner_events (scores, finished work, claims, course blocks), weekly checks, finished assessment sets and
evening check-ins. A student with no activity at all is new, not returning: no card.

F-057, the reason (optional): r in REASONS. Past self-reported reasons give a Dirichlet(1,1,1,1) posterior,
    mu_r = (1 + n_r) / (4 + sum n).
The latest explicit answer for this return is the truth. A reason is never inferred from the absence itself; a
"likely reason" from history is offered only when max mu_r >= 0.60 and there are at least 3 direct answers, and
only to pick the tip, never shown as a fact. "Skip" is always there.

F-058, the first task's size b (minutes, in SIZES). Past completion of small tasks of each size:
    mu_b = (1 + s_b) / (2 + n_b)       U_b = mu_b * v_b - 0.02 * (b / 10)
Choose the largest U_b among sizes with b <= today's available minutes, mu_b >= 0.65 and n_b >= 4; when no size
qualifies, a 3-minute start. Chosen by U, never by engagement.
  n_b, s_b: past roadmap items that took about b minutes (their planned minutes rounded up to a size; longer
            items don't count) and how many of them were finished, plus earlier comeback starts of size b (done
            when any activity followed within START_DONE_DAYS).
  v_b:      the educational value of b minutes on the chosen task: its class weight (MUST 1.0, SHOULD 0.75,
            COULD 0.5, a practice test 0.75) times b / (b + 10), a diminishing return that is half at 10 minutes.
            With a constant v the smallest size would always win; with this, a bigger start wins only when the
            student reliably finishes starts of that size.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from psycopg.types.json import Jsonb

from api import engine
from api.engine import Conn

ABSENCE_DAYS = 4
REASONS = ("busy", "content", "navigation", "other")
REASON_LABEL = {"busy": "I was busy", "content": "The content", "navigation": "Finding my way", "other": "Something else"}
INFER_MIN_ANSWERS = 3
INFER_MIN_MU = 0.60

SIZES = (3, 5, 10, 20)
FALLBACK_MINUTES = 3
MIN_MU = 0.65
MIN_N = 4
COST_PER_10_MIN = 0.02
HALF_VALUE_MINUTES = 10
CLASS_VALUE = {"MUST": 1.0, "SHOULD": 0.75, "COULD": 0.5}
EXTRA_VALUE = 0.75
START_DONE_DAYS = 2
STATE_KEY = "comeback"  # dashboard_state: {"current": {...}, "reasons": [...], "starts": [...]}
HISTORY_CAP = 60

# what the card suggests, by reason (the student's own answer, or a likely one from their history)
TIPS = {
    "busy": "Short is fine. A few minutes today keeps the thread going.",
    "content": "If the material felt hard, a worked example on Home or classmates in Study Circles can help you in.",
    "navigation": "Your next step is below, and My Journey shows the whole path whenever you want it.",
    "other": "Start small. You can pick up the rest at your own pace.",
    None: "Start small. You can pick up the rest at your own pace.",
}


# ---------------------------------------------------------------- the formulas (pure)


def reason_posterior(counts: dict[str, int]) -> dict[str, float]:
    """F-057: mu_r = (1 + n_r) / (4 + sum n), a Dirichlet(1, 1, 1, 1) prior over the four reasons."""
    total = sum(counts.get(r, 0) for r in REASONS)
    return {r: (1 + counts.get(r, 0)) / (len(REASONS) + total) for r in REASONS}


def likely_reason(history: list[str]) -> str | None:
    """A reason from the student's own past answers, only when it is clear: >= 3 answers and max mu >= 0.60."""
    direct = [r for r in history if r in REASONS]
    if len(direct) < INFER_MIN_ANSWERS:
        return None
    mu = reason_posterior({r: direct.count(r) for r in REASONS})
    best = max(REASONS, key=lambda r: mu[r])
    return best if mu[best] >= INFER_MIN_MU else None


def size_value(b: int, weight: float) -> float:
    return weight * b / (b + HALF_VALUE_MINUTES)


def choose_size(stats: dict[int, tuple[int, int]], available: int, weight: float) -> dict[str, Any]:
    """F-058. stats: size -> (s_b finished, n_b tried). Returns the chosen size and every size's numbers."""
    rows = []
    for b in SIZES:
        s, n = stats.get(b, (0, 0))
        mu = (1 + s) / (2 + n)
        u = mu * size_value(b, weight) - COST_PER_10_MIN * (b / 10)
        eligible = b <= available and mu >= MIN_MU and n >= MIN_N
        rows.append({"minutes": b, "mu": round(mu, 3), "n": n, "utility": round(u, 4), "eligible": eligible})
    ok = [r for r in rows if r["eligible"]]
    if not ok:
        return {"minutes": FALLBACK_MINUTES, "fallback": True, "sizes": rows}
    best = max(ok, key=lambda r: (r["utility"], -r["minutes"]))
    return {"minutes": best["minutes"], "fallback": False, "sizes": rows}


def bucket(minutes: float) -> int | None:
    """The size a past item counts for: its minutes rounded up to a size; longer than the largest size, none."""
    return next((b for b in SIZES if minutes <= b), None)


# ---------------------------------------------------------------- reading the student's data


def last_activity(db: Conn, uid: int) -> date | None:
    row = db.execute(
        "SELECT max(d) AS d FROM ("
        "SELECT max(at)::date AS d FROM learner_events WHERE user_id = %(u)s "
        "UNION ALL SELECT max(at)::date FROM weekly_checks WHERE user_id = %(u)s "
        "UNION ALL SELECT max(finished_at)::date FROM assessment_sets WHERE user_id = %(u)s AND finished_at IS NOT NULL "
        "UNION ALL SELECT max(day) FROM check_ins WHERE user_id = %(u)s) t",
        {"u": uid},
    ).fetchone()
    return row["d"] if row else None


def _activity_days(db: Conn, uid: int, since: date) -> set[date]:
    rows = db.execute(
        "SELECT at::date AS d FROM learner_events WHERE user_id = %(u)s AND at >= %(s)s "
        "UNION SELECT at::date FROM weekly_checks WHERE user_id = %(u)s AND at >= %(s)s "
        "UNION SELECT day FROM check_ins WHERE user_id = %(u)s AND day >= %(s)s",
        {"u": uid, "s": since},
    ).fetchall()
    return {r["d"] for r in rows}


def _state(db: Conn, uid: int) -> dict[str, Any]:
    row = db.execute("SELECT data->%s AS c FROM dashboard_state WHERE user_id = %s", (STATE_KEY, uid)).fetchone()
    return {"current": None, "reasons": [], "starts": [], **((row["c"] if row else None) or {})}


def _save(db: Conn, uid: int, state: dict[str, Any]) -> None:
    db.execute(
        "INSERT INTO dashboard_state (user_id, data) VALUES (%s, jsonb_build_object(%s::text, %s::jsonb)) "
        "ON CONFLICT (user_id) DO UPDATE SET data = dashboard_state.data || jsonb_build_object(%s::text, %s::jsonb)",
        (uid, STATE_KEY, Jsonb(state), STATE_KEY, Jsonb(state)),
    )


def absence(db: Conn, uid: int, today: date | None = None) -> dict[str, Any] | None:
    """This return, when the student was away ABSENCE_DAYS or more: {"since": last active day, "days": gap}."""
    today = today or engine.today_for(db, uid)
    last = last_activity(db, uid)
    if last is None:
        return None
    gap = (today - last).days
    return {"since": last.isoformat(), "days": gap} if gap >= ABSENCE_DAYS else None


def _size_stats(db: Conn, uid: int, days: list[dict[str, Any]], today: date, starts: list[dict[str, Any]]) -> dict[int, tuple[int, int]]:
    s = {b: 0 for b in SIZES}
    n = {b: 0 for b in SIZES}
    for d in days:
        if d["date"] >= today.isoformat():
            break
        for e in d["entries"]:
            b = bucket(e.get("minutes") or 0) if e["kind"] != "semester" else None
            if b is not None:
                n[b] += 1
                s[b] += int(bool(e["done"]))
    active: set[date] = set()
    if starts:
        active = _activity_days(db, uid, min(date.fromisoformat(x["day"]) for x in starts))
    for x in starts:
        b, day = x.get("minutes"), date.fromisoformat(x["day"])
        if b in n and day + timedelta(days=START_DONE_DAYS) < today + timedelta(days=1):
            n[b] += 1
            s[b] += int(any(day <= a <= day + timedelta(days=START_DONE_DAYS) for a in active))
    return {b: (s[b], n[b]) for b in SIZES}


def _task(days: list[dict[str, Any]], today: date) -> dict[str, Any] | None:
    """The next unfinished roadmap item from today on: on its day, a MUST item first."""
    for d in days:
        if d["date"] < today.isoformat():
            continue
        open_ = [e for e in d["entries"] if e["kind"] != "semester" and not e["done"]]
        if open_:
            return min(open_, key=lambda e: 0 if e.get("class") == "MUST" else 1)
    return None


def view(db: Conn, uid: int) -> dict[str, Any] | None:
    """Home's comeback card, or None when there is nothing to welcome back from. The first time it is shown for
    a return, the start it offers is recorded (dashboard_state.comeback.starts), so F-058 learns from it."""
    from api.routes import dashboard as dash

    today = engine.today_for(db, uid)
    away = absence(db, uid, today)
    if away is None:
        return None
    st = _state(db, uid)
    cur = st["current"] if (st["current"] or {}).get("since") == away["since"] else None
    if cur and cur.get("closed"):
        return None
    plan = engine.current_plan(db, uid)
    days = dash._days(db, uid, plan["plan"]) if plan else []
    task = _task(days, today)
    weight = EXTRA_VALUE if task and task["kind"] == "extra" else CLASS_VALUE.get((task or {}).get("class") or "", 0.5)
    available = int(engine.settings_row(db, uid)["weekday_minutes"][today.weekday()] or 0)
    size = choose_size(_size_stats(db, uid, days, today, st["starts"]), available, weight)
    if cur is None:
        cur = {"since": away["since"], "day": today.isoformat(), "minutes": size["minutes"]}
        st["current"] = cur
        st["starts"] = [*st["starts"], {"day": today.isoformat(), "minutes": size["minutes"]}][-HISTORY_CAP:]
        _save(db, uid, st)
    answered = "reason" in cur
    reason = cur.get("reason")
    likely = None if answered else likely_reason([x["reason"] for x in st["reasons"]])
    open_before = any(e["kind"] != "semester" and not e["done"] for d in days if d["date"] < today.isoformat() for e in d["entries"])
    return {
        "since": away["since"],
        "days": away["days"],
        "answered": answered,
        "reason": reason,
        "reasons": [{"id": r, "label": REASON_LABEL[r]} for r in REASONS],
        "tip": TIPS[reason or likely],
        "start": {
            "minutes": size["minutes"],
            "fallback": size["fallback"],
            "entry_id": dash._entry_id(task) if task else None,
            "title": task["title"] if task else None,
            "route": dash._route(task, dash._goal_skills(plan["plan"])) if task and plan else "",
            "sizes": size["sizes"],
        },
        "can_reschedule": open_before,
    }


def answer(db: Conn, uid: int, reason: str | None, close: bool = False) -> bool:
    """The student's answer on the card: a reason, None for "skip", or closing the card. A reason is stored only
    when the student gives one (never guessed). Returns False when there is no return to answer for."""
    if reason is not None and reason not in REASONS:
        raise ValueError("unknown reason")
    today = engine.today_for(db, uid)
    away = absence(db, uid, today)
    if away is None:
        return False
    st = _state(db, uid)
    cur = st["current"] if (st["current"] or {}).get("since") == away["since"] else None
    cur = cur or {"since": away["since"], "day": today.isoformat()}
    if close:
        cur["closed"] = True
    else:
        cur["reason"] = reason
        # the latest explicit answer for this return is the truth: it replaces an earlier one
        st["reasons"] = [x for x in st["reasons"] if x.get("since") != away["since"]]
        if reason:
            st["reasons"] = [*st["reasons"], {"reason": reason, "day": today.isoformat(), "since": away["since"], "gap_days": away["days"]}][-HISTORY_CAP:]
    st["current"] = cur
    _save(db, uid, st)
    return True
