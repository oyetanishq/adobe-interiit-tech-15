"""Domain goals made of tracks (docs/domain-roadmaps/README.md).

A student picks one domain (sde, aiml, cbf, chemical) and some of its tracks. The domain's always-on track
(Foundations) is always in. Their goal is stored as one goal id, so everything that already reads
`kb.variants[goal_variant_id]` keeps working:

    sde:foundations+backend               Foundations, then Backend (tracks keep the order they were added in)
    sde:foundations;add=<topic>,<topic>   ... plus single topics the student added
    sde:foundations+backend;drop=<topic>  ... minus a topic the student took out

The goal's topics are the targets of its tracks, plus the added topics, minus the dropped ones, plus every topic
those need first (following the hard prerequisite links back). So adding Backend pulls in what Backend needs and
nothing the student already has planned twice; dropping a topic that another target still needs keeps it.
"""

from __future__ import annotations

from .kb import KB, GoalSkill, KBError, Variant
from .policy import class_of

SEP_DOMAIN, SEP_TRACK, SEP_PART = ":", "+", ";"

# How necessary a track's target is, by the importance tracks.json gives it (a target it doesn't mark is MUST). The
# values are the old fixed goals' (64 and 36), so a SHOULD module's one-shot keeps 64% of it and a COULD one 40%
# (one_shot_floor); policy.json's must_cut 75 and should_cut 50 turn them back into the class.
NECESSITY = {"MUST": 100, "SHOULD": 64, "COULD": 36}


def is_domain_goal(goal_id: str | None) -> bool:
    return bool(goal_id) and SEP_DOMAIN in goal_id


def parse(goal_id: str) -> tuple[str, list[str], list[str], list[str]]:
    """(domain, tracks, added topics, dropped topics). Raises KBError on a malformed id."""
    if not is_domain_goal(goal_id):
        raise KBError("UNKNOWN_GOAL", f"{goal_id!r} is not a domain goal")
    domain, rest = goal_id.split(SEP_DOMAIN, 1)
    parts = rest.split(SEP_PART)
    tracks = [t for t in parts[0].split(SEP_TRACK) if t]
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
    return domain, tracks, add, drop


def make_id(kb: KB, domain: str, tracks: list[str] | tuple[str, ...], add=(), drop=()) -> str:
    """The canonical id: the always-on track first, the rest in the order given, topics sorted and deduped.
    An added topic the tracks already need, or a dropped one they don't name, is left out."""
    d = kb.domains.get(domain)
    if d is None:
        raise KBError("UNKNOWN_GOAL", f"unknown domain {domain!r}")
    for t in tracks:
        if t not in d.tracks:
            raise KBError("UNKNOWN_TRACK", f"{domain} has no track {t!r}")
    chosen = [d.base] + [t for i, t in enumerate(tracks) if t != d.base and t not in tracks[:i]]
    for tid in (*add, *drop):
        if not kb.in_domain(tid, domain):
            raise KBError("UNKNOWN_TOPIC", f"{tid!r} is not a topic of {domain}")
    base_targets = {x for t in chosen for x in d.tracks[t].targets}
    drop_ = sorted(set(drop) & (base_targets | set(add)))
    add_ = sorted(set(add) - set(drop_) - closure(kb, base_targets))
    out = f"{domain}{SEP_DOMAIN}{SEP_TRACK.join(chosen)}"
    if add_:
        out += f"{SEP_PART}add={','.join(add_)}"
    if drop_:
        out += f"{SEP_PART}drop={','.join(drop_)}"
    return out


def upgrade(kb: KB, goal_id: str) -> str:
    """The goal id with every merged topic id replaced by the one that took its place (docs/shared-skills.md),
    in canonical form. A goal with no old ids comes back unchanged."""
    domain, tracks, add, drop = parse(goal_id)
    if not any(t in kb.aliases for t in (*add, *drop)):
        return goal_id
    add = list(dict.fromkeys(kb.resolve(t) for t in add))
    drop = list(dict.fromkeys(kb.resolve(t) for t in drop))
    return make_id(kb, domain, tracks, add, drop)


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


