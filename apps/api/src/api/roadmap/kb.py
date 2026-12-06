"""Load and validate the seed files, and derive the module-level prerequisite graph."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .evidence import GATEWAY_DEPENDENTS
from .policy import class_of, load_policy


class KBError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class Topic:
    topic_id: str
    skill_id: str
    name: str
    level: int
    order: int


@dataclass(frozen=True)
class Module:
    module_id: str
    topic_id: str
    title: str
    level: int
    minutes: int
    order: int
    also_topics: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    status: str = "draft"


@dataclass(frozen=True)
class TopicEdge:
    """To start `dst` you need `src` up to `level`. These edges block."""

    src: str
    dst: str
    level: int
    status: str = "draft"


@dataclass(frozen=True)
class GoalSkill:
    skill_id: str
    importance: str
    required_level: int
    necessity: int


@dataclass(frozen=True)
class Variant:
    variant_id: str
    name: str
    skills: dict[str, GoalSkill]
    topic_levels: dict[str, int]
    # a domain goal (tracks.py) names its topics: only these count, not every topic of its skills
    only_topics: frozenset[str] | None = None
    # ... and the stage each topic is learned in: 0 for the always-on track, then each track in the order the
    # student added it, then single added topics. It comes before the skill's rank when the plan is ordered.
    stages: dict[str, int] | None = None
    # ... and how necessary each of its topics is (0-100), from the importance its tracks give their targets
    # (tracks.py). A topic not listed here takes its skill's necessity, as in a fixed goal.
    topic_necessity: dict[str, int] | None = None

    def necessity(self, topic: "Topic") -> int:
        """How necessary a topic is for this goal: the topic's own value when the goal sets one, else its skill's."""
        if self.topic_necessity is not None and topic.topic_id in self.topic_necessity:
            return self.topic_necessity[topic.topic_id]
        return self.skills[topic.skill_id].necessity

    def required(self, topic: "Topic") -> int | None:
        """The level this goal needs in a topic, or None when the goal does not need the topic."""
        if self.only_topics is not None and topic.topic_id not in self.only_topics:
            return None
        gs = self.skills.get(topic.skill_id)
        if gs is None:
            return None
        return self.topic_levels.get(topic.topic_id, gs.required_level)


@dataclass(frozen=True)
class Track:
    track_id: str
    name: str
    description: str
    always_on: bool
    targets: tuple[str, ...]  # topic ids
    # targets that are not must-haves for the track: (topic id, "SHOULD" | "COULD"). Any other target is MUST.
    importance: tuple[tuple[str, str], ...] = ()

    def importance_of(self, topic_id: str) -> str:
        return dict(self.importance).get(topic_id, "MUST")


@dataclass(frozen=True)
class GoalTopic:
    """One topic a career goal names itself (goals.json `topics`): how necessary it is, the level it needs (None: the
    topic's own), and the evidence for it (why, and the job posting or syllabus it comes from)."""

    importance: str
    level: int | None = None
    why: str = ""
    source: str = ""


@dataclass(frozen=True)
class Goal:
    """A career goal of a domain (data/knowledge_base/domains/<id>/goals.json, docs/roadmap/career-goals.md): what a student picks in
    onboarding. Its topics come from whole tracks, from skills up to a level, and from single topics, less the
    excluded ones; tracks stay available as add-ons on top of it."""

    goal_id: str
    name: str
    description: str
    tracks: tuple[str, ...] = ()
    skills: tuple[tuple[str, str, int], ...] = ()  # (skill id, importance, highest topic level taken)
    topics: dict[str, GoalTopic] = field(default_factory=dict)
    exclude: tuple[str, ...] = ()
    suggested_tracks: tuple[str, ...] = ()


@dataclass(frozen=True)
class Domain:
    """A big area a student picks (data/knowledge_base/domains/<id>/): its tracks, in the file's order, and its career goals."""

    domain_id: str
    name: str
    tracks: dict[str, Track]
    goals: dict[str, Goal] = field(default_factory=dict)

    @property
    def base(self) -> str:
        return next(t.track_id for t in self.tracks.values() if t.always_on)


@dataclass(frozen=True)
class Resource:
    """Where to learn a module: a course section, a chapter, a video. `format` is what the student's picks rank by."""

    unit_id: str
    module_id: str
    name: str
    kind: str
    format: str
    section: str
    url: str
    minutes: int | None
    difficulty: str
    confidence: str
    primary: bool
    from_domain: str = ""  # the domain whose course list it came from: a shared topic's resources mix several


@dataclass(frozen=True)
class Course:
    course_id: str
    programme: str
    semester: int
    name: str
    credits: int
    ltp: str = ""  # lecture-tutorial-practical hours per week
    # core: everyone takes it | slot: an elective slot | option: a course that can fill a slot
    # honours, conditional: taken only when the profile says so | activity, summer: no self-study share
    kind: str = "core"
    slots: tuple[str, ...] = ()  # for an option: the slots it can fill
    streams: tuple[str, ...] = ()


@dataclass(frozen=True)
class Unit:
    course_id: str
    unit_id: str
    title: str
    minutes: int
    order: int
    before_midsem: bool


@dataclass(frozen=True)
class Term:
    term_id: str
    teaching_start: date
    teaching_end: date
    midsem: tuple[date, date]
    endsem: tuple[date, date]
    recess: tuple[tuple[date, date], ...]
    no_class_days: frozenset[date]
    season: str = "odd"  # odd or even: which semesters run in this term

    @property
    def end(self) -> date:
        return self.endsem[1]


@dataclass
class KB:
    skills: dict[str, str]
    topics: dict[str, Topic]
    modules: dict[str, Module]
    edges: list[TopicEdge]
    variants: dict[str, Variant]
    courses: dict[str, Course]
    course_topics: dict[str, dict[str, int]]
    units: dict[str, list[Unit]]
    terms: list[Term]
    holidays: frozenset[date]
    policy: dict
    # derived
    chain: dict[str, list[Module]] = field(default_factory=dict)
    prereqs: dict[str, tuple[str, ...]] = field(default_factory=dict)
    dependents: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # institute rules (seed/rules.json): the grade scale and credit limits. policy.json holds the engine's own numbers
    rules: dict = field(default_factory=dict)
    # Acads and Calendar (docs/fork-redesign Phase 5). Each comes from an optional file, placeholder data for now:
    # extra facts about a course (department, description, placeholder) from open_electives.json,
    course_meta: dict[str, dict] = field(default_factory=dict)
    # weekly class sessions per course or elective slot (timetable.json): [{day, start, end, kind}],
    timetable: dict[str, list[dict]] = field(default_factory=dict)
    # minors and double majors (minors.json), each with the ids of its courses
    minors: list[dict] = field(default_factory=list)
    # courses taught only for a minor or double major (minors.json's own `courses`): name, department, credits, ltp,
    # description and topics. Kept out of the catalogue, so they change neither enrolment nor an elective's fit
    minor_courses: dict[str, dict] = field(default_factory=dict)
    # what each holiday is (calendar.json's `holidays`): date -> [{name, official, tentative}], two on a day when two
    # holidays fall together. A holiday given as a bare date has no entry
    holiday_names: dict[date, list[dict]] = field(default_factory=dict)
    # each academic seed file's own `status` line (open_electives, timetable, minors), kept so the app can say where
    # a rule comes from (api/eligibility.provenance); rules.json keeps its status inside `rules`
    sources: dict[str, str] = field(default_factory=dict)
    # the optional freshness and validity fields of each academic file's status block (strategy B16, F-049):
    # valid_from, valid_to, checked (dates), version, superseded_by, conflict. Keys: open_electives, timetable, minors,
    # calendar, rules. Today's files carry none of them, so every rule is undated; the calendar's validity window
    # falls back to the span of its own terms. Nested blocks (rules.grades, a credit-limit row) keep theirs in place.
    source_meta: dict[str, dict] = field(default_factory=dict)
    # gateway topics: three or more topics depend on them, so they are held to the higher mastery bar
    gateway: frozenset[str] = frozenset()
    # topics the question bank has a hands-on task for (set by the caller; the seed does not know the bank)
    hands_on: frozenset[str] = frozenset()
    # topics the bank has a written or hands-on item for: only these need one passed before mastery (produce rule)
    produce: frozenset[str] = frozenset()
    # topics with only multiple-choice questions: no way to show more than recognising, so the 0.98 bar applies
    mcq_only: frozenset[str] = frozenset()
    # topics with enough multiple-choice questions for a test-out check after a passed course (set by the caller)
    checkable: frozenset[str] = frozenset()
    # the domains a student can pick, their resources per module, and each topic's one-line description
    domains: dict[str, Domain] = field(default_factory=dict)
    resources: dict[str, list[Resource]] = field(default_factory=dict)
    topic_text: dict[str, str] = field(default_factory=dict)
    topic_domain: dict[str, str] = field(default_factory=dict)  # topic id -> the domain it came from
    # guidance-only goals (guidance/goals.json, api/roadmap/guidance.py): goals the buddy guides but does not track.
    # Never in `variants`. Their curated links by skill area or goal id
    guidance: dict = field(default_factory=dict)
    guidance_resources: dict = field(default_factory=dict)
    # shared topics (docs/roadmap/shared-skills.md): folders marked "shared" in domain.json (today only `core`). Their
    # topics belong to every domain: a domain's tracks and prerequisites may name them, and nobody picks them.
    shared_domains: frozenset[str] = frozenset()
    # old topic or module id -> the id that replaced it (core/aliases.csv). Ids stored before a merge (answers,
    # plans, goal ids) still resolve through this; nothing in the catalogue itself may use an old id.
    aliases: dict[str, str] = field(default_factory=dict)
    # topic -> topics that teach something close to it (core/related.csv, both directions). Mastering one gives a
    # head start on the other (roadmap/state.py), and circles match on them with a lower weight (api/circles.py).
    related: dict[str, frozenset[str]] = field(default_factory=dict)
    # course prerequisites (course_links.json, or the course_links table): course -> the courses to pass first, and
    # the file's line on where they come from
    course_links: dict[str, list[str]] = field(default_factory=dict)
    course_links_status: str = ""
    # the catalogue's generation when it came from the database (docs/data-control/README.md), else None. The facts
    # an admin edits beyond the Course fields (department, description, objectives, mode, mapping_status) are in course_meta
    generation: int | None = None

    def resolve(self, ident: str) -> str:
        """The current id for a topic or module id: the id itself, or what replaced it after a merge."""
        return self.aliases.get(ident, ident)

    def in_domain(self, topic_id: str, domain: str) -> bool:
        """Can a goal in `domain` name this topic: one of the domain's own, or a shared one."""
        owner = self.topic_domain.get(topic_id)
        return owner == domain or (owner is not None and owner in self.shared_domains)

    def domain_modules(self, domain: str) -> list[str]:
        return [mid for mid, m in self.modules.items() if self.in_domain(m.topic_id, domain)]

    def last_module_up_to(self, topic_id: str, level: int) -> Module | None:
        best = None
        for m in self.chain.get(topic_id, []):
            if m.level <= level:
                best = m
        return best


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        reader = csv.reader(f, skipinitialspace=True)
        header = [c.strip() for c in next(reader)]
        return [dict(zip(header, [c.strip() for c in row])) for row in reader if any(c.strip() for c in row)]


def _split(value: str) -> tuple[str, ...]:
    return tuple(v.strip() for v in value.split(";") if v.strip())


def _d(value: str) -> date:
    return date.fromisoformat(value)


def _span(pair) -> tuple[date, date]:
    return (_d(pair[0]), _d(pair[1]))


def _holidays(rows: list) -> tuple[frozenset[date], dict[date, list[dict]]]:
    """calendar.json's holidays: a bare date, or {date, name, official, tentative}. official: from the government's
    published list; tentative: the date turns on moon sighting, or the calendars it was taken from disagree."""
    days: set[date] = set()
    names: dict[date, list[dict]] = {}
    for row in rows:
        if isinstance(row, str):
            days.add(_d(row))
            continue
        if not isinstance(row, dict) or not row.get("date") or not str(row.get("name") or "").strip():
            raise KBError("BAD_HOLIDAY", f"calendar.json holiday {row!r}: give a date, or a date and a name")
        d = _d(row["date"])
        days.add(d)
        names.setdefault(d, []).append({"name": row["name"].strip(), "official": bool(row.get("official")), "tentative": bool(row.get("tentative"))})
    return frozenset(days), names


META_FIELDS = ("valid_from", "valid_to", "checked", "version", "superseded_by", "conflict")


def _meta(block: dict, where: str) -> dict:
    """A status block's optional freshness and validity fields (see KB.source_meta), dates checked."""
    out = {k: block[k] for k in META_FIELDS if block.get(k) not in (None, "")}
    for k in ("valid_from", "valid_to", "checked"):
        if k in out:
            try:
                out[k] = _d(str(out[k]))
            except ValueError:
                raise KBError("BAD_SOURCE_DATE", f"{where}: {k} {out[k]!r} is not a date") from None
    if "valid_from" in out and "valid_to" in out and out["valid_to"] < out["valid_from"]:
        raise KBError("BAD_SOURCE_DATE", f"{where}: valid_to is before valid_from")
    return out


def _load_academics(kb: KB, seed: Path) -> None:
    """The optional Acads and Calendar files. Open electives join the catalogue as options of the slots they
    name (in the slot's programme and semester); the timetable and the minors are kept as they are."""
    oe_path = seed / "open_electives.json"
    if oe_path.exists():
        oe = json.loads(oe_path.read_text())
        kb.sources["open_electives"] = oe.get("status", "")
        kb.source_meta["open_electives"] = _meta(oe, "open_electives.json")
        for c in oe.get("courses", []):
            slots = tuple(c.get("slots", []))
            first = kb.courses.get(slots[0]) if slots else None
            if first is None:
                raise KBError("BAD_ELECTIVE", f"open elective {c.get('course_id')} names no known slot")
            kb.courses[c["course_id"]] = Course(
                c["course_id"], first.programme, min(kb.courses[x].semester for x in slots if x in kb.courses), c["name"],
                int(c["credits"]), c.get("ltp", ""), "option", slots, (),
            )
            if c.get("topics"):
                kb.course_topics[c["course_id"]] = {t: int(level) for t, level in c["topics"].items()}
            kb.course_meta[c["course_id"]] = {"department": c.get("department", ""), "description": c.get("description", ""), "placeholder": True}
    tt_path = seed / "timetable.json"
    if tt_path.exists():
        tt = json.loads(tt_path.read_text())
        kb.timetable = tt.get("times", {})
        kb.sources["timetable"] = tt.get("status", "")
        kb.source_meta["timetable"] = _meta(tt, "timetable.json")
    minors_path = seed / "minors.json"
    if minors_path.exists():
        mn = json.loads(minors_path.read_text())
        kb.minors = mn.get("programmes", [])
        for c in mn.get("courses", []):
            kb.minor_courses[c["course_id"]] = {**c, "topics": {t: int(level) for t, level in c.get("topics", {}).items()}}
        kb.sources["minors"] = mn.get("status", "")
        kb.source_meta["minors"] = _meta(mn, "minors.json")


def load_kb(seed_dir: str | Path, catalogue: dict | None = None) -> KB:
    """The knowledge base from the seed folder. `catalogue`, when given, is the course catalogue as the database
    holds it (api.engine.catalogue_rows: courses, course_topics, course_links and its generation): it replaces the
    seed's courses.csv, course_topics.csv, course_links.json and the open electives, and is validated the same way."""
    seed = Path(seed_dir)
    if not seed.is_dir():
        raise KBError("NO_SEED", f"seed folder not found: {seed}")

    part = load_kb_files(seed)
    skills, topics, modules, edges = part["skills"], part["topics"], part["modules"], part["edges"]

    from .tracks import VariantMap

    variants: dict[str, Variant] = VariantMap()
    goals_path = seed / "goals.json"
    for v in json.loads(goals_path.read_text())["variants"] if goals_path.exists() else []:
        gs = {
            s["skill_id"]: GoalSkill(s["skill_id"], s["importance"], int(s["required_level"]), int(s["necessity"]))
            for s in v["skills"]
        }
        variants[v["variant_id"]] = Variant(
            v["variant_id"], v.get("name", v["variant_id"]), gs, {k: int(x) for k, x in v.get("topic_levels", {}).items()}
        )

    courses = {
        r["course_id"]: Course(
            r["course_id"],
            r["programme"],
            int(r["semester"]),
            r["name"],
            int(r["credits"]),
            r.get("ltp", ""),
            r.get("kind") or "core",
            _split(r.get("slots", "")),
            _split(r.get("streams", "")),
        )
        for r in _rows(seed / "courses.csv")
    }
    course_topics: dict[str, dict[str, int]] = {}
    for r in _rows(seed / "course_topics.csv"):
        course_topics.setdefault(r["course_id"], {})[r["topic_id"]] = int(r["level"])
    units: dict[str, list[Unit]] = {}
    for r in _rows(seed / "syllabus.csv"):
        units.setdefault(r["course_id"], []).append(
            Unit(
                r["course_id"],
                r["unit_id"],
                r["title"],
                int(r["minutes"]),
                int(r["order"]),
                r["before_midsem"].lower() in ("1", "true", "yes"),
            )
        )
    for course_units in units.values():
        course_units.sort(key=lambda u: (u.order, u.unit_id))

    terms: list[Term] = []
    holidays: frozenset[date] = frozenset()
    holiday_names: dict[date, list[dict]] = {}
    cal_path = seed / "calendar.json"
    if cal_path.exists():
        cal = json.loads(cal_path.read_text())
        holidays, holiday_names = _holidays(cal.get("holidays", []))
        for t in cal["terms"]:
            terms.append(
                Term(
                    t["term_id"],
                    _d(t["teaching_start"]),
                    _d(t["teaching_end"]),
                    _span(t["midsem"]),
                    _span(t["endsem"]),
                    tuple(_span(p) for p in t.get("recess", [])),
                    frozenset(_d(x) for x in t.get("no_class_days", [])),
                    t.get("season", "odd"),
                )
            )
        terms.sort(key=lambda t: t.teaching_start)

    kb = KB(
        skills,
        topics,
        modules,
        edges,
        variants,
        courses,
        course_topics,
        units,
        terms,
        holidays,
        load_policy(seed / "policy.json"),
    )
    rules_path = seed / "rules.json"
    if rules_path.exists():
        kb.rules = json.loads(rules_path.read_text())
        kb.source_meta["rules"] = _meta(kb.rules, "rules.json")
        _meta(kb.rules.get("grades") or {}, "rules.json grades")
        for pid, prog in (kb.rules.get("programmes") or {}).items():
            for i, row in enumerate(prog.get("credits_per_semester") or []):
                _meta(row, f"rules.json {pid} credits_per_semester[{i}]")
            if prog.get("overload"):
                _meta(prog["overload"], f"rules.json {pid} overload")
    kb.holiday_names = holiday_names
    if cal_path.exists():
        kb.sources["calendar"] = " ".join(x for x in (cal.get("status"), cal.get("source")) if x)
        meta = _meta(cal, "calendar.json")
        if terms and "valid_from" not in meta and "valid_to" not in meta:
            # the calendar holds for the terms it lists, and no further
            meta.update(valid_from=terms[0].teaching_start, valid_to=terms[-1].end, window="terms")
        kb.source_meta["calendar"] = meta
    _load_academics(kb, seed)
    links_path = seed / "course_links.json"
    if links_path.exists():
        links = json.loads(links_path.read_text())
        kb.course_links = {c: list(needs) for c, needs in links.get("prerequisites", {}).items()}
        kb.course_links_status = links.get("status", "")
    if catalogue is not None:
        _apply_catalogue(kb, catalogue)
    _load_domains(kb, seed / "domains")
    _check_minors(kb)
    _validate(kb)
    if catalogue is not None:  # the seed's own links are checked by data/knowledge_base's tools; an admin's here
        _validate_links(kb)
    _derive(kb)
    from .guidance import load_guidance

    kb.guidance = load_guidance(kb, seed / "guidance")
    return kb


def _apply_catalogue(kb: KB, catalogue: dict) -> None:
    """Swap the seed's courses, course topics and links for the database's rows (an admin may have edited them)."""
    kb.generation = catalogue.get("generation")
    kb.courses = {
        r["id"]: Course(r["id"], r["programme_id"], int(r["semester"]), r["name"], int(r["credits"]), r.get("ltp") or "", r.get("kind") or "core", tuple(r.get("slots") or ()), tuple(r.get("streams") or ()))
        for r in catalogue["courses"]
    }
    kb.course_topics = {}
    for r in catalogue["course_topics"]:
        kb.course_topics.setdefault(r["course_id"], {})[r["topic_id"]] = int(r["level"])
    kb.course_links = {}
    for r in catalogue["course_links"]:
        kb.course_links.setdefault(r["course_id"], []).append(r["needs_course_id"])
    meta = {}
    for r in catalogue["courses"]:
        old = kb.course_meta.get(r["id"]) or {}
        m = {**old, "department": r.get("department") or old.get("department", ""), "description": r.get("description") or old.get("description", "")}
        m |= {"objectives": list(r.get("objectives") or []), "mode": r.get("mode") or "offline", "mapping_status": r.get("mapping_status")}
        meta[r["id"]] = m
    kb.course_meta = meta


def _validate_links(kb: KB) -> None:
    for cid, needs in kb.course_links.items():
        if cid not in kb.courses:
            raise KBError("UNKNOWN_COURSE", f"course_links names course {cid}")
        for need in needs:
            if need not in kb.courses:
                raise KBError("UNKNOWN_COURSE", f"{cid} needs unknown course {need}")
    state: dict[str, int] = {}

    def visit(cid: str, trail: list[str]) -> None:
        if state.get(cid) == 2:
            return
        if state.get(cid) == 1:
            raise KBError("COURSE_CYCLE", " -> ".join(trail + [cid]))
        state[cid] = 1
        for need in kb.course_links.get(cid, []):
            visit(need, trail + [cid])
        state[cid] = 2

    for cid in sorted(kb.course_links):
        visit(cid, [])


def _check_minors(kb: KB) -> None:
    """Every course a minor or double major lists is in the catalogue or minors.json, and every topic a course of
    minors.json names is a topic (checked once the domains' topics are in)."""
    for cid, c in kb.minor_courses.items():
        unknown = sorted(t for t in c["topics"] if t not in kb.topics)
        if unknown:
            raise KBError("BAD_MINOR_COURSE", f"minor course {cid} names unknown topics: {', '.join(unknown)}")
    for p in kb.minors:
        missing = [cid for cid in p.get("courses", []) if cid not in kb.courses and cid not in kb.minor_courses]
        if missing:
            raise KBError("BAD_MINOR_COURSE", f"{p.get('id')} lists courses that aren't in the catalogue or minors.json: {', '.join(missing)}")


def _load_domains(kb: KB, root: Path) -> None:
    """Each domain folder made by scripts/skill_graph_to_seed.py joins the catalogue. Its ids carry the domain's
    prefix, so two domains (or the top-level seed) can never name the same skill, topic or module.

    A folder whose domain.json says `"shared": true` (core, docs/roadmap/shared-skills.md) holds topics several domains
    need. It is loaded first, has no tracks, is not a domain a student can pick, and may carry aliases.csv (old
    id -> new id) and related.csv (pairs of close topics)."""
    if not root.is_dir():
        return
    from .tracks import install

    folders = [p for p in root.iterdir() if (p / "domain.json").exists()]
    metas = {p: json.loads((p / "domain.json").read_text()) for p in folders}
    shared = set()
    related: dict[str, set[str]] = {}
    alias_kind: dict[str, str] = {}
    for folder in sorted(folders, key=lambda p: (not metas[p].get("shared"), p.name)):
        meta = metas[folder]
        part = load_kb_files(folder)
        for name, mine, theirs in (("skill", part["skills"], kb.skills), ("topic", part["topics"], kb.topics), ("module", part["modules"], kb.modules)):
            clash = sorted(set(mine) & set(theirs))
            if clash:
                raise KBError("DUPLICATE_ID", f"domain {meta['domain']}: {name} {clash[0]} is defined twice")
            theirs.update(mine)
        kb.edges.extend(part["edges"])
        kb.topic_domain.update({tid: meta["domain"] for tid in part["topics"]})
        for r in _rows(folder / "topics.csv"):
            if r.get("description"):
                kb.topic_text[r["topic_id"]] = r["description"]
        for r in _rows(folder / "resources.csv"):
            kb.resources.setdefault(r["module_id"], []).append(
                Resource(r["unit_id"], r["module_id"], r["name"], r["kind"], r["format"], r["section"], r["url"],
                         int(r["minutes"]) if r.get("minutes") else None, r.get("difficulty", ""), r.get("confidence", ""), r.get("primary") == "1",
                         r.get("from_domain") or meta["domain"])
            )
        for r in _rows(folder / "aliases.csv"):
            if r["old_id"] in kb.aliases and kb.aliases[r["old_id"]] != r["new_id"]:
                raise KBError("BAD_ALIAS", f"{r['old_id']} is an alias of two ids")
            kb.aliases[r["old_id"]] = r["new_id"]
            alias_kind[r["old_id"]] = r.get("kind") or "topic"
        for r in _rows(folder / "related.csv"):
            related.setdefault(r["topic_a"], set()).add(r["topic_b"])
            related.setdefault(r["topic_b"], set()).add(r["topic_a"])
        if meta.get("shared"):
            shared.add(meta["domain"])
            continue
        raw = json.loads((folder / "tracks.json").read_text())
        tracks = {
            t["track_id"]: Track(
                t["track_id"], t["name"], t.get("description", ""), bool(t.get("always_on")), tuple(t["targets"]),
                tuple(sorted((t.get("importance") or {}).items())),
            )
            for t in raw["tracks"]
        }
        kb.domains[meta["domain"]] = Domain(meta["domain"], meta["name"], tracks, _read_goals(folder / "goals.json"))
    kb.shared_domains = frozenset(shared)
    kb.related = {t: frozenset(sorted(xs)) for t, xs in sorted(related.items())}
    for mid in kb.resources:
        if mid not in kb.modules:
            raise KBError("UNKNOWN_MODULE", f"a resource names module {mid}")
    for old, new in kb.aliases.items():
        if old in kb.topics or old in kb.modules:
            raise KBError("BAD_ALIAS", f"{old} is an alias but still in the catalogue")
        if new not in (kb.modules if alias_kind[old] == "module" else kb.topics):
            raise KBError("BAD_ALIAS", f"{alias_kind[old]} alias {old} points at {new}, which is not a {alias_kind[old]} in the catalogue")
    for t, xs in kb.related.items():
        for x in (t, *xs):
            if x not in kb.topics:
                raise KBError("UNKNOWN_TOPIC", f"related.csv names topic {x}")
    for d in kb.domains.values():
        if sum(t.always_on for t in d.tracks.values()) != 1:
            raise KBError("BAD_TRACKS", f"domain {d.domain_id} needs exactly one always-on track")
        for t in d.tracks.values():
            for tid in t.targets:
                if tid not in kb.topics:
                    raise KBError("UNKNOWN_TOPIC", f"track {d.domain_id}:{t.track_id} names topic {tid}")
                if not kb.in_domain(tid, d.domain_id):
                    raise KBError("UNKNOWN_TOPIC", f"track {d.domain_id}:{t.track_id} names {tid}, a topic of another domain")
            for tid, importance in t.importance:
                if tid not in t.targets:
                    raise KBError("BAD_TRACKS", f"track {d.domain_id}:{t.track_id} sets the importance of {tid}, which is not one of its targets")
                if importance not in ("MUST", "SHOULD", "COULD"):
                    raise KBError("BAD_TRACKS", f"track {d.domain_id}:{t.track_id}: importance of {tid} is {importance!r}, not MUST, SHOULD or COULD")
        _check_goals(kb, d)
    install(kb)


IMPORTANCES = ("MUST", "SHOULD", "COULD")


def _read_goals(path: Path) -> dict[str, Goal]:
    """goals.json, when the domain has one (docs/roadmap/career-goals.md). Checked by _check_goals once every domain is in."""
    if not path.exists():
        return {}
    out: dict[str, Goal] = {}
    for g in json.loads(path.read_text())["goals"]:
        if g["goal_id"] in out:
            raise KBError("BAD_GOALS", f"{path.parent.name}: goal {g['goal_id']} is defined twice")
        topics = {}
        for tid, x in (g.get("topics") or {}).items():
            x = {"importance": x} if isinstance(x, str) else x
            topics[tid] = GoalTopic(x.get("importance", "MUST"), int(x["level"]) if x.get("level") is not None else None, x.get("why", ""), x.get("source", ""))
        out[g["goal_id"]] = Goal(
            g["goal_id"], g["name"], g.get("description", ""), tuple(g.get("tracks") or ()),
            tuple((s["skill_id"], s.get("importance", "MUST"), int(s["level"])) for s in g.get("skills") or ()),
            topics, tuple(g.get("exclude") or ()), tuple(g.get("suggested_tracks") or ()),
        )
    return out


def _check_goals(kb: KB, d: Domain) -> None:
    def bad(goal: Goal, why: str) -> KBError:
        return KBError("BAD_GOALS", f"goal {d.domain_id}:{goal.goal_id}: {why}")

    from .tracks import FORBIDDEN, closure

    for name in (*d.tracks, *d.goals):
        if any(c in name for c in FORBIDDEN):
            raise KBError("BAD_GOALS", f"{d.domain_id}: id {name!r} has one of {' '.join(FORBIDDEN)} in it")
    for g in d.goals.values():
        if g.goal_id in d.tracks:
            raise bad(g, "has the same id as a track")
        if not g.name:
            raise bad(g, "has no name")
        brought: set[str] = set()
        for t in g.tracks:
            if t not in d.tracks:
                raise bad(g, f"names track {t!r}, which {d.domain_id} doesn't have")
            brought |= set(d.tracks[t].targets)
        for sid, importance, level in g.skills:
            if sid not in kb.skills:
                raise bad(g, f"names skill {sid}, which is not in the catalogue")
            if importance not in IMPORTANCES:
                raise bad(g, f"importance of skill {sid} is {importance!r}, not MUST, SHOULD or COULD")
            if not 1 <= level <= 5:
                raise bad(g, f"level of skill {sid} is {level}, not 1 to 5")
            mine = {t.topic_id for t in kb.topics.values() if t.skill_id == sid and t.level <= level and kb.in_domain(t.topic_id, d.domain_id)}
            if not mine:
                raise bad(g, f"skill {sid} has no {d.domain_id} topic at level {level} or under")
            brought |= mine
        for tid, gt in g.topics.items():
            if tid not in kb.topics or not kb.in_domain(tid, d.domain_id):
                raise bad(g, f"names topic {tid}, which is not a {d.domain_id} topic")
            if gt.importance not in IMPORTANCES:
                raise bad(g, f"importance of {tid} is {gt.importance!r}, not MUST, SHOULD or COULD")
            if gt.level is not None and not any(m.level <= gt.level for m in kb.modules.values() if m.topic_id == tid):
                # until modules have levels inside a topic (docs/roadmap/career-goals.md, Later), that is only the topic's own
                raise bad(g, f"level {gt.level} of {tid} leaves none of its modules (the topic's level is {kb.topics[tid].level})")
        for s in g.suggested_tracks:
            if s not in d.tracks:
                raise bad(g, f"suggests track {s!r}, which {d.domain_id} doesn't have")
        kept = (brought | set(g.topics)) - set(g.exclude)
        for tid in g.exclude:
            if tid not in brought:
                raise bad(g, f"excludes {tid}, which none of its tracks or skills bring in")
            if tid in g.topics:
                raise bad(g, f"both names and excludes {tid}")
            if tid in closure(kb, kept):
                raise bad(g, f"excludes {tid}, but one of its other topics needs it first")
        if not kept:
            raise bad(g, "has no topics")


def load_kb_files(folder: Path) -> dict:
    """The catalogue files of one folder: skills, topics, modules and blocking edges."""
    return {
        "skills": {r["skill_id"]: r["name"] for r in _rows(folder / "skills.csv")},
        "topics": {
            r["topic_id"]: Topic(r["topic_id"], r["skill_id"], r["name"], int(r["level"]), int(r["order"]))
            for r in _rows(folder / "topics.csv")
        },
        "modules": {
            r["module_id"]: Module(
                r["module_id"], r["topic_id"], r["title"], int(r["level"]), int(r["minutes"]), int(r["order"]),
                _split(r.get("also_topics", "")), _split(r.get("tags", "")), r.get("status", "draft") or "draft",
            )
            for r in _rows(folder / "modules.csv")
        },
        "edges": [
            TopicEdge(r["from_topic"], r["to_topic"], int(r.get("level") or 2), r.get("status", "draft") or "draft")
            for r in _rows(folder / "prerequisites.csv")
        ],
    }


def _validate(kb: KB) -> None:
    for t in kb.topics.values():
        if t.skill_id not in kb.skills:
            raise KBError("UNKNOWN_SKILL", f"topic {t.topic_id} names skill {t.skill_id}")
        if not 1 <= t.level <= 5:
            raise KBError("BAD_LEVEL", f"topic {t.topic_id} has level {t.level}")
    for m in kb.modules.values():
        for tid in (m.topic_id, *m.also_topics):
            if tid not in kb.topics:
                raise KBError("UNKNOWN_TOPIC", f"module {m.module_id} names topic {tid}")
        if not 1 <= m.level <= 5:
            raise KBError("BAD_LEVEL", f"module {m.module_id} has level {m.level}")
        if m.minutes <= 0:
            raise KBError("BAD_MINUTES", f"module {m.module_id} has {m.minutes} minutes")
    for e in kb.edges:
        for tid in (e.src, e.dst):
            if tid not in kb.topics:
                raise KBError("UNKNOWN_TOPIC", f"prerequisite edge names topic {tid}")
        if e.src == e.dst:
            raise KBError("PREREQ_CYCLE", f"topic {e.src} is its own prerequisite")
    for v in kb.variants.values():
        for s in v.skills.values():
            if s.skill_id not in kb.skills:
                raise KBError("UNKNOWN_SKILL", f"variant {v.variant_id} names skill {s.skill_id}")
            if not 1 <= s.required_level <= 5:
                raise KBError("BAD_LEVEL", f"variant {v.variant_id} skill {s.skill_id} level {s.required_level}")
            if not 0 <= s.necessity <= 100:
                raise KBError("BAD_NECESSITY", f"variant {v.variant_id} skill {s.skill_id} necessity {s.necessity}")
            if class_of(s.necessity, kb.policy) != s.importance:
                raise KBError(
                    "IMPORTANCE_MISMATCH",
                    f"variant {v.variant_id} skill {s.skill_id}: {s.importance} does not match necessity {s.necessity}",
                )
        for tid in v.topic_levels:
            if tid not in kb.topics:
                raise KBError("UNKNOWN_TOPIC", f"variant {v.variant_id} overrides topic {tid}")
    for cid, covered in kb.course_topics.items():
        if cid not in kb.courses:
            raise KBError("UNKNOWN_COURSE", f"course_topics names course {cid}")
        for tid in covered:
            if tid not in kb.topics:
                raise KBError("UNKNOWN_TOPIC", f"course {cid} covers unknown topic {tid}")
    for cid in kb.units:
        if cid not in kb.courses:
            raise KBError("UNKNOWN_COURSE", f"syllabus names course {cid}")
    kinds = ("core", "slot", "option", "honours", "conditional", "activity", "summer")
    for c in kb.courses.values():
        if c.kind not in kinds:
            raise KBError("BAD_COURSE_KIND", f"course {c.course_id} has kind {c.kind}")
        if c.kind == "option" and not c.slots:
            raise KBError("BAD_ELECTIVE", f"option {c.course_id} names no slot")
        for slot in c.slots:
            target = kb.courses.get(slot)
            if target is None or target.kind != "slot" or target.programme != c.programme:
                raise KBError("BAD_ELECTIVE", f"option {c.course_id} names {slot}, which is not a slot of its programme")
    for t in kb.terms:
        if not (t.teaching_start <= t.midsem[0] <= t.midsem[1] <= t.teaching_end < t.endsem[0] <= t.endsem[1]):
            raise KBError("BAD_CALENDAR", f"term {t.term_id} dates are out of order")
    for t in kb.terms:
        if t.season not in ("odd", "even"):
            raise KBError("BAD_CALENDAR", f"term {t.term_id} has season {t.season}")
    for a, b in zip(kb.terms, kb.terms[1:]):
        if b.teaching_start <= a.end:
            raise KBError("BAD_CALENDAR", f"terms {a.term_id} and {b.term_id} overlap")
        if a.season == b.season:
            raise KBError("BAD_CALENDAR", f"terms {a.term_id} and {b.term_id} are both {a.season}: a term is missing")


def _derive(kb: KB) -> None:
    chain: dict[str, list[Module]] = {}
    for m in kb.modules.values():
        chain.setdefault(m.topic_id, []).append(m)
    for mods in chain.values():
        mods.sort(key=lambda m: (m.level, m.order, m.module_id))
    kb.chain = chain

    prereqs: dict[str, set[str]] = {mid: set() for mid in kb.modules}
    for mods in chain.values():
        for prev, cur in zip(mods, mods[1:]):
            prereqs[cur.module_id].add(prev.module_id)
    for e in kb.edges:
        dst_chain = chain.get(e.dst, [])
        src_last = kb.last_module_up_to(e.src, e.level)
        if dst_chain and src_last is not None:
            prereqs[dst_chain[0].module_id].add(src_last.module_id)

    # the module graph must have no cycle
    state: dict[str, int] = {}

    def visit(mid: str, trail: list[str]) -> None:
        if state.get(mid) == 2:
            return
        if state.get(mid) == 1:
            raise KBError("PREREQ_CYCLE", " -> ".join(trail + [mid]))
        state[mid] = 1
        for p in sorted(prereqs[mid]):
            visit(p, trail + [mid])
        state[mid] = 2

    for mid in sorted(kb.modules):
        visit(mid, [])

    kb.prereqs = {mid: tuple(sorted(ps)) for mid, ps in prereqs.items()}
    needs: dict[str, set[str]] = {}
    for e in kb.edges:
        needs.setdefault(e.src, set()).add(e.dst)
    kb.gateway = frozenset(t for t, ds in needs.items() if len(ds) >= GATEWAY_DEPENDENTS)
    dependents: dict[str, set[str]] = {mid: set() for mid in kb.modules}
    for mid, ps in prereqs.items():
        for p in ps:
            dependents[p].add(mid)
    kb.dependents = {mid: tuple(sorted(ds)) for mid, ds in dependents.items()}
