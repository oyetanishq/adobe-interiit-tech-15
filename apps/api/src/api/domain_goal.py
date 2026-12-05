"""The student's domain goal: its career goal (or "Just the basics"), which tracks and topics it has on top, and the
goal id after a change (docs/roadmap/career-goals.md, docs/roadmap/domain-roadmaps.md).

The goal id is the whole state (api/roadmap/tracks.py), so a change is just a new `goal_variant_id`, previewed
and accepted like any other goal change (tools.propose -> decide).
"""

from __future__ import annotations

from typing import Any

from api.engine import kb
from api.roadmap import tracks as T
from api.roadmap.kb import KBError

OPS = ("add_track", "remove_track", "add_topic", "remove_topic", "set_goal")


class Refused(ValueError):
    """The change can't be made as asked; the message says why, in words a student understands."""


def _hours(topics: set[str]) -> float:
    return round(sum(m.minutes for m in kb().modules.values() if m.topic_id in topics) / 60, 1)


def _depth_label(depth: int) -> str:
    return T.DEPTH_NAMES[depth]


def basics_id(domain: str) -> str:
    d = kb().domains[domain]
    return T.make_id(kb(), domain, [d.base])


def goals_of(domain: str) -> list[dict[str, Any]]:
    """The domain's career goals, as the goal picker shows them, then "Just the basics"."""
    k = kb()
    d = k.domains[domain]
    out = []
    for g in d.goals.values():
        gid = T.make_id(k, domain, [], goal=g.goal_id)
        out.append({"variant_id": gid, "goal_id": g.goal_id, "name": g.name, "description": g.description,
                    "hours": _hours(T.topics(k, gid)), "kind": "goal"})
    b = basics_id(domain)
    base = d.tracks[d.base]
    out.append({"variant_id": b, "goal_id": None, "name": "Just the basics", "description": base.description,
                "hours": _hours(T.topics(k, b)), "kind": "basics"})
    return out


def summary(goal_id: str | None) -> dict[str, Any] | None:
    """The career goal, every track (on or off, how much of it the rest of the plan already covers, and the hours it
    adds or would take out, at each depth), and the single topics added or taken out."""
    if not T.is_domain_goal(goal_id) or goal_id not in kb().variants:
        return None
    k = kb()
    s = T.spec(goal_id)
    d = k.domains[s.domain]
    planned = T.topics(k, goal_id)
    goal = d.goals.get(s.goal) if s.goal else None
    out_tracks = []
    for t in d.tracks.values():
        on = t.track_id in s.tracks
        locked = goal is None and t.always_on  # the base of a track-only goal
        alone = T.closure(k, set(t.targets))
        without = planned if not on else T.topics(k, T.remake(k, s, tracks=tuple(x for x in s.tracks if x != t.track_id)))
        if locked:
            own = alone & planned
        elif on:
            own = planned - without
        else:
            own = T.topics(k, T.remake(k, s, tracks=(*s.tracks, t.track_id))) - planned
        rest = without if on else planned
        options = []
        if not locked:
            base_tracks = tuple(x for x in s.tracks if x != t.track_id)
            for dep in T.depth_options(k, d, t.track_id):
                depths = tuple((x, y) for x, y in s.depths if x != t.track_id) + (((t.track_id, dep),) if dep != T.FULL else ())
                gid = T.remake(k, s, tracks=(*base_tracks, t.track_id), depths=depths)
                adds = T.topics(k, gid) - rest
                options.append({"depth": dep, "label": _depth_label(dep), "hours": _hours(adds), "new_topics": len(adds),
                                "topics": len(T.track_targets(k, d, t.track_id, dep))})
        out_tracks.append(
            {
                "track_id": t.track_id,
                "name": t.name,
                "description": t.description,
                "always_on": t.always_on,
                "locked": locked,
                "on": on or locked,
                "depth": s.depth(t.track_id) if on or locked else None,
                "depth_label": _depth_label(s.depth(t.track_id)) if on or locked else None,
                # how much of the track the rest of the plan has: "full" (nothing to add), "partly" or "none"
                "covered": "full" if alone <= rest else ("partly" if alone & rest else "none"),
                "suggested": bool(goal) and t.track_id in goal.suggested_tracks,
                "topics": [{"topic_id": x, "name": k.topics[x].name} for x in sorted(t.targets, key=lambda x: k.topics[x].order)],
                # on: what removing it would take out; off: what adding it in full would bring in (after shared topics)
                "hours": _hours(own),
                "new_topics": len(own),
                "hours_alone": _hours(alone),
                "options": options,
            }
        )
    if goal is not None:
        order = {tid: i for i, tid in enumerate(goal.suggested_tracks)}
        out_tracks.sort(key=lambda x: (not x["on"], not x["suggested"], order.get(x["track_id"], 99)))
    own_targets = T.goal_targets(k, d, goal) if goal else {}
    return {
        "goal_id": goal_id,
        "domain": s.domain,
        "domain_name": d.name,
        "name": k.variants[goal_id].name,
        "kind": "goal" if goal else "basics",
        "goal": None if goal is None else {
            "goal_id": goal.goal_id,
            "name": goal.name,
            "description": goal.description,
            "hours": _hours(T.goal_topics(k, d, goal)),
            "suggested_tracks": list(goal.suggested_tracks),
            "topics": [
                {"topic_id": tid, "name": k.topics[tid].name, "importance": imp,
                 "why": goal.topics[tid].why if tid in goal.topics else "", "source": goal.topics[tid].source if tid in goal.topics else ""}
                for tid, imp in sorted(own_targets.items(), key=lambda kv: (("MUST", "SHOULD", "COULD").index(kv[1]), k.topics[kv[0]].order, kv[0]))
            ],
        },
        "goals": [{**g, "current": g["variant_id"] == T.remake(k, s, tracks=(), depths=(), add=(), drop=()) if g["goal_id"] else goal is None} for g in goals_of(s.domain)],
        "tracks": out_tracks,
        "added_topics": [{"topic_id": x, "name": k.topics[x].name} for x in s.add],
        "removed_topics": [{"topic_id": x, "name": k.topics[x].name} for x in s.drop],
        "topics": len(planned),
        "hours": _hours(planned),
    }


