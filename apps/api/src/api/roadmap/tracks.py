"""Domain goals made of tracks (docs/roadmap/domain-roadmaps.md) and career goals (docs/roadmap/career-goals.md).

A student picks one domain (sde, aiml, cbf, chemical). Their goal is stored as one goal id, so everything that
already reads `kb.variants[goal_variant_id]` keeps working. Two kinds of id:

    aiml:@data_scientist                  a career goal from the domain's goals.json
    aiml:@data_scientist+nlp@1+vision     ... plus add-on tracks: NLP at Basics, Vision in full
    sde:foundations+backend               the always-on track (Foundations), then Backend: the older kind of id,
                                          and what "Just the basics" (`sde:foundations`) still is
    <either>;add=<topic>,<topic>          ... plus single topics the student added
    <either>;drop=<topic>                 ... minus a topic the student took out

An add-on's depth is how much of the track it takes, counted from the track's own lowest topic level (tiers differ
a lot between tracks, so this is never empty): 1 Basics (the lowest tier), 2 Working (one tier more), and no `@`
for Full (every target). The id is canonical (make_id): a depth that gives the same topics as Full is left out, two
depths that give the same topics are written as the shallower one, and an add-on the goal covers in full is left
out altogether.

The goal's topics are its targets (the career goal's, then each add-on's at its depth, plus the added topics, minus
the dropped ones), plus every topic those need first (following the hard prerequisite links back). So adding
Backend pulls in what Backend needs and nothing already planned twice; dropping a topic that another target still
needs keeps it.
"""

from __future__ import annotations

from dataclasses import dataclass

from .kb import KB, Domain, Goal, GoalSkill, KBError, Variant
from .policy import class_of

SEP_DOMAIN, SEP_TRACK, SEP_PART, SEP_DEPTH = ":", "+", ";", "@"
# characters a track or goal id may not hold, or the id would not parse back
FORBIDDEN = (SEP_DOMAIN, SEP_TRACK, SEP_PART, SEP_DEPTH, ",", "=")

# How necessary a target is, by its importance (a track's target it doesn't mark is MUST). The values are the old
# fixed goals' (64 and 36), so a SHOULD module's one-shot keeps 64% of it and a COULD one 40% (one_shot_floor);
# policy.json's must_cut 75 and should_cut 50 turn them back into the class.
NECESSITY = {"MUST": 100, "SHOULD": 64, "COULD": 36}
# An add-on on top of a career goal is at most SHOULD: when time is short, the goal the student signed up for keeps
# its MUST topics and the add-on is trimmed first (docs/roadmap/career-goals.md, decision 4)
ADDON_CAP = NECESSITY["SHOULD"]

BASICS, WORKING, FULL = 1, 2, 3
DEPTHS = {"basics": BASICS, "working": WORKING, "full": FULL}
DEPTH_NAMES = {BASICS: "Basics", WORKING: "Working", FULL: "Full"}


@dataclass(frozen=True)
class Spec:
    """A domain goal id, read: the career goal (None for the older track-only kind), the tracks in the order they
    were added (for the older kind the always-on track first), each track's depth when not Full, and the single
    topics added and dropped."""

    domain: str
    goal: str | None
    tracks: tuple[str, ...]
    depths: tuple[tuple[str, int], ...] = ()
    add: tuple[str, ...] = ()
    drop: tuple[str, ...] = ()

    def depth(self, track_id: str) -> int:
        return dict(self.depths).get(track_id, FULL)


def is_domain_goal(goal_id: str | None) -> bool:
    return bool(goal_id) and SEP_DOMAIN in goal_id


def is_career_goal(goal_id: str | None) -> bool:
    return is_domain_goal(goal_id) and goal_id.split(SEP_DOMAIN, 1)[1].startswith(SEP_DEPTH)


def spec(goal_id: str) -> Spec:
    """The goal id, read. Raises KBError on a malformed id (an unknown goal or track is make_id's to refuse)."""
    if not is_domain_goal(goal_id):
        raise KBError("UNKNOWN_GOAL", f"{goal_id!r} is not a domain goal")
    domain, rest = goal_id.split(SEP_DOMAIN, 1)
    parts = rest.split(SEP_PART)
    items = [t for t in parts[0].split(SEP_TRACK) if t]
    goal = None
    if items and items[0].startswith(SEP_DEPTH):
        goal = items.pop(0)[1:]
        if not goal:
            raise KBError("UNKNOWN_GOAL", f"{goal_id!r}: no goal after {SEP_DEPTH!r}")
    tracks: list[str] = []
    depths: list[tuple[str, int]] = []
    for item in items:
        name, at, depth = item.partition(SEP_DEPTH)
        if at:
            if depth not in ("1", "2", "3"):
                raise KBError("UNKNOWN_GOAL", f"{goal_id!r}: depth {depth!r} of {name}, not 1, 2 or 3")
            if int(depth) != FULL:
                depths.append((name, int(depth)))
        tracks.append(name)
    add: list[str] = []
    drop: list[str] = []
    for p in parts[1:]:
        key, _, val = p.partition("=")
        items = [x for x in val.split(",") if x]
        if key == "add":
            add = items
        elif key == "drop":
            drop = items
        else:
            raise KBError("UNKNOWN_GOAL", f"{goal_id!r}: unknown part {key!r}")
    return Spec(domain, goal, tuple(tracks), tuple(depths), tuple(add), tuple(drop))


