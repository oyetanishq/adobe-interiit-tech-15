"""Mastery: what the student has shown per topic and skill, against what their goal needs.

Two separate signals, as the brief asks:
- "completed": modules finished (exposure only, never mastery)
- "demonstrated": the level the engine accepts from grades and scored evidence, plus a BKT estimate
  per topic from every graded answer (handoff F-005/F-011).
The goal gap follows handoff F-065: missing evidence is UNKNOWN, never zero.
"""

from __future__ import annotations

from typing import Any

from api.roadmap.state import build_state

from api import engine
from api.engine import Conn, kb

# F-005 parameters: prior, slip, guess, learn
P0, SLIP, GUESS, LEARN = 0.20, 0.10, 0.20, 0.10
P0_WITH_GRADE = 0.45  # a course grade is official but only sets a starting estimate


def bkt(p: float, correct: bool) -> float:
    if correct:
        q = p * (1 - SLIP) / (p * (1 - SLIP) + (1 - p) * GUESS)
    else:
        q = p * SLIP / (p * SLIP + (1 - p) * (1 - GUESS))
    return q + (1 - q) * LEARN


def band(p: float | None, items: int) -> str:
    if p is None:
        return "UNKNOWN"
    if p < 0.40:
        return "LOW"
    if p < 0.80:
        return "DEVELOPING"
    return "READY" if items >= 3 else "PROVISIONAL"


def gap_band(g: float | None) -> str:
    if g is None:
        return "UNKNOWN"
    return "LARGE" if g >= 0.5 else "MODERATE" if g >= 0.2 else "SMALL"


def required_levels(variant_id: str) -> dict[str, int]:
    v = kb().variants[variant_id]
    out = {}
    for t in kb().topics.values():
        gs = v.skills.get(t.skill_id)
        if gs is not None:
            out[t.topic_id] = v.topic_levels.get(t.topic_id, gs.required_level)
    return out


def topic_estimates(db: Conn, user_id: int, grade_topics: set[str]) -> dict[str, dict[str, Any]]:
    rows = db.execute(
        "SELECT topic_id, correct, score, kind, context, created_at FROM attempts "
        "WHERE user_id = %s AND status = 'graded' AND context <> 'run' ORDER BY id",  # editor runs are not evidence
        (user_id,),
    ).fetchall()
    est: dict[str, dict[str, Any]] = {}
    for r in rows:
        e = est.setdefault(r["topic_id"], {"p": P0_WITH_GRADE if r["topic_id"] in grade_topics else P0, "items": 0, "correct": 0})
        ok = bool(r["correct"]) if r["correct"] is not None else (r["score"] or 0) >= 0.7
        e["p"] = bkt(e["p"], ok)
        e["items"] += 1
        e["correct"] += int(ok)
        e["last"] = r["created_at"].isoformat()
    return est


def mastery(db: Conn, user_id: int) -> dict[str, Any]:
    s = engine.settings_row(db, user_id)
    variant_id = s["goal_variant_id"]
    if not variant_id:
        raise LookupError("no goal yet")
    profile = engine.engine_profile(db, user_id)
    state = build_state(kb(), profile, engine.events(db, user_id))
    required = required_levels(variant_id)
    variant = kb().variants[variant_id]
    grade_topics = {t for t, ev in state.evidence.items() if any(x["source"] == "grade" for x in ev)}
    est = topic_estimates(db, user_id, grade_topics)
    finished = set(state.finished_at)
    cur = engine.current_plan(db, user_id)
    planned = cur["plan"].get("modules", {}) if cur else {}

    skills = []
    total_w = sum(gs.necessity for gs in variant.skills.values()) or 1
    gap_sum, known_w = 0.0, 0.0
    for gs in sorted(variant.skills.values(), key=lambda g: (-g.necessity, g.skill_id)):
        topics = sorted((t for t in kb().topics.values() if t.skill_id == gs.skill_id), key=lambda t: t.order)
        rows = []
        shown_parts, any_evidence = [], False
        for t in topics:
            req = required.get(t.topic_id, 0)
            if req <= 0:
                continue
            mods = [m for m in kb().chain.get(t.topic_id, []) if m.level <= req]
            if not mods:
                continue
            level = state.level(t.topic_id)
            e = est.get(t.topic_id)
            evidence = state.evidence.get(t.topic_id, [])
            has_ev = bool(evidence) or e is not None
            any_evidence |= has_ev
            shown_parts.append(min(level, req) / req)
            p = e["p"] if e else (P0_WITH_GRADE if t.topic_id in grade_topics else None)
            rows.append(
                {
                    "topic_id": t.topic_id,
                    "name": t.name,
                    "required_level": req,
                    "shown_level": level,
                    "demonstrated": level >= req,
                    "weak": t.topic_id in state.weak,
                    "p": round(p, 3) if p is not None else None,
                    "band": band(p, e["items"] if e else 0),
                    "items": e["items"] if e else 0,
                    "correct": e["correct"] if e else 0,
                    "modules_total": len(mods),
                    "modules_finished": sum(1 for m in mods if m.module_id in finished),
                    "modules_left_minutes": sum(
                        planned[m.module_id].get("minutes", m.minutes) for m in mods if m.module_id in planned and m.module_id not in finished
                    ),
                    "evidence": [
                        {"source": x["source"], "level": x["level"], "detail": x["detail"], "at": x.get("at")} for x in evidence
                    ][-5:],
                }
            )
        if not rows:
            continue
        m_k = sum(shown_parts) / len(shown_parts) if any_evidence else None
        g_k = None if m_k is None else 1 - m_k
        w_k = gs.necessity / total_w
        if g_k is not None:
            gap_sum += w_k * g_k
            known_w += w_k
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
                "topics_demonstrated": sum(1 for r in rows if r["demonstrated"]),
                "topics": rows,
                "modules_total": sum(r["modules_total"] for r in rows),
                "modules_finished": sum(r["modules_finished"] for r in rows),
                "minutes_left": sum(r["modules_left_minutes"] for r in rows),
            }
        )
    unknown = [s["skill_id"] for s in skills if s["gap"] is None]
    # G is only claimed over the skills with evidence; the unknown ones are listed, not counted as zero
    overall = round(gap_sum / known_w, 3) if known_w else None
    return {
        "goal": {"variant_id": variant_id, "name": variant.name},
        "gap": overall,
        "gap_band": gap_band(overall),
        "unknown_skills": unknown,
        "skills": skills,
    }