def _track(d, ref: str):
    t = d.tracks.get(ref) or next((x for x in d.tracks.values() if x.name.lower() == ref.lower()), None)
    if t is None:
        raise Refused(f"{d.name} has no track {ref!r}. Its tracks: {', '.join(x.name for x in d.tracks.values())}")
    return t


def _addon_names(d, s: T.Spec) -> str:
    names = [d.tracks[t].name + ("" if s.depth(t) == T.FULL else f" ({_depth_label(s.depth(t)).lower()})") for t in s.tracks if t != d.base or s.goal]
    return ", ".join(names)


def switch(goal_id: str | None, target: str) -> tuple[str, str]:
    """The goal id after switching to `target` (a career goal's id, `<domain>:@<goal>`, or "Just the basics",
    `<domain>:<base track>`) while keeping the add-on tracks and the single topics added or taken out, when the
    current goal is in the same domain. Raises Refused when it can't be done."""
    k = kb()
    if not T.is_domain_goal(target) or target not in k.variants:
        raise Refused(f"unknown goal {target!r}")
    t = T.spec(target)
    d = k.domains[t.domain]
    listed = (t.goal is not None and not t.tracks) or (t.goal is None and t.tracks == (d.base,))
    if not listed or t.add or t.drop:
        raise Refused("pick a career goal or Just the basics; tracks are added on top of it")
    if not T.is_domain_goal(goal_id) or goal_id not in k.variants or T.spec(goal_id).domain != t.domain:
        return target, f"Switch goal to {k.variants[target].name}"
    s = T.spec(goal_id)
    if s.goal == t.goal:
        raise Refused(f"{k.variants[target].name if t.goal else 'Just the basics'} is already the goal")
    tracks = tuple(x for x in s.tracks if x != d.base) if s.goal is None else s.tracks
    new = T.remake(k, s, goal=t.goal, tracks=tracks)
    kept = _addon_names(d, T.spec(new))
    name = d.goals[t.goal].name if t.goal else "Just the basics"
    return new, f"Switch goal to {name}" + (f", keeping {kept}" if kept else "")


