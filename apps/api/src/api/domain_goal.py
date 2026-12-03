"""The student's domain goal: which tracks and topics it has, and the goal id after adding or removing one.

The goal id is the whole state (api/roadmap/tracks.py), so a change is just a new `goal_variant_id`, previewed
and accepted like any other goal change (tools.propose -> decide).
"""

from __future__ import annotations

from typing import Any

from api.engine import kb
from api.roadmap import tracks as T
from api.roadmap.kb import KBError

OPS = ("add_track", "remove_track", "add_topic", "remove_topic")


class Refused(ValueError):
    """The change can't be made as asked; the message says why, in words a student understands."""


def _hours(topics: set[str]) -> float:
    return round(sum(m.minutes for m in kb().modules.values() if m.topic_id in topics) / 60, 1)


def summary(goal_id: str | None) -> dict[str, Any] | None:
    """The domain, every track (on or off, with the hours it adds), and the single topics added or taken out."""
    if not T.is_domain_goal(goal_id) or goal_id not in kb().variants:
        return None
    k = kb()
    domain, tracks, add, drop = T.parse(goal_id)
    d = k.domains[domain]
    planned = T.topics(k, goal_id)
    out_tracks = []
    for t in d.tracks.values():
        on = t.track_id in tracks
        alone = T.closure(k, set(t.targets))
        if t.always_on:
            own = alone & planned
        elif on:
            own = planned - T.topics(k, T.make_id(k, domain, [x for x in tracks if x != t.track_id], add, drop))
        else:
            own = T.topics(k, T.make_id(k, domain, [*tracks, t.track_id], add, drop)) - planned
        out_tracks.append(
            {
                "track_id": t.track_id,
                "name": t.name,
                "description": t.description,
                "always_on": t.always_on,
                "on": on,
                "topics": [{"topic_id": x, "name": k.topics[x].name} for x in sorted(t.targets, key=lambda x: k.topics[x].order)],
                # on: what removing it would take out; off: what adding it would bring in (both after shared topics)
                "hours": _hours(own),
                "new_topics": len(own),
                "hours_alone": _hours(alone),
            }
        )
    return {
        "goal_id": goal_id,
        "domain": domain,
        "domain_name": d.name,
        "name": k.variants[goal_id].name,
        "tracks": out_tracks,
        "added_topics": [{"topic_id": x, "name": k.topics[x].name} for x in add],
        "removed_topics": [{"topic_id": x, "name": k.topics[x].name} for x in drop],
        "topics": len(planned),
        "hours": _hours(planned),
    }


def edit(goal_id: str | None, op: str, ref: str) -> tuple[str, str]:
    """The new goal id after `op` (add_track, remove_track, add_topic, remove_topic) on `ref`, and a one-line label.
    Raises Refused when it can't be done."""
    if not T.is_domain_goal(goal_id) or goal_id not in kb().variants:
        raise Refused("this student's goal is not a domain goal: pick a domain first")
    k = kb()
    domain, tracks, add, drop = T.parse(goal_id)
    d = k.domains[domain]
    if op in ("add_track", "remove_track"):
        t = d.tracks.get(ref) or next((x for x in d.tracks.values() if x.name.lower() == ref.lower()), None)
        if t is None:
            raise Refused(f"{d.name} has no track {ref!r}. Its tracks: {', '.join(x.name for x in d.tracks.values())}")
        if op == "add_track":
            if t.track_id in tracks:
                raise Refused(f"{t.name} is already in the roadmap")
            new = T.make_id(k, domain, [*tracks, t.track_id], add, drop)
            return new, f"Add {t.name} to the roadmap"
        if t.always_on:
            raise Refused(f"{t.name} is the base of every {d.name} roadmap and can't be removed")
        if t.track_id not in tracks:
            raise Refused(f"{t.name} is not in the roadmap")
        return T.make_id(k, domain, [x for x in tracks if x != t.track_id], add, drop), f"Remove {t.name} from the roadmap"

    if op not in ("add_topic", "remove_topic"):
        raise Refused(f"unknown change {op!r}")
    ref = k.resolve(ref)
    if not k.in_domain(ref, domain):
        raise Refused(f"{ref!r} is not a {d.name} topic: use find_topic for its id")
    name = k.topics[ref].name
    planned = T.topics(k, goal_id)
    if op == "add_topic":
        if ref in planned:
            raise Refused(f"{name} is already in the roadmap")
        return T.make_id(k, domain, tracks, [*add, ref], [x for x in drop if x != ref]), f"Add {name} (and what it needs first)"
    if ref not in planned:
        raise Refused(f"{name} is not in the roadmap")
    new = T.make_id(k, domain, tracks, [x for x in add if x != ref], [*drop, ref])
    blockers = T.needed_by(k, new, ref)
    if blockers:
        names = ", ".join(k.topics[b].name for b in blockers[:3])
        raise Refused(f"{name} can't be taken out: {names} {'needs' if len(blockers) == 1 else 'need'} it first. Remove {'that' if len(blockers) == 1 else 'those'} too, or keep it.")
    try:
        k.variants[new]
    except KeyError as exc:
        raise Refused(str(exc)) from None
    return new, f"Remove {name} from the roadmap"


def start_id(domain: str, tracks: list[str] | None = None) -> str:
    """The goal id for a new student: the domain's base track plus any tracks they picked."""
    try:
        return T.make_id(kb(), domain, tracks or [])
    except KBError as exc:
        raise Refused(str(exc)) from None
