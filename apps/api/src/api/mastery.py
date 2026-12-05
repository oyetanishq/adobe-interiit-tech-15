"""Mastery at three levels: a topic, a skill, and ready for the goal (docs/personalisation, "The design").

- Topic: one estimate per topic from the counted answers, and one of six states (api/roadmap/evidence.py).
  "Completed" (modules finished) is kept apart from "demonstrated" (the level the evidence supports).
- Skill: every needed topic mastered, no gap in what it builds on, re-checks passed a week or more later,
  and hands-on work passed (or a timed quiz, where the bank has no hands-on task for the skill).
- Goal: the gap is small, nothing is unknown, the must-have skills are mastered, the plan passes the academic
  rules, and the goal's own evidence is in (api/sets.py: timed mocks and sets).

The goal gap follows handoff F-065: missing evidence is UNKNOWN, never zero. Nothing here is stored.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from api import answers, bank, clock, engine
from api.engine import Conn, kb
from api.roadmap.enrol import credit_checks
from api.roadmap.evidence import LOW, TopicState, bkt  # noqa: F401 - bkt is re-exported for callers and tests
from api.roadmap.state import State, build_state

SMALL_GAP = 0.20
RETENTION_BAR = 0.70  # smoothed share of re-checks answered correctly: 3 of 3, or 4 of 5
TRANSFER_BAR = 0.65  # smoothed share of hands-on tasks passed at the first full submit: 3 of 4
MIN_SKILL_EVIDENCE = 3
STATE_LABEL = {
    "unknown": "Unknown",
    "provisional": "Provisional",
    "learning": "Learning",
    "mastered": "Mastered",
    "stuck": "Stuck",
    "refresh": "Needs refresh",
}


def band(ts: TopicState | None) -> str:
    """The older five bands, kept for the pages that still show them."""
    if ts is None or ts.status == "unknown":
        return "UNKNOWN"
    if ts.status == "mastered":
        return "READY"
    if ts.status == "provisional":
        return "PROVISIONAL"
    return "LOW" if ts.answers >= MIN_SKILL_EVIDENCE and ts.estimate < LOW else "DEVELOPING"


def gap_band(g: float | None) -> str:
    if g is None:
        return "UNKNOWN"
    return "LARGE" if g >= 0.5 else "MODERATE" if g >= SMALL_GAP else "SMALL"


def smoothed(correct: int, asked: int) -> float:
    """A rate that does not jump to 100% on one answer: (1 + correct) / (2 + asked)."""
    return (1 + correct) / (2 + asked)


def required_levels(variant_id: str) -> dict[str, int]:
    v = kb().variants[variant_id]
    out = {}
    for t in kb().topics.values():
        level = v.required(t)
        if level is not None:
            out[t.topic_id] = level
    return out


def needed_topics(variant_id: str) -> dict[str, int]:
    """The topics a goal really asks for, with the level it needs: those with a module at or under that level."""
    return {t: req for t, req in required_levels(variant_id).items() if any(m.level <= req for m in kb().chain.get(t, []))}


def student_state(db: Conn, user_id: int) -> State:
    """What the student has shown, from the record and every counted answer. Needs no goal."""
    try:
        profile = engine.engine_profile(db, user_id)
    except LookupError:
        profile = engine.academic_profile(db, user_id) or {}
    return build_state(kb(), profile, engine.events(db, user_id))


SHOWN_ORDER = ("recognise", "explain", "do")


def _rule(rule_id: str, label: str, passed: bool | None, detail: str) -> dict[str, Any]:
    """passed None means the evidence is missing, which is not the same as failing."""
    return {"id": rule_id, "label": label, "pass": passed, "detail": detail}


def skill_rules(skill_id: str, topics: list[dict[str, Any]], state: State, tasks: dict[str, list[bool]], quiz: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The four rules a skill has to pass. `topics` are the rows of the topics the goal needs in it,
    `tasks` the hands-on results per topic (first full submits only), `quiz` the skill's best timed quiz."""
    ids = {t["topic_id"] for t in topics}
    mastered = [t for t in topics if t["state"] in ("mastered", "refresh")]
    coverage = _rule("coverage", "Every topic mastered", len(mastered) == len(topics), f"{len(mastered)} of {len(topics)} topics mastered")

    outside = sorted({e.src for e in kb().edges if e.dst in ids} - ids)
    gaps = [kb().topics[t].name for t in outside if state.status(t) not in ("provisional", "mastered")]
    prereq = _rule(
        "prerequisites",
        "No gap in what it builds on",
        not gaps,
        "nothing outside the skill is needed first" if not outside else "all prerequisite topics have evidence" if not gaps else "no evidence yet for: " + ", ".join(gaps[:4]),
    )

    right = sum(state.topics[t].retention()[0] for t in ids if t in state.topics)
    asked = sum(state.topics[t].retention()[1] for t in ids if t in state.topics)
    retention = _rule(
        "retention",
        "Remembered a week or more later",
        None if asked < MIN_SKILL_EVIDENCE else smoothed(right, asked) >= RETENTION_BAR,
        f"{right} of {asked} re-checks correct; needs 3 of 3 or 4 of 5" if asked else "no re-check answered yet: the first falls due 7 days after a topic is mastered",
    )

    done = [ok for t in ids for ok in tasks.get(t, [])]
    has_tasks = any(bank.topic_questions(t, "practical") or bank.topic_questions(t, "written") for t in ids)
    if has_tasks:
        transfer = _rule(
            "transfer",
            "Hands-on tasks passed",
            None if len(done) < MIN_SKILL_EVIDENCE else smoothed(sum(done), len(done)) >= TRANSFER_BAR,
            f"{sum(done)} of {len(done)} written or hands-on answers passed; needs 3 of 4" if done else "no written or hands-on answer yet: a check asks one once the MCQs go well; needs 3 of 4",
        )
    else:
        transfer = _rule(
            "transfer",
            "A timed quiz across the skill at 70%",
            None if quiz is None else bool(quiz["passed"]),
            f"best timed quiz: {round(100 * quiz['score'])}%" if quiz else "no timed quiz taken yet (the bank has no hands-on task for this skill)",
        )
    return [coverage, prereq, retention, transfer]


