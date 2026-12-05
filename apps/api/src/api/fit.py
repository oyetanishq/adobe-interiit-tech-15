"""Goal fit of an elective or a Studio item, and the weekly workload of a semester draft (strategy B10; handoff
F-041 and F-042). Pure arithmetic first, then the helpers that read the catalogue. Nothing here is stored.

Goal fit (F-041, weighted by the remaining gap)
    w_k  the goal skill's necessity, normalised so the goal's skills sum to 1 (goals.json)
    s_ek how much of skill k the course covers, 0-1: the mean, over the skill's needed topics, of
         min(course level, needed level) / needed level (0 for a topic it doesn't teach). Partial credit by level
         ratio, the same rule api/mastery.shown_by_skill uses for what a student has shown.
    g_k  the student's remaining gap, 1 - m_k (m_k from mastery.shown_by_skill; unknown counts as the whole gap)

    A_e = sum_k w_k s_ek g_k / sum_k w_k g_k

    The share of what is still left for the goal that the course works on. With no evidence (every g_k = 1) it is
    F-041's sum_k w_k s_ek, so the handoff's example still gives 0.60. A skill the student has mastered adds nothing,
    so a course is rewarded for closing the remaining gap, not for touching many goal topics. It is the same
    formula as the Opportunities page's goal fit (api/opportunity_fit.py), which is the case s_ek in {0, 1}; Studio
    uses that case (item_fit). Bands: HIGH >= 0.75, MEDIUM 0.45-0.75, LOW < 0.45.

    INSUFFICIENT_DATA (F-041): when the course has no syllabus mapping at all, or more than 20% of the goal's weight
    is in skills no course in the catalogue maps (data/knowledge_base/course_topics.csv). Otherwise the skills the
    catalogue never maps are left out of both sums and reported as `missing_weight`.

    A minor or double major (programme_fit) takes its courses together, each topic at its highest level, and is
    scored over the whole goal: the skills the catalogue never maps stay in the sums with s_ek = 0, so the score is a
    lower bound, and the why gives their share. Otherwise most goals (36-75% of an SDE goal's weight is unmapped)
    would leave every programme unscored.

Workload (F-042)
    h_j  weekly independent hours of course j, an estimate from its L-T-P: 2 per lecture hour and 1 per tutorial
         hour (labs are done in class). It is the catalogue's own credit rule, credits = 3L + 2T + P, less the
         L + T + P hours in class.
    C    the study hours a week the student set (learner_settings.weekday_minutes)

    rho = (1 + 0.20) sum_j h_j / C. LOW LOAD rho <= 0.80, WATCH 0.80-1, OVER CAPACITY > 1; UNKNOWN when a course's
    L-T-P or C is missing; C = 0 is OVER CAPACITY with work and NONE without. Grade distributions are never used
    here. A course-planning tool that exposed them led students to lower grades (Chaturapruek et al. 2018); Semester
    Planning's course details show them all the same, at the product owner's request (api/course_insights.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

HIGH, MEDIUM = 0.75, 0.45
MAX_UNMAPPED = 0.20
BUFFER = 0.20
LOW_LOAD, WATCH = 0.80, 1.0


@dataclass(frozen=True)
class Skill:
    skill_id: str
    name: str
    weight: float  # w_k, normalised over the goal's skills
    gap: float | None  # 1 - m_k; None when nothing has been tested (counts as the whole gap)
    mapped: bool = True  # some course in the catalogue covers it


def band(score: float) -> str:
    return "HIGH" if score >= HIGH else "MEDIUM" if score >= MEDIUM else "LOW"


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def gap_weighted(skills: Iterable[Skill], coverage: dict[str, float]) -> dict[str, Any]:
    """A = sum w s g / sum w g over the mapped skills, with each skill's share of the score, largest first."""
    rows = [k for k in skills if k.mapped]
    left = {k.skill_id: k.weight * (1.0 if k.gap is None else k.gap) for k in rows}
    total = sum(left.values())
    parts = {k.skill_id: left[k.skill_id] * max(0.0, min(1.0, coverage.get(k.skill_id, 0.0))) for k in rows}
    score = sum(parts.values()) / total if total > 0 else 0.0
    names = {k.skill_id: k.name for k in rows}
    top = sorted((sid for sid, p in parts.items() if p > 0), key=lambda sid: (-parts[sid], sid))
    return {
        "score": score,
        "left": total,
        "contributions": [{"skill_id": sid, "name": names[sid], "share": round(parts[sid] / total, 3)} for sid in top],
    }


