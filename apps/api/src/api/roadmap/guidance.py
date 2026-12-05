"""Guidance-only goals (docs/guidance-goals/README.md): goals the buddy guides but does not track, such as UPSC, a
startup, MS abroad / PhD and MBA / CAT. They come from data/knowledge_base/guidance/ and are kept apart from
kb.variants: a guidance goal has no topics, modules or roadmap, so nothing that walks the variants sees one.

goals.json      each goal: its skill areas (with the tracked topics an area shares with a domain, if any), related
                catalogue courses, outside milestones, a weekly-hours band, and what the buddy can and cannot verify
resources.csv   curated links, each for one skill area or for a whole goal (`for` holds a skill id or a goal id)

The loader checks every course id against the catalogue and every topic id against kb.topics, so a guidance goal can
never point at something the knowledge base does not have.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .kb import KB

PREFIX = "guide:"
KINDS = ("exam", "application", "deadline", "season")
OFFICIAL = ("VERIFIED", "ASSUMED", "HEURISTIC")


@dataclass(frozen=True)
class GuidanceSkill:
    skill_id: str
    name: str
    area: str  # a paper or a group, e.g. "GS2", "Validate", "Tests"
    note: str  # why it has no links, or what to watch for
    tracked_topics: tuple[str, ...]  # topics of a domain that teach this area: those get real mastery


@dataclass(frozen=True)
class GuidanceCourse:
    course_id: str
    why: str
    status: str  # "assumed": mapped by hand from the course name, not from a syllabus


@dataclass(frozen=True)
class Milestone:
    milestone_id: str
    name: str
    kind: str
    start: date | None  # None: no date announced; `window` says when it usually falls
    end: date | None
    window: str
    official_status: str
    source_id: str
    as_of: date
    note: str

    def upcoming(self, today: date) -> bool:
        return self.start is None or (self.end or self.start) >= today


@dataclass(frozen=True)
class GuidanceResource:
    for_id: str  # a skill id, or the goal id for a goal-wide link
    rank: int
    name: str
    url: str
    kind: str  # video, playlist, course, book, reference, pdf, article, official
    provider: str
    source_id: str
    note: str


@dataclass(frozen=True)
class GuidanceGoal:
    goal_id: str
    name: str
    family: str
    description: str
    hours_low: int
    hours_high: int
    hours_note: str
    skills: tuple[GuidanceSkill, ...]
    courses: tuple[GuidanceCourse, ...]
    milestones: tuple[Milestone, ...]
    can_verify: tuple[str, ...]
    cannot_verify: tuple[str, ...]
    outside_help: tuple[str, ...]
    tracked_companions: tuple[str, ...]  # tracked goal ids (variant ids) worth keeping beside this one

    @property
    def tracked_topics(self) -> tuple[str, ...]:
        seen: dict[str, None] = {}
        for s in self.skills:
            for t in s.tracked_topics:
                seen[t] = None
        return tuple(seen)


def is_guidance(goal_id: str | None) -> bool:
    return bool(goal_id) and goal_id.startswith(PREFIX)


def _date(value: str | None, where: str) -> date | None:
    from .kb import KBError

    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise KBError("BAD_GUIDANCE", f"{where}: {value!r} is not a date") from None


def load_guidance(kb: KB, folder: Path) -> dict[str, GuidanceGoal]:
    """The guidance goals in `folder`, checked against the rest of the knowledge base. No folder: none."""
    from .kb import KBError, _meta, _rows

    path = folder / "goals.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text())
    kb.sources["guidance"] = " ".join(x for x in (raw.get("status"), raw.get("source")) if x)
    kb.source_meta["guidance"] = _meta(raw, "guidance/goals.json")

    def bad(msg: str) -> KBError:
        return KBError("BAD_GUIDANCE", msg)

    known_courses = set(kb.courses) | set(kb.minor_courses)
    goals: dict[str, GuidanceGoal] = {}
    for g in raw["goals"]:
        gid = g["id"]
        if not gid.startswith(PREFIX):
            raise bad(f"{gid}: a guidance goal id starts with {PREFIX!r}")
        if gid in goals:
            raise bad(f"{gid}: listed twice")
        skills = []
        for s in g["skills"]:
            unknown = [t for t in s.get("tracked_topics", []) if t not in kb.topics]
            if unknown:
                raise bad(f"{gid}/{s['id']}: unknown tracked topics {unknown}")
            skills.append(GuidanceSkill(s["id"], s["name"], s.get("area", ""), s.get("note", ""), tuple(s.get("tracked_topics", []))))
        if len({s.skill_id for s in skills}) != len(skills):
            raise bad(f"{gid}: a skill area is listed twice")
        courses = []
        for c in g.get("courses", []):
            if c["course_id"] not in known_courses:
                raise bad(f"{gid}: course {c['course_id']} is not in the catalogue")
            courses.append(GuidanceCourse(c["course_id"], c["why"], c.get("status", "assumed")))
        milestones = []
        for i, m in enumerate(g.get("milestones", [])):
            where = f"{gid} milestone {m.get('name')}"
            if m.get("kind") not in KINDS:
                raise bad(f"{where}: kind is one of {KINDS}")
            if m.get("official_status") not in OFFICIAL:
                raise bad(f"{where}: official_status is one of {OFFICIAL}")
            start, end = _date(m.get("start"), where), _date(m.get("end"), where)
            if start is None and not m.get("window"):
                raise bad(f"{where}: needs a start date or a window")
            if start and end and end < start:
                raise bad(f"{where}: ends before it starts")
            as_of = _date(m.get("as_of"), where)
            if as_of is None or not m.get("source_id"):
                raise bad(f"{where}: needs source_id and as_of")
            milestones.append(
                Milestone(
                    m.get("id") or f"{gid}#{i}", m["name"], m["kind"], start, end or start, m.get("window", ""),
                    m["official_status"], m["source_id"], as_of, m.get("note", ""),
                )
            )
        unknown_goals = [v for v in g.get("tracked_companions", []) if v not in kb.variants]
        if unknown_goals:
            raise bad(f"{gid}: unknown tracked companions {unknown_goals}")
        hours = g.get("hours_per_week") or {}
        if not g.get("cannot_verify"):
            raise bad(f"{gid}: cannot_verify is required: it is what the buddy must say")
        goals[gid] = GuidanceGoal(
            gid, g["name"], g.get("family", ""), g.get("description", ""),
            int(hours.get("low", 0)), int(hours.get("high", 0)), hours.get("note", ""),
            tuple(skills), tuple(courses), tuple(milestones),
            tuple(g.get("can_verify", [])), tuple(g["cannot_verify"]), tuple(g.get("outside_help", [])),
            tuple(g.get("tracked_companions", [])),
        )

    resources: dict[str, list[GuidanceResource]] = {}
    targets = set(goals) | {s.skill_id for g in goals.values() for s in g.skills}
    for r in _rows(folder / "resources.csv"):
        if r["for"] not in targets:
            raise bad(f"resources.csv: {r['for']!r} is neither a guidance goal nor one of their skill areas")
        if not r["url"].startswith("https://") and not r["url"].startswith("http://"):
            raise bad(f"resources.csv: {r['url']!r} is not a link")
        if not r.get("source_id"):
            raise bad(f"resources.csv: {r['url']} has no source_id")
        resources.setdefault(r["for"], []).append(
            GuidanceResource(r["for"], int(r.get("rank") or 0), r["name"], r["url"], r.get("kind", ""), r.get("provider", ""), r["source_id"], r.get("note", ""))
        )
    for rows in resources.values():
        rows.sort(key=lambda x: (x.rank, x.name))
    kb.guidance_resources = resources
    return goals


def exam_breaks(goal: GuidanceGoal, today: date) -> list[dict[str, str]]:
    """The goal's dated exams still ahead, as `add_break` arguments (kind exam): the student accepts them as a card.
    Only official (VERIFIED) dates: an expected date is never put in the calendar."""
    out = []
    for m in goal.milestones:
        if m.kind == "exam" and m.official_status == "VERIFIED" and m.start and (m.end or m.start) >= today:
            out.append({"kind": "exam", "reason": m.name[:80], "from": m.start.isoformat(), "to": (m.end or m.start).isoformat()})
    return out


def next_milestone(goal: GuidanceGoal, today: date) -> Milestone | None:
    dated = sorted((m for m in goal.milestones if m.start and (m.end or m.start) >= today), key=lambda m: m.start)
    return dated[0] if dated else None


def days_until(m: Milestone, today: date) -> int | None:
    return None if m.start is None else (m.start - today).days


__all__ = [
    "PREFIX", "GuidanceGoal", "GuidanceSkill", "GuidanceCourse", "GuidanceResource", "Milestone",
    "is_guidance", "load_guidance", "exam_breaks", "next_milestone", "days_until",
]