def _prerequisites(topics: set[str]) -> list[dict[str, Any]]:
    """The blocking links into the goal's topics: to start `to` you need `from` up to `level`. A `from` outside the
    goal comes with its name, so the page can say what it is."""
    out = []
    for e in sorted(kb().edges, key=lambda e: (e.dst, e.src)):
        if e.dst in topics and e.src != e.dst and e.src in kb().topics:
            out.append({"from": e.src, "to": e.dst, "level": e.level, "name": kb().topics[e.src].name, "in_goal": e.src in topics})
    return out


def mastery(db: Conn, user_id: int) -> dict[str, Any]:
    from api import sets  # imported here: sets reads mastery's helpers

    s = engine.settings_row(db, user_id)
    variant_id = s["goal_variant_id"]
    if not variant_id:
        raise LookupError("no goal yet")
    profile = engine.engine_profile(db, user_id)
    today = engine.today_for(db, user_id)
    state = build_state(kb(), profile, engine.events(db, user_id))
    required = required_levels(variant_id)
    variant = kb().variants[variant_id]
    finished = set(state.finished_at)
    cur = engine.current_plan(db, user_id)
    planned = cur["plan"].get("modules", {}) if cur else {}

    every = answers.all_answers(db, user_id)
    practice: dict[str, int] = {}  # answers that did not count, per topic
    tasks: dict[str, list[bool]] = {}  # hands-on results per topic, first full submits
    for a in every:
        if not a["counted"]:
            practice[a["topic_id"]] = practice.get(a["topic_id"], 0) + 1
        elif a["kind"] in ("practical", "written"):
            tasks.setdefault(a["topic_id"], []).append(a["correct"])
    taken = sets.finished_sets(db, user_id)

    def topic_row(t, req: int) -> dict[str, Any] | None:
        """One topic's row on the Mastery page, or None when the goal asks nothing of it that has a module."""
        mods = [m for m in kb().chain.get(t.topic_id, []) if m.level <= req]
        if req <= 0 or not mods:
            return None
        level = state.level(t.topic_id)
        ts = state.topics.get(t.topic_id)
        evidence = state.evidence.get(t.topic_id, [])
        status = ts.status if ts else "unknown"
        if ts is not None and ts.needs_refresh(today):
            status = "refresh"
        hands_on = len(bank.topic_questions(t.topic_id, "practical"))
        reason = state.why(t.topic_id)
        if status == "refresh":
            reason = f"Mastered, and its re-check fell due on {ts.due.strftime('%-d %b')}: one explain question confirms it"
        elif status == "mastered" and level < req:
            reason += ". Level 3 needs a hands-on task passed (\"prove it\", booked on the roadmap)" if hands_on else f". Level 3 needs an estimate of 0.98 (now {ts.estimate:.2f})"
        elif status == "unknown" and t.topic_id in state.weak_grade:
            reason = f"{state.weak_grade[t.topic_id]}: a weak pass, " + (
                "so a short test-out check confirms level 1" if t.topic_id in state.testing
                else "taken as level 1 on the roadmap" if t.topic_id in state.trusted
                else "so nothing is skipped"
            )
        return (
            {
                "topic_id": t.topic_id,
                "name": t.name,
                "required_level": req,
                "shown_level": level,
                "demonstrated": level >= req,
                "weak": t.topic_id in state.weak,
                "weak_grade": t.topic_id in state.weak_grade,
                "state": status,
                "state_label": STATE_LABEL[status],
                "basis": ts.basis if ts else None,
                "reason": reason,
                "gateway": t.topic_id in kb().gateway,
                "p": round(ts.estimate, 3) if ts else None,
                "band": band(ts),
                "items": ts.answers if ts else 0,
                "correct": ts.correct if ts else 0,
                "practice": practice.get(t.topic_id, 0),
                "mastered_at": ts.mastered_at.isoformat() if ts and ts.status == "mastered" and ts.mastered_at else None,
                "next_check": ts.due.date().isoformat() if ts and ts.due else None,
                "first_module_skipped": t.topic_id in state.skip_first,
                "hands_on": {"tasks": hands_on, "passed": bool(ts and ts.hands_on)},
                # every task of the topic that is not a quiz question: code, SQL, simulations, written answers
                "task_count": hands_on + len(bank.topic_questions(t.topic_id, "written")),
                # quiz questions: none means no Practise button on Mastery
                "quiz_count": len(bank.topic_questions(t.topic_id, "mcq")),
                "modules_total": len(mods),
                "modules_finished": sum(1 for m in mods if m.module_id in finished),
                "modules_left_minutes": sum(
                    planned[m.module_id].get("minutes", m.minutes) for m in mods if m.module_id in planned and m.module_id not in finished
                ),
                # docs/assessment/mastery-checks.md 2.4-2.7: what the student has shown (recognise, explain, do), a wrong answer
                # given as "certain" not yet put right, and how often their "certain" was right
                "shown_by": [k for k in SHOWN_ORDER if ts and k in ts.shown],
                "misconception": bool(ts and ts.misconception),
                "unverified": bool(ts and ts.unverified),
                "certain": {"answers": len(ts.certain), "right": sum(ts.certain)} if ts else {"answers": 0, "right": 0},
                "evidence": [
                    {"source": x["source"], "level": x["level"], "detail": x["detail"], "at": x.get("at")} for x in evidence
                ][-5:],
            }
        )

    skills = []
    total_w = sum(gs.necessity for gs in variant.skills.values()) or 1
    gap_sum, known_w = 0.0, 0.0
    for gs in sorted(variant.skills.values(), key=lambda g: (-g.necessity, g.skill_id)):
        topics = sorted((t for t in kb().topics.values() if t.skill_id == gs.skill_id), key=lambda t: t.order)
        rows = []
        shown_parts, any_evidence = [], False
        for t in topics:
            row = topic_row(t, required.get(t.topic_id, 0))
            if row is None:
                continue
            any_evidence |= bool(state.evidence.get(t.topic_id)) or t.topic_id in state.topics
            shown_parts.append(min(row["shown_level"], row["required_level"]) / row["required_level"])
            rows.append(row)
        if not rows:
            continue
        m_k = sum(shown_parts) / len(shown_parts) if any_evidence else None
        g_k = None if m_k is None else 1 - m_k
        w_k = gs.necessity / total_w
        if g_k is not None:
            gap_sum += w_k * g_k
            known_w += w_k
        rules = skill_rules(gs.skill_id, rows, state, tasks, sets.best(taken, "skill_quiz", gs.skill_id))
        passed = all(r["pass"] for r in rules)
        status = "unknown" if not any_evidence else "refresh" if passed and any(r["state"] == "refresh" for r in rows) else "mastered" if passed else "in_progress"
        skills.append(
            {
                "skill_id": gs.skill_id,
                "name": kb().skills.get(gs.skill_id, gs.skill_id),
                "importance": gs.importance,
                "necessity": gs.necessity,
                "required_level": gs.required_level,
                "weight": round(w_k, 3),
                "shown": None if m_k is None else round(m_k, 3),
                "gap": None if g_k is None else round(g_k, 3),
                "gap_band": gap_band(g_k),
                "status": status,
                "rules": rules,
                "can_take_quiz": rules[3]["id"] == "transfer" and rules[3]["label"].startswith("A timed quiz"),
                "topics_demonstrated": sum(1 for r in rows if r["demonstrated"]),
                "topics_mastered": sum(1 for r in rows if r["state"] in ("mastered", "refresh")),
                "topics_provisional": sum(1 for r in rows if r["state"] == "provisional"),
                "topics": rows,
                "modules_total": sum(r["modules_total"] for r in rows),
                "modules_finished": sum(r["modules_finished"] for r in rows),
                "minutes_left": sum(r["modules_left_minutes"] for r in rows),
            }
        )
    # Topics only the student's other goals need (strategy B15): shown apart, so the primary goal's readiness keeps
    # its meaning, but listed, so their progress is visible and circles can match on them. A shared topic
    # (docs/roadmap/shared-skills.md) that the primary goal also needs is already above, once.
    extra_req: dict[str, int] = {}
    for g in s.get("goals") or []:
        if g.get("variant_id") in kb().variants and g["variant_id"] != variant_id:
            for tid, lvl in required_levels(g["variant_id"]).items():
                if tid not in required:
                    extra_req[tid] = max(extra_req.get(tid, 0), lvl)
    other_rows = []
    for tid in sorted(extra_req, key=lambda x: (kb().topics[x].skill_id, kb().topics[x].order)):
        row = topic_row(kb().topics[tid], extra_req[tid])
        if row is not None:
            other_rows.append({**row, "skill_name": kb().skills.get(kb().topics[tid].skill_id, kb().topics[tid].skill_id)})
    # Topics the student has evidence on that no goal of theirs needs (they switched goal or dropped a track):
    # mastery is per topic and never lost, so it stays listed, measured against the topic's full chain.
    outside_rows = []
    for tid in sorted(state.topics, key=lambda x: (kb().topics[x].skill_id, kb().topics[x].order) if x in kb().topics else ("", 0)):
        if tid in required or tid in extra_req or tid not in kb().topics or not state.topics[tid].answers:
            continue
        top = max((m.level for m in kb().chain.get(tid, [])), default=0)
        row = topic_row(kb().topics[tid], top)
        if row is not None:
            outside_rows.append({**row, "skill_name": kb().skills.get(kb().topics[tid].skill_id, kb().topics[tid].skill_id)})

    unknown = [s["skill_id"] for s in skills if s["gap"] is None]
    # G is only claimed over the skills with evidence; the unknown ones are listed, not counted as zero
    overall = round(gap_sum / known_w, 3) if known_w else None

    must = [s for s in skills if s["importance"] == "MUST"]
    must_done = [s for s in must if s["status"] in ("mastered", "refresh")]
    credits = credit_checks(kb(), profile, today)
    broken = [c for c in credits if c["status"] in ("over", "under")]
    checks = [
        _rule("gap", "The gap to the goal is small", None if overall is None else overall < SMALL_GAP, "no skill tested yet" if overall is None else f"weighted gap {round(100 * overall)}%; small is under {round(100 * SMALL_GAP)}%"),
        _rule("unknown", "No skill is unknown", not unknown, "every skill has evidence" if not unknown else f"{len(unknown)} of {len(skills)} skills have no evidence yet"),
        _rule("skills", "Every must-have skill is mastered", len(must_done) == len(must), f"{len(must_done)} of {len(must)} must-have skills mastered"),
        _rule("rules", "The plan passes the academic rules", not broken and bool(cur), "credits are inside the institute's limits" if cur and not broken else "no roadmap yet" if not cur else f"{broken[0]['term_id']}: {broken[0]['credits']} credits, {'above' if broken[0]['status'] == 'over' else 'below'} the limit"),
        *sets.goal_bars(db, user_id, variant_id, every, taken),
    ]
    return {
        "goal": {"variant_id": variant_id, "name": variant.name},
        "today": today.isoformat(),
        "gap": overall,
        "gap_band": gap_band(overall),
        "unknown_skills": unknown,
        "skills": skills,
        "other_goal_topics": other_rows,
        "outside_goal_topics": outside_rows,
        "prerequisites": _prerequisites({r["topic_id"] for sk in skills for r in sk["topics"]}),
        "ready": {"ready": all(c["pass"] for c in checks), "passed": sum(1 for c in checks if c["pass"]), "total": len(checks), "checks": checks},
        "counts": {
            "counted": sum(1 for a in every if a["counted"]),
            "practice": sum(1 for a in every if not a["counted"]),
            "rechecks_due": sum(1 for s in skills for r in s["topics"] if r["state"] == "refresh"),
            "stuck": sum(1 for s in skills for r in s["topics"] if r["state"] == "stuck"),
            "misconceptions": sum(1 for s in skills for r in s["topics"] if r["misconception"]),
        },
        # how well the student judges what they know: of the answers they marked "certain", how many were right
        "confidence": {
            "certain": sum(r["certain"]["answers"] for s in skills for r in s["topics"]),
            "right": sum(r["certain"]["right"] for s in skills for r in s["topics"]),
        },
    }