def _result(score: float | None, status: str, missing: float, contributions: list[dict[str, Any]], why: str) -> dict[str, Any]:
    return {
        "score": None if score is None else round(score, 3),
        "band": status,
        "missing_weight": round(missing, 3),
        "reasons": contributions[:2],
        "why": why,
    }


def elective_fit(skills: list[Skill], coverage: dict[str, float], has_syllabus: bool) -> dict[str, Any]:
    """F-041 for one course: score, band, the weight left out, and the two skills that give most of the score."""
    if not skills:
        return _result(None, "INSUFFICIENT_DATA", 1.0, [], "Set a goal on your roadmap to see how this course fits it.")
    missing = sum(k.weight for k in skills if not k.mapped)
    if not has_syllabus:
        return _result(None, "INSUFFICIENT_DATA", 1.0, [], "No syllabus is on file for this course yet, so its fit to your goal can't be worked out.")
    if missing > MAX_UNMAPPED:
        return _result(
            None,
            "INSUFFICIENT_DATA",
            missing,
            [],
            f"The course catalogue covers only {round(100 * (1 - missing))}% of your goal's skills, so fit isn't scored.",
        )
    out = gap_weighted(skills, coverage)
    top = out["contributions"][:2]
    if out["left"] <= 0:
        why = "You've already shown every skill of your goal this could build."
    elif not top:
        why = "It doesn't teach the skills your goal still needs."
    else:
        why = f"Covers {round(100 * out['score'])}% of what's left for your goal, mostly through {_join([c['name'] for c in top])}."
    return _result(out["score"], band(out["score"]), missing, out["contributions"], why)


def item_fit(skills: list[Skill], uses: Iterable[str]) -> dict[str, Any] | None:
    """Studio: the share of the remaining gap in the goal skills an item uses (coverage 1 for each, else 0), as the
    Opportunities page's goal fit works it out. None with no goal."""
    if not skills:
        return None
    used = set(uses)
    out = gap_weighted([Skill(k.skill_id, k.name, k.weight, k.gap) for k in skills], {k.skill_id: 1.0 for k in skills if k.skill_id in used})
    top = out["contributions"][:2]
    if out["left"] <= 0:
        why = "You've already shown every goal skill this uses."
    elif not top:
        why = "It doesn't use the skills your goal still needs."
    else:
        why = f"Builds {_join([c['name'] for c in top])}: {round(100 * out['score'])}% of what's left for your goal."
    return _result(out["score"], band(out["score"]), 0.0, out["contributions"], why)


# ---------------------------------------------------------------- workload


def weekly_hours(ltp: str | None) -> float | None:
    """Weekly independent hours from 'L-T-P': 2L + T. None when the L-T-P isn't known."""
    parts = (ltp or "").split("-")
    if len(parts) != 3:
        return None
    try:
        lec, tut, _lab = (float(p.strip()) for p in parts)
    except ValueError:
        return None
    return 2 * lec + tut


def workload(courses: list[tuple[str, float | None]], capacity: float | None) -> dict[str, Any]:
    """F-042 for a draft: (course id, weekly hours) pairs against C study hours a week."""
    missing = [cid for cid, h in courses if h is None]
    hours = sum(h for _, h in courses if h is not None)
    load = (1 + BUFFER) * hours
    if missing or capacity is None:
        status, ratio = "UNKNOWN", None
    elif capacity <= 0:
        status, ratio = ("OVER CAPACITY" if load > 0 else "NONE"), None
    else:
        ratio = load / capacity
        status = "LOW LOAD" if ratio <= LOW_LOAD else "WATCH" if ratio <= WATCH else "OVER CAPACITY"
    return {
        "status": status,
        "ratio": None if ratio is None else round(ratio, 2),
        "hours": round(load, 1),
        "course_hours": round(hours, 1),
        "capacity_hours": None if capacity is None else round(capacity, 1),
        "buffer": BUFFER,
        "courses": [{"course_id": cid, "hours": h} for cid, h in courses],
        "missing": missing,
        "estimate": True,
    }


# ---------------------------------------------------------------- the catalogue and the student


def goal_skills(variant_id: str | None, shown: dict[str, float | None]) -> list[Skill]:
    """The goal's skills with normalised weights, the student's remaining gap, and whether the catalogue maps them."""
    from api.engine import kb

    v = kb().variants.get(variant_id) if variant_id else None
    if v is None:
        return []
    total = sum(gs.necessity for gs in v.skills.values()) or 1
    covered = _catalogue_skills(variant_id)
    return [
        Skill(
            gs.skill_id,
            kb().skills.get(gs.skill_id, gs.skill_id),
            gs.necessity / total,
            None if shown.get(gs.skill_id) is None else 1 - shown[gs.skill_id],
            gs.skill_id in covered,
        )
        for gs in sorted(v.skills.values(), key=lambda g: (-g.necessity, g.skill_id))
    ]