def parse(goal_id: str) -> tuple[str, list[str], list[str], list[str]]:
    """(domain, tracks, added topics, dropped topics), the tracks without their depth and without the career goal.
    Raises KBError on a malformed id. `spec` has the rest."""
    s = spec(goal_id)
    return s.domain, list(s.tracks), list(s.add), list(s.drop)


# ── what a track, a career goal and a goal id bring in ──────────────────────────────────────────────────────────


def track_targets(kb: KB, d: Domain, track_id: str, depth: int = FULL) -> list[str]:
    """A track's targets at a depth, in the track's order: Basics keeps the track's lowest tier, Working one tier
    more, Full all of them."""
    t = d.tracks[track_id]
    if depth >= FULL or not t.targets:
        return list(t.targets)
    low = min(kb.topics[x].level for x in t.targets)
    return [x for x in t.targets if kb.topics[x].level <= low + depth - 1]


def canonical_depth(kb: KB, d: Domain, track_id: str, depth: int) -> int:
    """The shallowest depth that takes the same targets (Full when it takes them all)."""
    want = set(track_targets(kb, d, track_id, depth))
    if want == set(track_targets(kb, d, track_id, FULL)):
        return FULL
    return next(x for x in (BASICS, WORKING) if set(track_targets(kb, d, track_id, x)) == want)


def depth_options(kb: KB, d: Domain, track_id: str) -> list[int]:
    """The depths that take different topics, shallowest first (one entry when the track has a single tier)."""
    return sorted({canonical_depth(kb, d, track_id, x) for x in (BASICS, WORKING, FULL)})


def goal_targets(kb: KB, d: Domain, goal: Goal) -> dict[str, str]:
    """The career goal's own targets and their importance: its tracks (each target at the track's importance),
    its skills up to their level, then its single topics, which win over the other two; less the excluded ones.
    When tracks and skills both bring a topic, the higher importance holds."""
    rank = {imp: i for i, imp in enumerate(("COULD", "SHOULD", "MUST"))}
    out: dict[str, str] = {}

    def put(tid: str, imp: str) -> None:
        if tid not in out or rank[imp] > rank[out[tid]]:
            out[tid] = imp

    for tr in goal.tracks:
        for tid in d.tracks[tr].targets:
            put(tid, d.tracks[tr].importance_of(tid))
    for sid, imp, level in goal.skills:
        for t in sorted(kb.topics.values(), key=lambda t: (t.order, t.topic_id)):
            if t.skill_id == sid and t.level <= level and kb.in_domain(t.topic_id, d.domain_id):
                put(t.topic_id, imp)
    for tid, gt in goal.topics.items():
        out[tid] = gt.importance
    for tid in goal.exclude:
        out.pop(tid, None)
    return out


def goal_topics(kb: KB, d: Domain, goal: Goal) -> set[str]:
    """Every topic the career goal plans on its own: its targets and what they need first."""
    return closure(kb, set(goal_targets(kb, d, goal)))


def closure(kb: KB, targets: set[str]) -> set[str]:
    """The targets and every topic they need first, through the hard (blocking) prerequisite links."""
    needs: dict[str, list[str]] = {}
    for e in kb.edges:
        needs.setdefault(e.dst, []).append(e.src)
    out: set[str] = set()
    todo = list(targets)
    while todo:
        t = todo.pop()
        if t in out:
            continue
        out.add(t)
        todo.extend(needs.get(t, []))
    return out


def _domain(kb: KB, domain: str) -> Domain:
    d = kb.domains.get(domain)
    if d is None:
        raise KBError("UNKNOWN_GOAL", f"unknown domain {domain!r}")
    return d


def _addon_targets(kb: KB, d: Domain, s: Spec) -> set[str]:
    return {x for t in s.tracks if t in d.tracks for x in track_targets(kb, d, t, s.depth(t))}


def targets(kb: KB, goal_id: str) -> set[str]:
    s = spec(goal_id)
    d = _domain(kb, s.domain)
    base = _addon_targets(kb, d, s)
    if s.goal is not None and s.goal in d.goals:
        base |= set(goal_targets(kb, d, d.goals[s.goal]))
    return (base | set(s.add)) - set(s.drop)