# ---------------------------------------------------------------- skills over time (the Mastery page's "My skills")


def shown_by_skill(state: State, variant_id: str) -> dict[str, float | None]:
    """Each goal skill's share shown, as mastery() works it out: the mean over the skill's needed topics of
    min(level, required) / required. None when the skill has no evidence at all (unknown, never zero)."""
    required = required_levels(variant_id)
    out: dict[str, float | None] = {}
    for gs in kb().variants[variant_id].skills.values():
        parts, any_evidence = [], False
        for t in (t for t in kb().topics.values() if t.skill_id == gs.skill_id):
            req = required.get(t.topic_id, 0)
            if req <= 0 or not any(mod.level <= req for mod in kb().chain.get(t.topic_id, [])):
                continue
            any_evidence |= bool(state.evidence.get(t.topic_id)) or state.topics.get(t.topic_id) is not None
            parts.append(min(state.level(t.topic_id), req) / req)
        if parts:
            out[gs.skill_id] = round(sum(parts) / len(parts), 3) if any_evidence else None
    return out


def goal_gap(state: State, variant_id: str) -> dict[str, Any]:
    """The F-065 gap for any goal, from the same evidence (strategy B3: weigh an alternative goal fairly).
    Same arithmetic as mastery(): necessity-weighted, over the skills with evidence; unknown skills listed apart."""
    v = kb().variants[variant_id]
    shown = shown_by_skill(state, variant_id)
    known = {k: m for k, m in shown.items() if m is not None}
    w = {gs.skill_id: gs.necessity for gs in v.skills.values() if gs.skill_id in shown}
    known_w = sum(w[k] for k in known)
    g = round(sum(w[k] * (1 - m) for k, m in known.items()) / known_w, 3) if known_w else None
    largest = sorted(((w[k] * (1 - m), k) for k, m in known.items() if m < 1), reverse=True)[:3]
    return {
        "variant_id": variant_id,
        "name": v.name,
        "gap": g,
        "gap_band": gap_band(g),
        "unknown_skills": sorted(k for k, m in shown.items() if m is None),
        "largest_gaps": [{"skill": kb().skills.get(k, k), "shown": known[k], "necessity": w[k]} for _, k in largest],
    }