def targets(kb: KB, goal_id: str) -> set[str]:
    domain, tracks, add, drop = parse(goal_id)
    d = kb.domains[domain]
    base = {x for t in tracks if t in d.tracks for x in d.tracks[t].targets}
    return (base | set(add)) - set(drop)


def topics(kb: KB, goal_id: str) -> set[str]:
    """Every topic the goal plans."""
    return closure(kb, targets(kb, goal_id))


def needed_by(kb: KB, goal_id: str, topic_id: str) -> list[str]:
    """The goal's targets that need `topic_id` first (so taking it out would not take it out)."""
    return sorted(t for t in targets(kb, goal_id) if t != topic_id and topic_id in closure(kb, {t}))


def build_variant(kb: KB, goal_id: str) -> Variant:
    domain, tracks, add, drop = parse(goal_id)
    if goal_id != make_id(kb, domain, tracks, add, drop):
        raise KBError("UNKNOWN_GOAL", f"{goal_id!r} is not in canonical form ({make_id(kb, domain, tracks, add, drop)!r})")
    d = kb.domains[domain]
    chosen = topics(kb, goal_id)
    # each target's necessity: its importance in the chosen tracks (the highest, when two tracks name it); a topic the
    # student added by hand is MUST, since they asked for it. A topic that is only there because targets need it first
    # is as necessary as the most necessary of those targets, so a prerequisite of a MUST target is MUST, and one only
    # an optional target needs goes when that target does.
    wanted: dict[str, int] = {}
    for t in tracks:
        for x in d.tracks[t].targets:
            if x not in drop:
                wanted[x] = max(wanted.get(x, 0), NECESSITY[d.tracks[t].importance_of(x)])
    for x in add:
        wanted[x] = NECESSITY["MUST"]
    necessity: dict[str, int] = {}
    for x, n in wanted.items():
        for tid in closure(kb, {x}):
            necessity[tid] = max(necessity.get(tid, 0), n)
    by_skill: dict[str, int] = {}
    skill_necessity: dict[str, int] = {}
    for tid in chosen:
        t = kb.topics[tid]
        by_skill[t.skill_id] = max(by_skill.get(t.skill_id, 0), t.level)
        skill_necessity[t.skill_id] = max(skill_necessity.get(t.skill_id, 0), necessity[tid])
    # a skill is as necessary as its most necessary topic (mastery, fit and the skill check read skills)
    skills = {s: GoalSkill(s, class_of(skill_necessity[s], kb.policy), level, skill_necessity[s]) for s, level in by_skill.items()}
    name = f"{d.name}: " + " + ".join(d.tracks[t].name for t in tracks)
    if add:
        name += f" (+{len(add)} topic{'s' if len(add) > 1 else ''})"
    if drop:
        name += f" (−{len(drop)} topic{'s' if len(drop) > 1 else ''})"
    stages: dict[str, int] = {}
    for i, t in enumerate(tracks):
        for tid in closure(kb, set(d.tracks[t].targets) - set(drop)):
            stages.setdefault(tid, i)
    for tid in chosen:
        stages.setdefault(tid, len(tracks))
    return Variant(goal_id, name, skills, {tid: kb.topics[tid].level for tid in chosen}, frozenset(chosen), stages, {tid: necessity[tid] for tid in chosen})


class VariantMap(dict):
    """kb.variants. Holds the fixed goals (one per domain: its always-on track); any other domain goal id is
    built on first use and cached, but not listed, so listings show one goal per domain."""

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
    """Called by load_kb once the domains are in: lists each domain's base goal."""
    if not isinstance(kb.variants, VariantMap):
        kb.variants = VariantMap(kb.variants)
    kb.variants.kb = kb
    for d in kb.domains.values():
        gid = make_id(kb, d.domain_id, [d.base])
        dict.__setitem__(kb.variants, gid, build_variant(kb, gid))