def _needed_by_skill(variant_id: str) -> dict[str, dict[str, int]]:
    from api.engine import kb
    from api.mastery import needed_topics

    out: dict[str, dict[str, int]] = {}
    for t, req in needed_topics(variant_id).items():
        if t in kb().topics and req > 0:
            out.setdefault(kb().topics[t].skill_id, {})[t] = req
    return out


def _catalogue_skills(variant_id: str) -> set[str]:
    """Goal skills some course in the catalogue teaches at least one needed topic of."""
    from api.engine import kb

    taught = {t for covered in kb().course_topics.values() for t in covered}
    return {sid for sid, topics in _needed_by_skill(variant_id).items() if any(t in taught for t in topics)}


def coverage(course_topics: dict[str, int], needed: dict[str, dict[str, int]]) -> dict[str, float]:
    """s_ek per skill: mean over its needed topics of min(course level, needed) / needed."""
    return {
        sid: sum(min(course_topics.get(t, 0), req) / req for t, req in topics.items()) / len(topics)
        for sid, topics in needed.items()
        if topics
    }


def course_fit(course_id: str, variant_id: str | None, skills: list[Skill]) -> dict[str, Any]:
    from api.engine import kb

    covered = kb().course_topics.get(course_id, {})
    needed = _needed_by_skill(variant_id) if variant_id and variant_id in kb().variants else {}
    return elective_fit(skills, coverage(covered, needed), bool(covered))


def programme_fit(course_ids: Iterable[str], variant_id: str | None, skills: list[Skill]) -> dict[str, Any]:
    """F-041 for a minor or double major (api/pathways.py): its courses taken together (catalogue courses, or courses
    taught only for it, KB.minor_courses), each topic at the highest level any of them teaches it. Unlike one elective it is scored over the whole goal even when the catalogue maps few of the
    goal's skills: a skill no course on file teaches counts as not covered (a lower bound), and the why says how much
    of the goal that is. Unscored only with no goal or no course with a syllabus."""
    from api.engine import kb

    if not skills:
        return _result(None, "INSUFFICIENT_DATA", 1.0, [], "Set a goal on your roadmap to see how this fits it.")
    covered: dict[str, int] = {}
    for cid in course_ids:
        for t, lvl in (kb().course_topics.get(cid) or kb().minor_courses.get(cid, {}).get("topics") or {}).items():
            covered[t] = max(covered.get(t, 0), lvl)
    if not covered:
        return _result(None, "INSUFFICIENT_DATA", 1.0, [], "None of its courses has a syllabus in the catalogue yet, so its fit to your goal can't be worked out.")
    needed = _needed_by_skill(variant_id) if variant_id and variant_id in kb().variants else {}
    cov = coverage(covered, needed)
    # skills no course on file teaches: none in the catalogue, none taught only for a minor
    minors_teach = coverage({t: 1 for c in kb().minor_courses.values() for t in c.get("topics", {})}, needed)
    missing = sum(k.weight for k in skills if not k.mapped and not minors_teach.get(k.skill_id))
    out = gap_weighted([Skill(k.skill_id, k.name, k.weight, k.gap) for k in skills], cov)
    top = out["contributions"][:2]
    if out["left"] <= 0:
        why = "You've already shown every skill of your goal."
    elif not top:
        why = "Its courses don't teach the skills your goal still needs."
    else:
        why = f"Covers {round(100 * out['score'])}% of what's left for your goal, mostly through {_join([c['name'] for c in top])}."
    if missing > 0 and out["left"] > 0:
        why += f" {round(100 * missing)}% of your goal is in skills no course on file teaches, counted as not covered."
    return _result(out["score"], band(out["score"]), missing, out["contributions"], why)


def student_skills(db: Any, user_id: int, variant_id: str | None) -> list[Skill]:
    """goal_skills() with the student's evidence; every gap unknown when the state can't be built."""
    from api.mastery import shown_by_skill, student_state

    if not variant_id:
        return []
    try:
        shown = shown_by_skill(student_state(db, user_id), variant_id)
    except LookupError:
        shown = {}
    return goal_skills(variant_id, shown)