def compare(db: Conn, user_id: int, start: date | None = None, end: date | None = None) -> dict[str, Any]:
    """Every goal skill's share shown on two days, from the evidence up to the end of each day. Days are real dates:
    the first is onboarding (or the first roadmap) by default, the second today. Grades on the record count on
    both days; answers and finished modules count from the day they were given."""
    s = engine.settings_row(db, user_id)
    variant_id = s["goal_variant_id"]
    if not variant_id or variant_id not in kb().variants:
        raise LookupError("no goal yet")
    profile = engine.engine_profile(db, user_id)
    log = engine.events(db, user_id)
    row = db.execute(
        "SELECT u.onboarded_at, (SELECT min(created_at) FROM plans p WHERE p.user_id = u.id) AS first_plan FROM users u WHERE u.id = %s",
        (user_id,),
    ).fetchone()
    today = clock.real_today()
    began = (row and (row["onboarded_at"] or row["first_plan"])) or None
    earliest = min(began.date(), today) if began else today
    a = min(max(start or earliest, earliest), today)
    b = min(max(end or today, earliest), today)
    if a > b:
        a, b = b, a

    def on(day: date) -> dict[str, float | None]:
        upto = day.isoformat()
        return shown_by_skill(build_state(kb(), profile, [e for e in log if str(e.get("at", ""))[:10] <= upto]), variant_id)

    then, now = on(a), on(b)
    variant = kb().variants[variant_id]
    skills = [
        {
            "skill_id": gs.skill_id,
            "name": kb().skills.get(gs.skill_id, gs.skill_id),
            "importance": gs.importance,
            "from": then.get(gs.skill_id),
            "to": now.get(gs.skill_id),
        }
        for gs in sorted(variant.skills.values(), key=lambda g: (-g.necessity, g.skill_id))
        if gs.skill_id in now or gs.skill_id in then
    ]
    return {
        "goal": {"variant_id": variant_id, "name": variant.name},
        "earliest": earliest.isoformat(),
        "today": today.isoformat(),
        "from": a.isoformat(),
        "to": b.isoformat(),
        "skills": skills,
    }