def topics(kb: KB, goal_id: str) -> set[str]:
    """Every topic the goal plans."""
    return closure(kb, targets(kb, goal_id))


def needed_by(kb: KB, goal_id: str, topic_id: str) -> list[str]:
    """The goal's targets that need `topic_id` first (so taking it out would not take it out)."""
    return sorted(t for t in targets(kb, goal_id) if t != topic_id and topic_id in closure(kb, {t}))


# ── ids ─────────────────────────────────────────────────────────────────────────────────────────────────────────


def make_id(kb: KB, domain: str, tracks: list[str] | tuple[str, ...], add=(), drop=(), goal: str | None = None) -> str:
    """The canonical id. Tracks may carry a depth (`nlp@1`); they keep the order given, and a track named twice keeps
    its first place and its last depth. With no career goal the always-on track comes first; with one, an add-on the
    goal covers in full is left out. Topics are sorted and deduped: an added topic the rest already plans, or a
    dropped one nothing names, is left out."""
    d = _domain(kb, domain)
    if goal is not None and goal not in d.goals:
        raise KBError("UNKNOWN_GOAL", f"{domain} has no goal {goal!r}")
    order: list[str] = []
    depth: dict[str, int] = {}
    for item in tracks:
        name, at, dep = item.partition(SEP_DEPTH)
        if name not in d.tracks:
            raise KBError("UNKNOWN_TRACK", f"{domain} has no track {name!r}")
        if at and dep not in ("1", "2", "3"):
            raise KBError("UNKNOWN_TRACK", f"depth {dep!r} of {name}, not 1, 2 or 3")
        if name not in order:
            order.append(name)
        depth[name] = canonical_depth(kb, d, name, int(dep) if at else FULL)
    for tid in (*add, *drop):
        if not kb.in_domain(tid, domain):
            raise KBError("UNKNOWN_TOPIC", f"{tid!r} is not a topic of {domain}")
    if goal is None:
        chosen = [d.base] + [t for t in order if t != d.base]
        depth[d.base] = FULL
        base_targets = {x for t in chosen for x in track_targets(kb, d, t, depth.get(t, FULL))}
    else:
        own = goal_targets(kb, d, d.goals[goal])
        planned = closure(kb, set(own))
        chosen = [t for t in order if not closure(kb, set(track_targets(kb, d, t, depth[t]))) <= planned]
        base_targets = set(own) | {x for t in chosen for x in track_targets(kb, d, t, depth[t])}
    drop_ = sorted(set(drop) & (base_targets | set(add)))
    add_ = sorted(set(add) - set(drop_) - closure(kb, base_targets))
    head = [f"{SEP_DEPTH}{goal}"] if goal is not None else []
    out = f"{domain}{SEP_DOMAIN}" + SEP_TRACK.join(head + [t if depth.get(t, FULL) == FULL else f"{t}{SEP_DEPTH}{depth[t]}" for t in chosen])
    if add_:
        out += f"{SEP_PART}add={','.join(add_)}"
    if drop_:
        out += f"{SEP_PART}drop={','.join(drop_)}"
    return out


def remake(kb: KB, s: Spec, **change) -> str:
    """make_id from a read id with some of its parts changed (goal, tracks, depths, add, drop)."""
    parts = {"goal": s.goal, "tracks": s.tracks, "depths": s.depths, "add": s.add, "drop": s.drop, **change}
    depths = dict(parts["depths"])
    tracks = [f"{t}{SEP_DEPTH}{depths[t]}" if depths.get(t, FULL) != FULL else t for t in parts["tracks"]]
    return make_id(kb, s.domain, tracks, parts["add"], parts["drop"], goal=parts["goal"])


def upgrade(kb: KB, goal_id: str) -> str:
    """The goal id with every merged topic id replaced by the one that took its place (docs/roadmap/shared-skills.md),
    in canonical form. A goal with no old ids comes back unchanged."""
    s = spec(goal_id)
    if not any(t in kb.aliases for t in (*s.add, *s.drop)):
        return goal_id
    add = tuple(dict.fromkeys(kb.resolve(t) for t in s.add))
    drop = tuple(dict.fromkeys(kb.resolve(t) for t in s.drop))
    return remake(kb, s, add=add, drop=drop)


# ── the variant the engine plans ────────────────────────────────────────────────────────────────────────────────