def edit(goal_id: str | None, op: str, ref: str, depth: int | None = None) -> tuple[str, str]:
    """The new goal id after `op` on `ref`, and a one-line label. Ops: add_track (with a depth: Basics 1, Working 2,
    Full 3, the default; on a track already in, it changes the depth), remove_track, add_topic, remove_topic, and
    set_goal (`ref` a goal id from summary()["goals"]). Raises Refused when it can't be done."""
    if not T.is_domain_goal(goal_id) or goal_id not in kb().variants:
        raise Refused("this student's goal is not a domain goal: pick a domain first")
    k = kb()
    s = T.spec(goal_id)
    d = k.domains[s.domain]
    goal = d.goals.get(s.goal) if s.goal else None
    if op == "set_goal":
        return switch(goal_id, ref)
    if op in ("add_track", "remove_track"):
        t = _track(d, ref)
        if op == "add_track":
            dep = T.canonical_depth(k, d, t.track_id, depth or T.FULL)
            label = t.name if dep == T.FULL else f"{t.name} ({_depth_label(dep).lower()})"
            depths = tuple((x, y) for x, y in s.depths if x != t.track_id) + (((t.track_id, dep),) if dep != T.FULL else ())
            if t.track_id in s.tracks:
                if goal is None and t.always_on:
                    raise Refused(f"{t.name} is the base of every {d.name} roadmap and is already in full")
                if s.depth(t.track_id) == dep:
                    raise Refused(f"{t.name} is already in the roadmap at {_depth_label(dep)}")
                new = T.remake(k, s, depths=depths)
                more = "deeper" if dep > s.depth(t.track_id) else "less deep"
                return new, f"Go {more} in {t.name}: {_depth_label(dep)}"
            if goal is None and t.always_on:
                raise Refused(f"{t.name} is already in the roadmap")
            new = T.remake(k, s, tracks=(*s.tracks, t.track_id), depths=depths)
            if new == goal_id:
                raise Refused(f"{goal.name if goal else 'Your roadmap'} already covers all of {label}")
            return new, f"Add {label} to the roadmap"
        if goal is None and t.always_on:
            raise Refused(f"{t.name} is the base of every {d.name} roadmap and can't be removed")
        if t.track_id not in s.tracks:
            raise Refused(f"{t.name} is not in the roadmap")
        return T.remake(k, s, tracks=tuple(x for x in s.tracks if x != t.track_id), depths=tuple((x, y) for x, y in s.depths if x != t.track_id)), f"Remove {t.name} from the roadmap"

    if op not in ("add_topic", "remove_topic"):
        raise Refused(f"unknown change {op!r}")
    ref = k.resolve(ref)
    if not k.in_domain(ref, s.domain):
        raise Refused(f"{ref!r} is not a {d.name} topic: use find_topic for its id")
    name = k.topics[ref].name
    planned = T.topics(k, goal_id)
    if op == "add_topic":
        if ref in planned:
            raise Refused(f"{name} is already in the roadmap")
        return T.remake(k, s, add=(*s.add, ref), drop=tuple(x for x in s.drop if x != ref)), f"Add {name} (and what it needs first)"
    if ref not in planned:
        raise Refused(f"{name} is not in the roadmap")
    new = T.remake(k, s, add=tuple(x for x in s.add if x != ref), drop=(*s.drop, ref))
    blockers = T.needed_by(k, new, ref)
    if blockers:
        names = ", ".join(k.topics[b].name for b in blockers[:3])
        raise Refused(f"{name} can't be taken out: {names} {'needs' if len(blockers) == 1 else 'need'} it first. Remove {'that' if len(blockers) == 1 else 'those'} too, or keep it.")
    try:
        k.variants[new]
    except KeyError as exc:
        raise Refused(str(exc)) from None
    return new, f"Remove {name} from the roadmap"


def start_id(domain: str, tracks: list[str] | None = None, goal: str | None = None) -> str:
    """The goal id for a new student: a career goal, or the domain's base track, plus any tracks they picked."""
    try:
        return T.make_id(kb(), domain, tracks or [], goal=goal)
    except KBError as exc:
        raise Refused(str(exc)) from None