# ---------------------------------------------------------------- several goals (strategy B15)


def goals_view(db: Conn, user_id: int) -> dict[str, Any]:
    """Readiness for every goal the student is working towards: the primary first, then the others by rank. Each
    carries the F-065 gap from the same evidence (mastery is per topic, so shared skills count for every goal),
    its own date, share and roadmap status, and its interest strength (api/interest.py, F-064)."""
    from api import interest

    s = engine.settings_row(db, user_id)
    primary = s["goal_variant_id"]
    if not primary or primary not in kb().variants:
        raise LookupError("no goal yet")
    others = sorted((g for g in s.get("goals") or [] if g.get("variant_id") in kb().variants and g["variant_id"] != primary), key=lambda g: g["rank"])
    primary_share = round(1 - sum(g["share"] for g in others), 3)
    hard = s["hard_date"].isoformat() if hasattr(s["hard_date"], "isoformat") else s["hard_date"]
    active = [(primary, hard, 0, primary_share)] + [(g["variant_id"], g["hard_date"], g["rank"], g["share"]) for g in others]
    state = student_state(db, user_id)
    cur = engine.current_plan(db, user_id)
    in_plan = {g["variant_id"]: g for g in (cur["plan"].get("goals") or [])} if cur else {}
    strength = interest.for_user(db, user_id)
    by_goal = {g["variant_id"]: g for g in strength["goals"]}
    mine = set(kb().variants[primary].skills)
    rows = []
    for vid, date_, rank, share in active:
        p = in_plan.get(vid)
        v = kb().variants[vid]
        rows.append(
            {
                **goal_gap(state, vid),
                "rank": rank,
                "primary": rank == 0,
                "hard_date": date_,
                "share": share,
                "shares_skills_with_primary": None if rank == 0 or not v.skills else round(len(mine & set(v.skills)) / len(v.skills), 2),
                "plan": None if p is None else {k: p[k] for k in ("status", "finish_date", "goal_minutes", "shortfall_minutes")},
                "interest": {k: by_goal[vid][k] for k in ("pi", "band")} if vid in by_goal else None,
            }
        )
    taken = {r["variant_id"] for r in rows}
    return {
        "goals": rows,
        "options": [
            {
                **goal_gap(state, v.variant_id),
                "shares_skills_with_primary": round(len(mine & set(v.skills)) / len(v.skills), 2) if v.skills else None,
                "interest": {k: by_goal[v.variant_id][k] for k in ("pi", "band")} if v.variant_id in by_goal else None,
            }
            for v in kb().variants.values()
            if v.variant_id not in taken
        ],
        "interest": {k: strength[k] for k in ("K", "leader", "last_pivot", "rules")},
    }