def build_variant(kb: KB, goal_id: str) -> Variant:
    s = spec(goal_id)
    d = _domain(kb, s.domain)
    if goal_id != remake(kb, s):
        raise KBError("UNKNOWN_GOAL", f"{goal_id!r} is not in canonical form ({remake(kb, s)!r})")
    goal = d.goals[s.goal] if s.goal is not None else None
    chosen = topics(kb, goal_id)
    drop = set(s.drop)
    # each target's necessity: the career goal's importance for its own targets; a track's importance for its
    # targets (the highest, when two tracks name it), at most SHOULD for an add-on on top of a career goal; a topic
    # the student added by hand is MUST, since they asked for it. A topic that is only there because targets need
    # it first is as necessary as the most necessary of those targets, so a prerequisite of a MUST target is MUST,
    # and one only an optional target needs goes when that target does.
    wanted: dict[str, int] = {}
    own = goal_targets(kb, d, goal) if goal is not None else {}
    for x, imp in own.items():
        if x not in drop:
            wanted[x] = max(wanted.get(x, 0), NECESSITY[imp])
    for t in s.tracks:
        for x in track_targets(kb, d, t, s.depth(t)):
            if x not in drop:
                n = NECESSITY[d.tracks[t].importance_of(x)]
                wanted[x] = max(wanted.get(x, 0), min(n, ADDON_CAP) if goal is not None else n)
    for x in s.add:
        wanted[x] = NECESSITY["MUST"]
    necessity: dict[str, int] = {}
    for x, n in wanted.items():
        for tid in closure(kb, {x}):
            necessity[tid] = max(necessity.get(tid, 0), n)
    # the level each topic needs: the career goal's, where it sets one; else the topic's own (all of it)
    levels = {tid: kb.topics[tid].level for tid in chosen}
    if goal is not None:
        levels.update({tid: gt.level for tid, gt in goal.topics.items() if gt.level is not None and tid in chosen})
    by_skill: dict[str, int] = {}
    skill_necessity: dict[str, int] = {}
    for tid in chosen:
        t = kb.topics[tid]
        by_skill[t.skill_id] = max(by_skill.get(t.skill_id, 0), levels[tid])
        skill_necessity[t.skill_id] = max(skill_necessity.get(t.skill_id, 0), necessity[tid])
    # a skill is as necessary as its most necessary topic (mastery, fit and the skill check read skills)
    skills = {sk: GoalSkill(sk, class_of(skill_necessity[sk], kb.policy), level, skill_necessity[sk]) for sk, level in by_skill.items()}
    # the stage each topic is learned in: the career goal (or the always-on track) first, then each track in the
    # order it was added, then single added topics
    stages: dict[str, int] = {}
    first = 0
    if goal is not None:
        for tid in closure(kb, set(own) - drop):
            stages.setdefault(tid, 0)
        first = 1
    for i, t in enumerate(s.tracks):
        for tid in closure(kb, set(track_targets(kb, d, t, s.depth(t))) - drop):
            stages.setdefault(tid, first + i)
    for tid in chosen:
        stages.setdefault(tid, first + len(s.tracks))
    return Variant(goal_id, variant_name(d, s), skills, levels, frozenset(chosen), stages, {tid: necessity[tid] for tid in chosen})


def variant_name(d: Domain, s: Spec) -> str:
    def track(t: str) -> str:
        dep = s.depth(t)
        return d.tracks[t].name if dep == FULL else f"{d.tracks[t].name} ({DEPTH_NAMES[dep].lower()})"

    if s.goal is not None:
        name = d.goals[s.goal].name + "".join(f" + {track(t)}" for t in s.tracks)
    else:
        name = f"{d.name}: " + " + ".join(track(t) for t in s.tracks)
    if s.add:
        name += f" (+{len(s.add)} topic{'s' if len(s.add) > 1 else ''})"
    if s.drop:
        name += f" (−{len(s.drop)} topic{'s' if len(s.drop) > 1 else ''})"
    return name


class VariantMap(dict):
    """kb.variants. Holds the listed goals: per domain its always-on track ("Just the basics") and each career goal.
    Any other domain goal id is built on first use and cached, but not listed."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.kb: KB | None = None
        self._built: dict[str, Variant] = {}

    def __missing__(self, key: str) -> Variant:
        if key in self._built:
            return self._built[key]
        if self.kb is None or not is_domain_goal(key):
            raise KeyError(key)
        try:
            v = build_variant(self.kb, key)
        except KBError as exc:
            raise KeyError(key) from exc
        self._built[key] = v
        return v

    def __contains__(self, key: object) -> bool:
        if dict.__contains__(self, key):
            return True
        if not isinstance(key, str):
            return False
        try:
            self[key]
        except KeyError:
            return False
        return True

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default


def install(kb: KB) -> None:
    """Called by load_kb once the domains are in: lists each domain's base goal, then its career goals."""
    if not isinstance(kb.variants, VariantMap):
        kb.variants = VariantMap(kb.variants)
    kb.variants.kb = kb
    for d in kb.domains.values():
        for gid in [make_id(kb, d.domain_id, [d.base])] + [make_id(kb, d.domain_id, [], goal=g) for g in d.goals]:
            dict.__setitem__(kb.variants, gid, build_variant(kb, gid))
