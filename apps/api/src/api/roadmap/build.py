"""Build one roadmap: which modules are needed, in what order, on which day.

Pure function of the knowledge base, the profile, the event log and today's date.
No model call and no clock read, so the same inputs always give the same roadmap.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta

from .canon import fingerprint
from .coverage import Booking, bookings, owned
from .daycap import PAUSE_MAX, Day, days_between, term_for
from .enrol import Enrolment, credit_checks, enrolment
from .goals import Lane, allot, check_goals, lanes, other_goals
from .kb import KB, KBError, Variant
from .policy import class_of, r5
from .state import State, build_state


@dataclass
class Item:
    module_id: str
    topic_id: str
    title: str
    level: int
    minutes: int  # planned, pace applied
    own: int  # 0-100: necessity of the module's own skill for this goal
    weight: int  # own, raised to the highest weight among the dependents still in the roadmap
    cls: str  # MUST | SHOULD | COULD
    kind: str  # goal | prerequisite | review | repeat
    reason: str
    one_shot_minutes: int  # 0 when the module cannot be shortened
    form: str = "full"  # full | one_shot | dropped
    focus: bool = False  # the student's focus topic, or something it needs first: comes first, never cut


def focus_set(kb: KB, focus: str | None, nodes, edges) -> set[str]:
    """The focus topic's modules among `nodes`, and every module among them it needs first (all the way down).
    The prerequisites have to come too: otherwise the focus would wait for them, and they would wait their turn."""
    if not focus:
        return set()
    out = {mid for mid in nodes if kb.modules[mid].topic_id == focus}
    parents: dict[str, list[str]] = {}
    for p, d in edges:
        parents.setdefault(d, []).append(p)
    stack = list(out)
    while stack:
        for p in parents.get(stack.pop(), []):
            if p not in out:
                out.add(p)
                stack.append(p)
    return out


def _grade(it: "Item", weight: int, policy: dict) -> None:
    """Set an item's weight and what follows from it: its class and its one-shot length."""
    it.weight = weight
    it.cls = class_of(weight, policy)
    floor = -(-int(it.minutes * policy["one_shot_floor"]) // 5) * 5
    short = max(r5(it.minutes * weight / 100), floor)
    it.one_shot_minutes = 0 if it.cls == "MUST" or short > it.minutes - 5 else short


def reweigh(items: list["Item"], edges: list[tuple[str, str]], policy: dict, alive: set[str]) -> bool:
    """Recompute weights counting only dependents that are still in the roadmap. A prerequisite
    is only as important as what still needs it. Returns True when any weight changed."""
    by_id = {it.module_id: it for it in items}
    deps: dict[str, list[str]] = {}
    for p, d in edges:
        deps.setdefault(p, []).append(d)
    changed = False
    for it in reversed(items):  # items are in study order, so dependents are handled first
        weight = max([it.own] + [by_id[d].weight for d in deps.get(it.module_id, []) if d in alive])
        if weight != it.weight:
            changed = True
            _grade(it, weight, policy)
    return changed


def goal_items(
    kb: KB, variant: Variant, state: State, booked: Mapping[str, object], focus: str | None = None, booked_out: set[str] | None = None
) -> tuple[list[Item], list[tuple[str, str]]]:
    """The goal modules still to do, in study order, and the blocking edges among them. `booked`: the modules a
    course teaches before the goal's date (coverage.owned), which the goal side leaves to the course; the ones the
    goal would otherwise need are added to `booked_out`. `focus`: the topic the student chose to study now; it and
    what it needs first come right after a module already started."""
    policy = kb.policy
    required: dict[str, int] = {}
    necessity: dict[str, int] = {}
    for t in kb.topics.values():
        level = variant.required(t)
        if level is not None:
            required[t.topic_id] = level
            necessity[t.topic_id] = variant.necessity(t)

    def known(m) -> bool:
        return m.module_id in state.finished_at or state.planned_level(m.topic_id) >= m.level

    def satisfied(m) -> bool:
        if known(m):
            return True
        if m.module_id in booked:
            if booked_out is not None:
                booked_out.add(m.module_id)
            return True
        return False

    needed: dict[str, tuple[str, str]] = {}
    for m in kb.modules.values():
        if m.topic_id in required and m.level <= required[m.topic_id] and not satisfied(m):
            needed[m.module_id] = ("goal", "")

    # a provisional or mastered topic: its first module is covered, as long as a later module of the
    # topic is still to do (or was done) to confirm it. A pass never removes a whole topic.
    for topic in sorted(state.skip_first):
        chain = kb.chain.get(topic) or []
        if not chain or chain[0].module_id not in needed:
            continue
        later = [m for m in chain[1:] if m.level <= required.get(topic, 0)]
        if any(m.module_id in needed or m.module_id in state.finished_at for m in later):
            del needed[chain[0].module_id]

    # a weak estimate puts the topic's prerequisite (or a repeat) back in front of the topic;
    # a missed re-check adds one review of the topic's own last finished module
    extra_edges: set[tuple[str, str]] = set()
    floor_weight: dict[str, int] = {}
    for topic, (level, at) in sorted(state.weak.items()):
        targets = []
        if topic in state.recall:
            done = [m for m in kb.chain.get(topic, []) if m.module_id in state.finished_at]
            if done:
                targets.append((done[-1], "repeat", f"missed re-check on {topic}: one review"))
        else:
            for e in sorted((e for e in kb.edges if e.dst == topic), key=lambda e: e.src):
                m = kb.last_module_up_to(e.src, e.level)
                if m is not None:
                    targets.append((m, "review", f"weak estimate on {topic}: review its prerequisite"))
            if not targets:
                for m in kb.chain.get(topic, []):
                    if m.level == level and m.module_id in state.finished_at:
                        targets.append((m, "repeat", f"weak estimate on {topic}: repeat"))
        for m, kind, reason in targets:
            done = state.finished_at.get(m.module_id)
            if done is not None and done > at:
                continue  # already redone since the weak score
            if m.module_id not in needed:
                needed[m.module_id] = (kind, reason)
            floor_weight[m.module_id] = necessity.get(topic, 0)
            # it must come before whatever is still to do in the weak topic
            chain = kb.chain.get(topic, [])
            after = chain[chain.index(m) + 1 :] if m in chain else chain
            for later in after:
                if later.module_id in needed:
                    extra_edges.add((m.module_id, later.module_id))
                    break

    # pull in prerequisites that are not yet satisfied, also from skills outside the goal
    stack = sorted(needed)
    while stack:
        mid = stack.pop()
        for p in kb.prereqs[mid]:
            if p in needed or satisfied(kb.modules[p]):
                continue
            # the covered first module of the same topic: this later module is what confirms it
            if state.covers_first(kb, kb.modules[p]) and kb.modules[p].topic_id == kb.modules[mid].topic_id:
                continue
            needed[p] = ("prerequisite", "")
            stack.append(p)

    edges = sorted(
        {(p, d) for d in needed for p in kb.prereqs[d] if p in needed} | {e for e in extra_edges if e[0] != e[1]}
    )
    deps: dict[str, list[str]] = {mid: [] for mid in needed}
    indeg: dict[str, int] = {mid: 0 for mid in needed}
    for p, d in edges:
        deps[p].append(d)
        indeg[d] += 1

    # weight = necessity of the module's skill, raised to the highest weight among its dependents
    own: dict[str, int] = {}
    for mid in needed:
        m = kb.modules[mid]
        own[mid] = max([necessity.get(t, 0) for t in (m.topic_id, *m.also_topics)] + [floor_weight.get(mid, 0)])
    weight = dict(own)
    plain_order = _topological(sorted(needed), deps, dict(indeg), key=lambda mid: mid)
    for mid in reversed(plain_order):
        for d in deps[mid]:
            weight[mid] = max(weight[mid], weight[d])

    # most necessary skill first; ties keep the order the goal profile lists them in
    listed = list(variant.skills)
    skill_rank = {
        sid: i for i, sid in enumerate(sorted(listed, key=lambda s: (-variant.skills[s].necessity, listed.index(s))))
    }

    def in_progress(mid: str) -> bool:
        started = state.started_at.get(mid)
        done = state.finished_at.get(mid)
        return started is not None and (done is None or started > done)

    focused = focus_set(kb, focus, needed, edges)

    def key(mid: str):
        m = kb.modules[mid]
        t = kb.topics[m.topic_id]
        first = (0 if in_progress(mid) else 1, 0 if mid in focused else 1)
        if variant.stages is not None:  # a domain goal: the basics first, then each track in the order it was added
            return (*first, variant.stages.get(t.topic_id, 99), -weight[mid], t.order, m.level, m.order, mid)
        return (*first, -weight[mid], skill_rank.get(t.skill_id, 999), t.order, m.level, m.order, mid)

    # the band a module's key starts with: started first, then the focus, then stage (domain goals) or weight (fixed
    # goals). A domain goal's band leaves weight out, so the order finishes the skill it is on before an optional
    # topic of it is left for later; weight still decides which skill comes next, so the must-haves of a stage come first.
    band_len = 3
    order = _study_order(sorted(needed), deps, dict(indeg), key, band_len, kb)

    items: list[Item] = []
    for mid in order:
        m = kb.modules[mid]
        kind, reason = needed[mid]
        if kind == "prerequisite":
            reason = "needed before " + min(deps[mid])
        # observed pace: this module level's own shrunk estimate (F-027) when it has enough data, else the overall one
        minutes = max(5, r5(m.minutes * state.pace_for(m.level) / 1000))
        item = Item(mid, m.topic_id, m.title, m.level, minutes, own[mid], 0, "", kind, reason, 0, focus=mid in focused)
        _grade(item, weight[mid], policy)
        items.append(item)
    return items, edges


def merge_goal_items(
    kb: KB, lanes_: list[Lane], state: State, booked: dict[str, list[Booking]], focus: str | None = None, booked_out: set[str] | None = None
):
    """Several goals' modules as one list (strategy B15). A module more than one goal needs is planned once, with
    the highest weight any goal gives it, in the lane of the earliest-due goal that needs it; a prerequisite is
    moved to its dependent's lane when that lane comes first, so prerequisites never wait for a later lane. Each
    goal leaves to the courses what they teach before its own date (`booked`: coverage.bookings).
    Returns the items in study order (lane by lane), the edges, each module's lane index, and the goals needing it."""
    per = [goal_items(kb, kb.variants[lane.variant_id], state, owned(booked, lane.hard), focus, booked_out) for lane in lanes_]
    first: dict[str, Item] = {}
    pos: dict[str, tuple[int, int]] = {}
    needed_by: dict[str, list[int]] = {}
    for li, (its, _) in enumerate(per):
        for pi, it in enumerate(its):
            needed_by.setdefault(it.module_id, []).append(li)
            f = first.get(it.module_id)
            if f is None:
                first[it.module_id] = replace(it)
                pos[it.module_id] = (li, pi)
                continue
            f.own = max(f.own, it.own)
            f.focus = f.focus or it.focus
            if it.weight > f.weight:
                _grade(f, it.weight, kb.policy)
    edges = sorted({e for _, es in per for e in es})
    owner = {mid: lis[0] for mid, lis in needed_by.items()}
    changed = True
    while changed:
        changed = False
        for p, d in edges:
            if owner[p] > owner[d]:
                owner[p] = owner[d]
                changed = True
    deps: dict[str, list[str]] = {mid: [] for mid in first}
    indeg: dict[str, int] = {mid: 0 for mid in first}
    for p, d in edges:
        deps[p].append(d)
        indeg[d] += 1
    # the focus comes before the goals' order (lane by lane); a lane's own focus is already first within it
    order = _topological(sorted(first), deps, indeg, key=lambda mid: (0 if first[mid].focus else 1, owner[mid], pos[mid], mid))
    goals_of = {mid: [lanes_[i].variant_id for i in sorted(set(lis))] for mid, lis in needed_by.items()}
    return [first[mid] for mid in order], edges, owner, goals_of


def _topological(nodes: list[str], deps: dict[str, list[str]], indeg: dict[str, int], key) -> list[str]:
    heap = [(key(n), n) for n in nodes if indeg[n] == 0]
    heapq.heapify(heap)
    out = []
    while heap:
        _, n = heapq.heappop(heap)
        out.append(n)
        for d in deps[n]:
            indeg[d] -= 1
            if indeg[d] == 0:
                heapq.heappush(heap, (key(d), d))
    if len(out) != len(nodes):
        raise ValueError("prerequisite cycle among the needed modules")
    return out


def _study_order(nodes: list[str], deps: dict[str, list[str]], indeg: dict[str, int], key, band_len: int, kb: KB) -> list[str]:
    """A topological order that stays on what is being studied. Of the ready modules in the best one's band (the
    first `band_len` parts of its key: started first, then stage and weight), one of the last module's topic comes
    first, then one of its skill, then the best by key. Without this, skills of equal weight take turns (the first
    topic of each, then the second of each), and a skill's topics end up scattered across the roadmap."""
    keys = {n: key(n) for n in nodes}
    ready = [n for n in nodes if indeg[n] == 0]
    out: list[str] = []
    last: str | None = None
    while ready:
        band = keys[min(ready, key=keys.__getitem__)][:band_len]

        def rank(n: str):
            stay = 2
            if last is not None and keys[n][:band_len] == band:
                m, prev = kb.modules[n], kb.modules[last]
                if m.topic_id == prev.topic_id:
                    stay = 0
                elif kb.topics[m.topic_id].skill_id == kb.topics[prev.topic_id].skill_id:
                    stay = 1
            return (stay, keys[n])

        n = min(ready, key=rank)
        ready.remove(n)
        out.append(n)
        last = n
        for d in deps[n]:
            indeg[d] -= 1
            if indeg[d] == 0:
                ready.append(d)
    if len(out) != len(nodes):
        raise ValueError("prerequisite cycle among the needed modules")
    return out


def to_entries(kb: KB, items: list[Item]) -> list[dict]:
    """Roadmap entries in order. Shortened neighbours of one topic are merged into a one-shot."""
    entries: list[dict] = []
    for it in items:
        if it.form == "dropped":
            continue
        if it.form == "one_shot":
            last = entries[-1] if entries else None
            if last is not None and last["kind"] == "one_shot" and last["topic_id"] == it.topic_id:
                last["modules"].append(it.module_id)
                last["titles"].append(it.title)
                last["minutes"] += it.one_shot_minutes
                last["class"] = min(last["class"], it.cls, key=("MUST", "SHOULD", "COULD").index)
            else:
                entries.append(
                    {
                        "kind": "one_shot",
                        "topic_id": it.topic_id,
                        "modules": [it.module_id],
                        "titles": [it.title],
                        "minutes": it.one_shot_minutes,
                        "class": it.cls,
                    }
                )
        else:
            entry = {
                "kind": "goal",
                "topic_id": it.topic_id,
                "module_id": it.module_id,
                "title": it.title,
                "minutes": it.minutes,
                "class": it.cls,
            }
            if it.kind != "goal":
                entry["why"] = it.reason
            entries.append(entry)
    for e in entries:
        if e["kind"] == "one_shot":
            titles = e.pop("titles")
            if len(titles) == 1:
                e["title"] = f"One-shot: {titles[0]}"
            else:
                e["title"] = f"One-shot: {kb.topics[e['topic_id']].name} ({'; '.join(titles)})"
    return entries


def check_profile(kb: KB, profile: dict) -> None:
    """Reject the optional planning fields when they are malformed, with a named error."""
    weekday = profile.get("hours", {}).get("weekday_minutes")
    if weekday is not None:
        if len(weekday) != 7 or any(int(m) < 0 for m in weekday):
            raise KBError("BAD_HOURS", "hours.weekday_minutes needs 7 minute counts, Monday first, none negative")
    for b in profile.get("breaks") or []:
        try:
            start, end = date.fromisoformat(b["from"]), date.fromisoformat(b["to"])
        except (KeyError, TypeError, ValueError) as exc:
            raise KBError("BAD_BREAK", f"a break needs ISO dates 'from' and 'to': {b}") from exc
        if start > end:
            raise KBError("BAD_BREAK", f"break from {b['from']} ends before it starts ({b['to']})")
        if b.get("kind", "break") not in ("break", "exam"):
            raise KBError("BAD_BREAK", f"a break's kind is 'break' or 'exam': {b}")
    pause = profile.get("exam_pause")
    if pause is not None:
        if not isinstance(pause, dict) or any(not 0 <= int(pause.get(k, 0)) <= top for k, top in PAUSE_MAX.items()):
            raise KBError("BAD_PAUSE", "exam_pause needs " + ", ".join(f"{k} between 0 and {top} days" for k, top in PAUSE_MAX.items()))
    seen: set[str] = set()
    for t in profile.get("extra_tasks") or []:
        tid = t.get("id")
        if not tid or tid in seen:
            raise KBError("BAD_TASK", f"extra task needs a unique id: {t}")
        seen.add(tid)
        if t.get("topic_id") not in kb.topics:
            raise KBError("UNKNOWN_TOPIC", f"extra task {tid} names topic {t.get('topic_id')}")
        if t.get("after_module") is not None and t["after_module"] not in kb.modules:
            raise KBError("UNKNOWN_MODULE", f"extra task {tid} names module {t['after_module']}")
        if int(t.get("minutes", 0)) <= 0:
            raise KBError("BAD_MINUTES", f"extra task {tid} has {t.get('minutes')} minutes")
    focus = profile.get("focus")
    if focus is not None and focus not in kb.topics:
        raise KBError("UNKNOWN_TOPIC", f"the focus names topic {focus}")
    check_goals(kb, profile)


PROVE_AT = 0.85  # the estimate at which "prove it" is booked (docs/assessment/mastery-checks.md, 4)
PROVE_MINUTES = 35
PROVE_TRIES = 3  # a practical counts up to three times (api/answers.py PRACTICAL_COUNTED)
PROVE = "prove:"


def prove_tasks(kb: KB, profile: dict, state: State) -> list[dict]:
    """The "prove it" tasks the planner books: one hands-on task, 25-40 minutes, for each goal topic that needs
    level 3, has a task in the bank, and whose estimate has reached PROVE_AT without a hands-on pass yet. It goes
    in after the topic's last module, like a test the student added. Once done it is not booked again, unless the
    task wasn't passed: then once more, up to PROVE_TRIES. Skipping it leaves the topic at level 2."""
    goal = profile.get("goal") or {}
    variant = kb.variants.get(goal.get("variant_id", ""))
    if variant is None or not kb.hands_on:
        return []
    out = []
    for topic_id, ts in sorted(state.topics.items()):
        topic = kb.topics.get(topic_id)
        if topic is None or topic_id not in kb.hands_on or ts.hands_on or (variant.required(topic) or 0) < 3:
            continue
        if ts.estimate < PROVE_AT or ts.status == "stuck":
            continue
        tries = sum(1 for tid in state.finished_at if tid.startswith(f"{PROVE}{topic_id}:"))
        if tries >= PROVE_TRIES:
            continue
        out.append({"id": f"{PROVE}{topic_id}:{tries + 1}", "topic_id": topic_id, "title": f"Prove it: {topic.name}", "minutes": PROVE_MINUTES})
    return out


TESTOUT = "testout:"
TESTOUT_MINUTES = 15
TESTOUT_MIN_MCQ = 3  # multiple-choice questions a topic needs in the bank before it can be tested out
TESTOUT_MCQ = 6  # asked at most
TESTOUT_PASS = 0.7  # the share right to pass, from at least TESTOUT_MIN_MCQ answers


def testout_tasks(kb: KB, profile: dict, state: State) -> list[dict]:
    """The test-out checks the planner books (docs/roadmap/semester-and-roadmap.md, 3.3): one short check, about 15 minutes,
    for each topic a passed course covers that the bank can check and nothing has tested yet (state.testing), when a
    goal still needs one of its modules up to the grade's level (the course's level, at most 2 for B or better and 1
    for B- to D). They come first in the
    roadmap. Until a check is taken those modules are left out; a pass keeps them out, a fail brings them back."""
    variants = [kb.variants.get((g or {}).get("variant_id", "")) for g in (profile.get("goal"), *(profile.get("goals") or []))]
    variants = [v for v in variants if v is not None]
    out = []
    for topic_id, lvl in sorted(state.testing.items()):
        topic = kb.topics.get(topic_id)
        if topic is None or f"{TESTOUT}{topic_id}" in state.finished_at:
            continue
        need = max((v.required(topic) or 0 for v in variants), default=0)
        if not any(m.level <= min(lvl, need) and m.module_id not in state.finished_at for m in kb.chain.get(topic_id, [])):
            continue
        out.append({"id": f"{TESTOUT}{topic_id}", "topic_id": topic_id, "title": f"Test out: {topic.name}", "minutes": TESTOUT_MINUTES, "first": True})
    return out


def with_prove_tasks(kb: KB, profile: dict, state: State) -> dict:
    """The profile with the booked "prove it" and test-out tasks among its extra tasks. Unchanged when there are none."""
    booked = testout_tasks(kb, profile, state) + prove_tasks(kb, profile, state)
    if not booked:
        return profile
    return {**profile, "extra_tasks": [*(profile.get("extra_tasks") or []), *booked]}


def add_extra_tasks(kb: KB, profile: dict, state: State, entries: list[dict]) -> list[dict]:
    """Put the student's extra tasks (tests, practice) into the goal entries. Each goes after
    `after_module` when that is in the roadmap, else after the last entry of its topic, else after
    the last entry of an earlier topic of the same skill, else first. A task marked `first` (a test-out
    check) goes at the start, in the order given."""
    out = list(entries)
    leading = 0
    for t in profile.get("extra_tasks") or []:
        if t.get("first") and t["id"] not in state.finished_at:
            topic = kb.topics[t["topic_id"]]
            out.insert(leading, {"kind": "extra", "task_id": t["id"], "topic_id": topic.topic_id, "title": t.get("title") or f"Extra task: {topic.name}", "minutes": int(t["minutes"])})
            leading += 1
    for t in profile.get("extra_tasks") or []:
        if t.get("first"):
            continue
        if t["id"] in state.finished_at:
            continue
        topic = kb.topics[t["topic_id"]]
        entry = {
            "kind": "extra",
            "task_id": t["id"],
            "topic_id": topic.topic_id,
            "title": t.get("title") or f"Extra task: {topic.name}",
            "minutes": int(t["minutes"]),
        }

        def last_index(test) -> int | None:
            hits = [i for i, e in enumerate(out) if test(e)]
            return hits[-1] if hits else None

        after = t.get("after_module")
        at = None
        if after is not None:
            at = last_index(lambda e: after in (e.get("modules") or [e.get("module_id")]))
        if at is None:
            at = last_index(lambda e: e["topic_id"] == topic.topic_id)
        if at is None:
            at = last_index(
                lambda e: kb.topics[e["topic_id"]].skill_id == topic.skill_id and kb.topics[e["topic_id"]].order <= topic.order
            )
        out.insert(0 if at is None else at + 1, entry)
    return out


def _take(left: int, cap: int, min_part: int) -> int:
    """Minutes of a piece of work to put into `cap` free minutes. 0 means try the next day."""
    if cap >= left:
        return left
    if cap < min_part:
        return 0
    if left - cap >= min_part:
        return cap
    part = left - min_part
    return part if part >= min_part else 0


def _part_floor(caps, min_part: int) -> int:
    """The shortest part a module is cut into: min_part_minutes, or the student's longest goal day when that is
    shorter. Otherwise a student whose days never give the goal min_part minutes gets no goal work at all."""
    best = max(caps, default=0)
    return min(min_part, best) if best > 0 else min_part


def _place(left: int, caps: list[int], start: int, stop: int, floor: int) -> list[tuple[int, int]] | None:
    """The pieces (day index, minutes) of `left` minutes over days start..stop-1 with `caps` free minutes, or None
    when it does not fit. Parts are at least `floor` long, with one exception: when the rest can't be cut into
    parts that long and no later day takes it whole, the day takes what fits and the last part is short. Without
    that, a 90-minute module on 40-minute days took 40, then waited forever for a day that holds the other 50, and
    everything after it went unplaced (B5)."""
    best_after = [0] * (stop + 1)  # the largest cap after day k
    for k in range(stop - 2, start - 1, -1):
        best_after[k] = max(caps[k + 1], best_after[k + 1])
    pieces: list[tuple[int, int]] = []
    j = start
    while left > 0 and j < stop:
        take = _take(left, caps[j], floor)
        if take == 0 and caps[j] >= floor and best_after[j] < left:
            take = min(caps[j], left)
        if take > 0:
            pieces.append((j, take))
            left -= take
        if left > 0:
            j += 1
    return pieces if left == 0 else None


# why semester work is short: only the mid-sem one is placed after all, before the end-sems
MIDSEM_SHORT = "does not fit before the mid-sem"
EXAM_SHORT = "does not fit before its exam"


def course_work(kb: KB, booked: dict[str, list[Booking]], state: State, goal_side: set[str]) -> list[Booking]:
    """What the semester side studies: each module a course teaches (coverage.bookings), in the first course that
    teaches it, unless it is done, already shown, or on the goal side (a goal due before the course teaches it now).
    A provisional topic's first module is left out while a later module of the topic is studied, as on the goal
    side (state.skip_first)."""
    out = [
        bs[0]
        for mid, bs in sorted(booked.items())
        if mid not in goal_side and mid not in state.finished_at and state.planned_level(bs[0].topic_id) < kb.modules[mid].level
    ]
    studied = {b.module_id for b in out} | goal_side | set(state.finished_at)
    return [
        b for b in out
        if not (state.covers_first(kb, kb.modules[b.module_id]) and any(x.module_id in studied for x in kb.chain[b.topic_id][1:]))
    ]


def _semester(kb: KB, enrolled: Enrolment, state: State, days: list[Day], course: list[Booking] = ()):
    """Place semester study. The work comes first: the modules each course teaches (`course`, see course_work) and
    its syllabus units when the catalogue has them, each released evenly over its half of the term and due before
    that half's exams. Every day's minutes go to released work, earliest due first, so the term's courses move
    together. Work that no longer fits the semester minutes before its exam takes goal minutes now. The rest of the
    minutes are revision or self-study blocks, shared out by credits, counting the work each course already got.
    Returns entries per day, goal minutes taken per day, and what cannot be met."""
    policy = kb.policy
    min_part, block = policy["min_part_minutes"], policy["semester_block_minutes"]
    entries: dict[date, list[dict]] = {d.date: [] for d in days}
    spill: dict[date, int] = {d.date: 0 for d in days}
    shortfall: list[dict] = []
    horizon = days[-1].date if days else None
    by_term: dict[str, list[Booking]] = {}
    for b in course:
        by_term.setdefault(b.term_id, []).append(b)

    for term in kb.terms:
        tdays = [d for d in days if d.term_id == term.term_id]
        if not tdays:
            continue
        courses = enrolled.get(term.term_id)
        if courses == []:
            continue
        if courses is None:
            courses = [("", "Semester courses (not in the catalogue)", 1)]
        courses = [(cid, name, max(1, credits)) for cid, name, credits in courses]
        course_ids = [c[0] for c in courses if c[0]]
        total_credits = sum(c[2] for c in courses)

        one = timedelta(days=1)
        work: list[dict] = []
        for ci, cid in enumerate(course_ids):
            course_units = kb.units.get(cid, [])
            windows = (
                ([u for u in course_units if u.before_midsem], term.teaching_start, term.midsem[0] - one, term.midsem[0] - one),
                ([u for u in course_units if not u.before_midsem], term.midsem[1] + one, term.teaching_end, term.endsem[0] - one),
            )
            for group, start, window_end, due in windows:
                span = max(1, (window_end - start).days + 1)
                for k, u in enumerate(group):
                    if u.unit_id in state.finished_at:
                        continue
                    release = start + timedelta(days=(k * span) // len(group))
                    work.append({
                        "ids": {"unit_id": u.unit_id}, "course_id": u.course_id, "title": u.title, "release": release, "due": due,
                        "then": term.endsem[0] - one if u.before_midsem else None, "left": u.minutes, "ci": ci, "order": u.order,
                    })
        for b in by_term.get(term.term_id, []):
            m = kb.modules[b.module_id]
            work.append({
                "ids": {"module_id": b.module_id, "topic_id": b.topic_id, "course": b.course},
                "course_id": b.course_id,
                "title": f"{b.course} · {m.title}",
                "release": b.release,
                "due": b.due,
                "then": term.endsem[0] - one if b.due < term.midsem[0] else None,
                "left": max(5, r5(m.minutes * state.pace_for(m.level) / 1000)),
                "ci": course_ids.index(b.course_id) if b.course_id in course_ids else len(course_ids),
                "order": b.pos,
            })

        def order(w: dict):
            return (w["due"], w["release"], w["ci"], w["order"], next(iter(w["ids"].values())))

        def short(w: dict, reason: str) -> dict:
            key = "unit_id" if "unit_id" in w["ids"] else "module_id"
            return {key: w["ids"][key], "course_id": w["course_id"], "minutes": w["left"], "reason": reason}

        def catch_up(day: date, report: bool) -> None:
            """Work due before the mid-sem and not done by then is due before the end-sems: the end-sems examine it too."""
            moved = False
            for w in work:
                if w["left"] > 0 and w["due"] < day and w["then"] is not None:
                    if report:
                        shortfall.append(short(w, MIDSEM_SHORT))
                    w["due"], w["then"], moved = w["then"], None, True
            if moved:
                work.sort(key=order)

        work.sort(key=order)
        catch_up(tdays[0].date, False)
        for w in work:
            if w["due"] < tdays[0].date:
                shortfall.append(short(w, "its exam has passed"))
                w["left"] = 0

        deficit = {c[0]: 0 for c in courses}

        def credit(cid: str, size: int) -> None:
            """A course got `size` semester minutes: every course is owed its share of them, by credits."""
            for c in courses:
                deficit[c[0]] += c[2] * size
            deficit[cid] -= total_credits * size

        def place_units(day: Day, cap: int, released_only: bool) -> int:
            used = 0
            for w in work:
                if w["left"] <= 0 or w["due"] < day.date or (released_only and w["release"] > day.date):
                    continue
                take = _take(w["left"], cap - used, min_part)
                if take <= 0:
                    break
                entries[day.date].append({"kind": "semester", "course_id": w["course_id"], **w["ids"], "title": w["title"], "minutes": take})
                if w["course_id"] in deficit:
                    credit(w["course_id"], take)
                w["left"] -= take
                used += take
            return used

        # work due after the roadmap ends goes on after it: only what is due inside it can run short
        dues = sorted({d for w in work for d in (w["due"], w["then"]) if d is not None and (horizon is None or d <= horizon)})
        for i, day in enumerate(tdays):
            catch_up(day.date, True)
            used = place_units(day, day.semester, True)
            # work that cannot be finished in the semester minutes left before its exam takes goal minutes now
            gap = 0
            for due in dues:
                if due < day.date:
                    continue
                demand = sum(w["left"] for w in work if day.date <= w["due"] <= due)
                supply = sum(d.semester for d in tdays[i + 1 :] if d.date <= due)
                gap = max(gap, demand - supply)
            if gap > 0 and day.goal > 0:
                rest_sem = day.semester - used
                extra = place_units(day, rest_sem + min(gap, day.goal), False)
                over = max(0, extra - rest_sem)
                spill[day.date] += over
                used += extra - over
            rest = day.semester - used
            while rest >= min_part:
                size = min(block, rest)
                if rest - size < min_part:
                    size = rest
                # the course owed most once these minutes are shared out (credit() below adds them)
                cid, name, _ = max(courses, key=lambda c: (deficit[c[0]] + c[2] * size, -courses.index(c)))
                credit(cid, size)
                taught = kb.units.get(cid) or any(w["course_id"] == cid for w in work)
                entry = {"kind": "semester", "title": f"{name}: {'revision' if taught else 'self-study'}", "minutes": size}
                if cid:
                    entry["course_id"] = cid
                entries[day.date].append(entry)
                rest -= size
        for w in work:
            if w["left"] > 0 and (horizon is None or w["due"] <= horizon):
                shortfall.append(short(w, EXAM_SHORT))

    # a module studied over several days is numbered in parts, as on the goal side
    pieces: dict[str, int] = {}
    for d in days:
        for e in entries[d.date]:
            if "module_id" in e:
                pieces[e["module_id"]] = pieces.get(e["module_id"], 0) + 1
    seen: dict[str, int] = {}
    for d in days:
        for e in entries[d.date]:
            mid = e.get("module_id")
            if mid is not None and pieces[mid] > 1:
                seen[mid] = seen.get(mid, 0) + 1
                e["part"] = f"{seen[mid]}/{pieces[mid]}"
    return entries, spill, shortfall


def _course_ready(days: list[Day], sem_entries: dict[date, list[dict]], shortfall: list[dict], booked: Mapping[str, Booking]) -> dict[str, int]:
    """Each module a course teaches for the goal -> the first day (an index into `days`) the goal side may build
    on it: the day its last piece is placed in the course's study, or, when the course doesn't place all of it
    here (a later term, college courses off, a shortfall), the day after it is due."""
    last: dict[str, int] = {}
    for k, d in enumerate(days):
        for e in sem_entries[d.date]:
            if "module_id" in e:
                last[e["module_id"]] = k
    short = {s.get("module_id") for s in shortfall if s["reason"] != MIDSEM_SHORT}
    start = days[0].date if days else date.min
    return {mid: last[mid] if mid in last and mid not in short else (b.due - start).days + 1 for mid, b in booked.items()}


def _semester_side(kb: KB, profile: dict, state: State, days: list[Day], enrolled: Enrolment, course: list[Booking]):
    if profile.get("include_semester", True):
        return _semester(kb, enrolled, state, days, course)
    return {d.date: [] for d in days}, {d.date: 0 for d in days}, []


def _entry_modules(entry: dict) -> list[str]:
    return entry.get("modules") or ([entry["module_id"]] if "module_id" in entry else [])


def schedule(
    kb: KB, profile: dict, state: State, today: date, hard_date: date, goal_entries: list[dict], extra: int = 0,
    course: list[Booking] = (), booked: Mapping[str, Booking] | None = None,
) -> dict:
    """Place the semester study (`course`: course_work), then the goal entries in order. An entry that builds on a
    module a course teaches (`booked`) waits for the course (_course_ready); the entries after it don't wait with
    it unless they need it too."""
    policy = kb.policy
    min_part = policy["min_part_minutes"]
    enrolled = enrolment(kb, profile, today)
    days = days_between(kb, profile, today, hard_date, extra, enrolled)
    sem_entries, spill, sem_shortfall = _semester_side(kb, profile, state, days, enrolled, course)
    ready = _course_ready(days, sem_entries, sem_shortfall, booked or {})

    free = {d.date: d.goal - spill[d.date] for d in days}
    floor = _part_floor(free.values(), min_part)
    capacity = sum(c for c in free.values() if c >= floor)  # minutes too short for a part are not room for goal work
    placed: dict[date, list[dict]] = {d.date: [] for d in days}
    unplaced: list[dict] = []
    finish: date | None = None
    last_day: dict[str, int] = {}
    di = 0
    for entry in goal_entries:
        if unplaced:  # keep the order: nothing is placed after something that did not fit
            unplaced.append(dict(entry))
            continue
        mids = _entry_modules(entry)
        prereqs = [p for m in mids for p in kb.prereqs[m] if p not in mids]
        start = max([di] + [last_day[p] for p in prereqs if p in last_day])
        wait = max([start] + [ready[p] for p in prereqs if p in ready])
        at = _place(entry["minutes"], [free[d.date] for d in days], wait, len(days), floor)
        if at is None:
            unplaced.append(dict(entry))
            continue
        j = at[-1][0]
        pieces = [(days[k].date, minutes) for k, minutes in at]
        for n, (day, minutes) in enumerate(pieces, 1):
            piece = dict(entry, minutes=minutes)
            if len(pieces) > 1:
                piece["part"] = f"{n}/{len(pieces)}"
            placed[day].append(piece)
            free[day] -= minutes
        for m in mids:
            last_day[m] = j
        if wait == di:  # an entry that waited for a course (or for one that did) doesn't hold up the next
            di = j
        finish = max(finish, pieces[-1][0]) if finish else pieces[-1][0]

    needed = sum(e["minutes"] for e in goal_entries)
    spread = state.spread / 1000
    variance = sum((spread * e["minutes"]) ** 2 for e in goal_entries)
    buffer = max(policy["buffer_z"] * math.sqrt(variance), policy["buffer_min_share"] * needed)
    buffer = -(-int(math.ceil(buffer)) // 5) * 5 if needed else 0
    slack = sum(free[d.date] for d in days if (finish is None or d.date >= finish) and free[d.date] >= floor)
    missing = sum(e["minutes"] for e in unplaced)
    fits = not unplaced and slack >= buffer

    out_days = []
    for d in days:
        day_entries = sem_entries[d.date] + placed[d.date]
        if day_entries:
            out_days.append(
                {
                    "date": d.date.isoformat(),
                    "kind": d.kind,
                    "minutes": {"available": d.base, "semester": d.semester + spill[d.date], "goal": d.goal - spill[d.date]},
                    "entries": day_entries,
                }
            )
    return {
        "days": out_days,
        "unplaced": unplaced,
        "semester_shortfall": sem_shortfall,
        "fits": fits,
        "summary": {
            "goal_minutes": needed,
            "goal_capacity_minutes": capacity,
            "buffer_minutes": buffer,
            "slack_minutes": slack,
            "shortfall_minutes": 0 if fits else missing + max(0, buffer - slack),
            "finish_date": finish.isoformat() if finish else None,
        },
    }


def schedule_multi(
    kb: KB, profile: dict, state: State, today: date, lanes_: list[Lane], lane_entries: list[list[dict]], shared: dict[str, list[int]], extra: int = 0,
    course: list[Booking] = (), booked: Mapping[str, Booking] | None = None,
) -> dict:
    """schedule() for several goals (strategy B15). Each day's goal minutes are allotted to the goals in blocks, so
    every goal gets its share over the week (goals.allot). Lanes are placed in order, the earliest-due goal first;
    each lane's entries go, in order, into its own minutes up to its own date. A module that several goals need
    (`shared`: module -> lane indices) may also use the minutes of those other goals, so shared work comes first in
    every share it belongs to; a piece paid from more than one goal says so in `paid_by`. An entry starts no earlier
    than the day its prerequisites in an earlier lane end (on that day it comes after them). Every goal keeps its own
    buffer, slack and status; the summary adds them up, and the roadmap fits only if every goal fits. As in
    schedule(), an entry that builds on a module a course teaches (`booked`) waits for the course."""
    policy = kb.policy
    min_part = policy["min_part_minutes"]
    enrolled = enrolment(kb, profile, today)
    days = days_between(kb, profile, today, max(lane.hard for lane in lanes_), extra, enrolled)
    sem_entries, spill, sem_shortfall = _semester_side(kb, profile, state, days, enrolled, course)
    ready = _course_ready(days, sem_entries, sem_shortfall, booked or {})

    floor = _part_floor([d.goal - spill[d.date] for d in days], min_part)
    caps = allot([(d.date, d.goal - spill[d.date]) for d in days], lanes_, floor)
    free = [[c[li] for c in caps] for li in range(len(lanes_))]
    placed: dict[date, list[dict]] = {d.date: [] for d in days}
    last_day: dict[str, int] = {}  # module -> index of the day its last piece is on
    lost: set[str] = set()  # modules that did not fit: what needs them cannot be placed either
    spread = state.spread / 1000
    unplaced_all: list[dict] = []
    per_goal: list[dict] = []
    for li, lane in enumerate(lanes_):
        capacity = sum(c[li] for c in caps if c[li] >= floor)
        unplaced: list[dict] = []
        finish: int | None = None
        di = 0
        for entry in lane_entries[li]:
            mids = entry.get("modules") or ([entry["module_id"]] if "module_id" in entry else [])
            prereqs = [p for m in mids for p in kb.prereqs[m] if p not in mids]
            if unplaced or any(p in lost for p in prereqs):
                unplaced.append(dict(entry))
                lost.update(mids)
                continue
            payers = [li] + sorted({g for m in mids for g in shared.get(m, [])} - {li})
            j = max([di] + [last_day[p] for p in prereqs if p in last_day])
            wait = max([j] + [ready[p] for p in prereqs if p in ready])
            stop = sum(1 for d in days if d.date <= lane.hard)  # due by this goal's own date
            pieces = _place(entry["minutes"], [sum(free[g][k] for g in payers) for k in range(len(days))], wait, stop, floor)
            if pieces is None:
                unplaced.append(dict(entry))
                lost.update(mids)
                continue
            for n, (k, minutes) in enumerate(pieces, 1):
                piece = dict(entry, minutes=minutes)
                if len(pieces) > 1:
                    piece["part"] = f"{n}/{len(pieces)}"
                paid: dict[str, int] = {}
                due = minutes
                for g in payers:
                    c = min(free[g][k], due)
                    if c > 0:
                        paid[lanes_[g].variant_id] = c
                        free[g][k] -= c
                        due -= c
                if len(paid) > 1 or lane.variant_id not in paid:
                    piece["paid_by"] = paid
                placed[days[k].date].append(piece)
            for m in mids:
                last_day[m] = pieces[-1][0]
            if wait == j:  # an entry that waited for a course doesn't hold up the next
                di = pieces[-1][0]
            finish = max(finish, pieces[-1][0]) if finish is not None else pieces[-1][0]
        needed = sum(e["minutes"] for e in lane_entries[li])
        variance = sum((spread * e["minutes"]) ** 2 for e in lane_entries[li])
        buffer = max(policy["buffer_z"] * math.sqrt(variance), policy["buffer_min_share"] * needed)
        buffer = -(-int(math.ceil(buffer)) // 5) * 5 if needed else 0
        slack = sum(free[li][k] for k in range(len(days)) if (finish is None or k >= finish) and free[li][k] >= floor)
        fits = not unplaced and slack >= buffer
        missing = sum(e["minutes"] for e in unplaced)
        per_goal.append(
            {
                "variant_id": lane.variant_id,
                "name": kb.variants[lane.variant_id].name,
                "rank": lane.rank,
                "primary": lane.primary,
                "share": lane.share,
                "hard_date": lane.hard.isoformat(),
                "status": "fits" if fits else "does_not_fit",
                "goal_minutes": needed,
                "goal_capacity_minutes": capacity,
                "buffer_minutes": buffer,
                "slack_minutes": slack,
                "shortfall_minutes": 0 if fits else missing + max(0, buffer - slack),
                "finish_date": days[finish].date.isoformat() if finish is not None else None,
            }
        )
        unplaced_all += unplaced

    finishes = [g["finish_date"] for g in per_goal if g["finish_date"]]
    out_days = []
    for d in days:
        day_entries = sem_entries[d.date] + placed[d.date]
        if day_entries:
            out_days.append(
                {
                    "date": d.date.isoformat(),
                    "kind": d.kind,
                    "minutes": {"available": d.base, "semester": d.semester + spill[d.date], "goal": d.goal - spill[d.date]},
                    "entries": day_entries,
                }
            )
    return {
        "days": out_days,
        "unplaced": unplaced_all,
        "semester_shortfall": sem_shortfall,
        "fits": all(g["status"] == "fits" for g in per_goal),
        "goals": per_goal,
        "summary": {
            "goal_minutes": sum(g["goal_minutes"] for g in per_goal),
            "goal_capacity_minutes": sum(g["goal_capacity_minutes"] for g in per_goal),
            "buffer_minutes": sum(g["buffer_minutes"] for g in per_goal),
            "slack_minutes": sum(g["slack_minutes"] for g in per_goal),
            "shortfall_minutes": sum(g["shortfall_minutes"] for g in per_goal),
            "finish_date": max(finishes) if finishes else None,
        },
    }


def previous_forms(plan: dict) -> dict[str, str]:
    """Each goal module's form in a saved plan: full, one_shot, or dropped (cut)."""
    forms = {mid: m["form"] for mid, m in plan.get("modules", {}).items() if m.get("form") in ("full", "one_shot")}
    forms.update({c["module_id"]: "dropped" for c in plan.get("cuts", []) if c.get("action") == "dropped"})
    return forms


def build_plan(
    kb: KB,
    profile: dict,
    events: list[dict],
    today: date,
    mode: str = "full",
    version: int = 1,
    extra_minutes: int = 0,
    hard_date: date | None = None,
    finish_by: date | None = None,
    previous: dict | None = None,
) -> dict:
    """mode "full" keeps every needed module. mode "compress" shortens and drops until the goal
    work fits before the hard date and, when `finish_by` is given, also ends on or before it. `previous` is the
    student's current plan: compress then keeps each module's form from it where it can, so a replan changes little."""
    if mode not in ("full", "compress"):
        raise ValueError(f"unknown mode: {mode}")
    goal = profile["goal"]
    variant = kb.variants[goal["variant_id"]]
    hard = hard_date or date.fromisoformat(goal["hard_date"])
    check_profile(kb, profile)
    state = build_state(kb, profile, events)
    profile = with_prove_tasks(kb, profile, state)
    # several goals (B15): only when the profile lists other goals, so a one-goal roadmap is built exactly as before
    lanes_ = lanes(profile, hard) if other_goals(profile) else None
    # what this term's and later courses teach (coverage.py): the goal side leaves it to them
    booked = bookings(kb, profile, today)
    left_to_courses: set[str] = set()  # modules a goal needs that a course teaches before its date
    if lanes_ is None:
        mine = owned(booked, hard)
        items, edges = goal_items(kb, variant, state, mine, profile.get("focus"), left_to_courses)
    else:
        items, edges, owner, goals_of = merge_goal_items(kb, lanes_, state, booked, profile.get("focus"), left_to_courses)
        mine = {}
        for lane in reversed(lanes_):  # the earliest goal's view of a module wins
            mine.update(owned(booked, lane.hard))
    tasks = [t for t in profile.get("extra_tasks") or [] if t["id"] not in state.finished_at]
    task_minutes = sum(int(t["minutes"]) for t in tasks)

    def run() -> dict:
        goal_side = {it.module_id for it in items if it.form != "dropped"}
        course = course_work(kb, booked, state, goal_side)
        waits = {mid: b for mid, b in mine.items() if mid not in goal_side}
        if lanes_ is None:
            entries = add_extra_tasks(kb, profile, state, to_entries(kb, items))
            return schedule(kb, profile, state, today, hard, entries, extra_minutes, course, waits)
        per_lane = []
        for li, lane in enumerate(lanes_):
            entries = to_entries(kb, [it for it in items if owner[it.module_id] == li])
            if lane.primary:  # the student's extra tasks belong to the primary goal
                entries = add_extra_tasks(kb, profile, state, entries)
            per_lane.append([dict(e, goal=lane.variant_id) for e in entries])
        shared = {mid: [lanes_.index(lane) for lane in lanes_ if lane.variant_id in vids] for mid, vids in goals_of.items() if len(vids) > 1}
        return schedule_multi(kb, profile, state, today, lanes_, per_lane, shared, extra_minutes, course, waits)

    def over(s: dict) -> int:
        """Goal minutes that break the target: past the hard date (buffer included) or past finish_by."""
        late = 0
        if finish_by is not None:
            limit = finish_by.isoformat()
            late = sum(e["minutes"] for day in s["days"] if day["date"] > limit for e in day["entries"] if e["kind"] != "semester")
        return s["summary"]["shortfall_minutes"] + late

    note = None
    sched = run()
    if mode == "compress" and over(sched) > 0:
        from .compress import select  # imported here so a full build never loads the solver

        # extra tasks are never cut, so the modules get what is left after them
        budget = sched["summary"]["goal_minutes"] - task_minutes - over(sched)
        keep = previous_forms(previous) if previous else None
        forced: set[str] = set()  # dropped for good, so weights only ever go down and this settles
        for _ in range(400):
            forms = select(items, edges, budget, kb.policy, forced, keep)
            if forms is None:
                # nothing is left to cut: only MUST remains
                forms = {it.module_id: "full" if it.cls == "MUST" or it.focus else "dropped" for it in items}
            alive = {mid for mid, form in forms.items() if form != "dropped"}
            # a module that is only there as a prerequisite goes when nothing left needs it
            idle = {
                it.module_id
                for it in items
                if it.kind == "prerequisite" and it.module_id in alive and not any(d in alive for p, d in edges if p == it.module_id)
            }
            if reweigh(items, edges, kb.policy, alive - idle) or idle:
                forced |= (set(forms) - alive) | idle
                continue
            for it in items:
                it.form = forms[it.module_id]
            sched = run()
            if all(it.form != "one_shot" and (it.cls == "MUST" or it.focus or it.form == "dropped") for it in items):
                if over(sched) > 0:
                    target = f"by {finish_by.isoformat()}" if finish_by is not None else "before the hard date"
                    note = f"MUST modules alone do not fit {target}"
                break
            if over(sched) == 0:
                break
            budget = min(budget, sched["summary"]["goal_minutes"] - task_minutes) - max(5, over(sched))
        else:
            raise RuntimeError("compress did not settle")
    fits = sched["fits"] and over(sched) == 0

    cuts = [
        {
            "module_id": it.module_id,
            "title": it.title,
            "action": "shortened" if it.form == "one_shot" else "dropped",
            "class": it.cls,
            "weight": it.weight / 100,
            "minutes_before": it.minutes,
            "minutes_after": it.one_shot_minutes if it.form == "one_shot" else 0,
        }
        for it in items
        if it.form != "full"
    ]
    first_last: dict[str, list[str]] = {}
    for day in sched["days"]:
        for e in day["entries"]:
            for mid in e.get("modules", [e["module_id"]] if "module_id" in e else []):
                first_last.setdefault(mid, [day["date"], day["date"]])[1] = day["date"]
            if e["kind"] == "extra":
                first_last.setdefault(e["task_id"], [day["date"], day["date"]])[1] = day["date"]
    extra_tasks = {
        t["id"]: {
            "topic_id": t["topic_id"],
            "title": t.get("title") or f"Extra task: {kb.topics[t['topic_id']].name}",
            "minutes": int(t["minutes"]),
            "first_day": first_last.get(t["id"], [None, None])[0],
            "last_day": first_last.get(t["id"], [None, None])[1],
        }
        for t in tasks
    }
    modules = {
        it.module_id: {
            "form": it.form,
            "minutes": it.one_shot_minutes if it.form == "one_shot" else it.minutes,
            "class": it.cls,
            "weight": it.weight / 100,
            "kind": it.kind,
            "reason": it.reason,
            "first_day": first_last.get(it.module_id, [None, None])[0],
            "last_day": first_last.get(it.module_id, [None, None])[1],
            **({"focus": True} if it.focus else {}),  # only when set, so older roadmaps keep their exact content
        }
        for it in items
        if it.form != "dropped"
    }
    plan = {
        "version": version,
        "mode": mode,
        "student_id": profile.get("student_id"),
        "variant_id": variant.variant_id,
        "today": today.isoformat(),
        "hard_date": hard.isoformat(),
        "finish_by": finish_by.isoformat() if finish_by is not None else None,
        "status": "fits" if fits else "does_not_fit",
        "note": note,
        "summary": dict(sched["summary"], pace=state.pace / 1000, pace_by_level={str(k): v / 1000 for k, v in sorted(state.type_pace.items())}, spread=state.spread / 1000, extra_minutes_per_day=extra_minutes),
        "days": sched["days"],
        "modules": modules,
        "cuts": cuts,
        "unplaced": sched["unplaced"],
        "semester_shortfall": sched["semester_shortfall"],
        "rule_checks": credit_checks(kb, profile, today),
    }
    # the modules a goal needs that a course teaches before the goal's date: studied in the course, not here.
    # `placed`: on a day of this roadmap, as the course's study (a later term, or courses off: not placed)
    goal_side = {it.module_id for it in items if it.form != "dropped"}
    in_course = {e["module_id"] for day in sched["days"] for e in day["entries"] if e["kind"] == "semester" and "module_id" in e}
    left = sorted(left_to_courses - goal_side)
    # only present when the profile uses them, so older roadmaps keep their exact content
    if left:
        plan["booked"] = {
            mid: {
                **mine[mid].view(),
                "minutes": max(5, r5(kb.modules[mid].minutes * state.pace_for(kb.modules[mid].level) / 1000)),
                "placed": mid in in_course,
            }
            for mid in left
            if mid in mine
        }
    if "extra_tasks" in profile:
        plan["extra_tasks"] = extra_tasks
    if not profile.get("include_semester", True):
        plan["include_semester"] = False
    if profile.get("focus"):
        # the focus is over once none of its modules is still to do; the api then clears it
        left = [it.module_id for it in items if it.focus and it.topic_id == profile["focus"]]
        plan["focus"] = {"topic_id": profile["focus"], "modules": len(left), "done": not left}
    if lanes_ is not None:
        plan["goals"] = sorted(sched["goals"], key=lambda g: g["rank"])
        for mid, m in modules.items():
            m["goals"] = goals_of[mid]
            m["lane"] = lanes_[owner[mid]].variant_id
    plan["fingerprint"] = fingerprint(plan)
    return plan
