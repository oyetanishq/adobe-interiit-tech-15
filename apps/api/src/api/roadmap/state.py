"""Student state, recomputed from the event log every time.

The log is append-only. Nothing here is stored: reset and admin edits are just a recompute.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import datetime

from .canon import canonical
from .kb import KB


@dataclass
class State:
    topic_level: dict[str, int] = field(default_factory=dict)  # level shown so far, 0-5
    evidence: dict[str, list[dict]] = field(default_factory=dict)  # topic -> what set the level
    exposure: dict[str, int] = field(default_factory=dict)  # topic -> level seen, never counted as shown
    started_at: dict[str, datetime] = field(default_factory=dict)
    finished_at: dict[str, datetime] = field(default_factory=dict)  # module, unit or extra task id
    claimed: set[str] = field(default_factory=set)  # module ids the student says they know
    weak: dict[str, tuple[int, datetime]] = field(default_factory=dict)  # topic -> (level, when)
    ratios: list[float] = field(default_factory=list)  # time spent / planned, in finish order
    pace: int = 1000  # per mille
    spread: int = 300  # per mille of a module's planned minutes

    def level(self, topic_id: str) -> int:
        return self.topic_level.get(topic_id, 0)

    def summary(self) -> dict:
        return {
            "pace": self.pace / 1000,
            "spread": self.spread / 1000,
            "finished": sorted(self.finished_at),
            "claimed": sorted(self.claimed),
            "topic_level": dict(sorted(self.topic_level.items())),
            "exposure": dict(sorted(self.exposure.items())),
            "weak": {t: lvl for t, (lvl, _) in sorted(self.weak.items())},
            "evidence": {t: self.evidence[t] for t in sorted(self.evidence)},
        }


def _when(event: dict) -> datetime:
    return datetime.fromisoformat(event["at"])


def build_state(kb: KB, profile: dict, events: list[dict]) -> State:
    policy = kb.policy
    st = State(spread=int(policy["default_spread"] * 1000))

    def note(topic: str, source: str, level: int, detail: str, at: str | None = None) -> None:
        st.evidence.setdefault(topic, []).append({"source": source, "level": level, "detail": detail, "at": at})

    def apply_grade(course_id: str, grade: str, at: str | None) -> None:
        cap = policy["grade_levels"].get(grade, 0)
        for topic, covered in sorted(kb.course_topics.get(course_id, {}).items()):
            level = min(cap, covered)
            if level > st.level(topic):
                st.topic_level[topic] = level
            note(topic, "grade", level, f"{course_id} grade {grade}", at)

    for course_id, grade in sorted(profile.get("grades", {}).items()):
        apply_grade(course_id, grade, None)

    # same events in any order give the same state
    ordered = sorted(events, key=lambda e: (e["at"], canonical(e)))
    for e in ordered:
        kind = e["type"]
        if kind == "grade":
            apply_grade(e["course_id"], e["grade"], e["at"])
        elif kind == "started":
            st.started_at[e["module_id"]] = _when(e)
        elif kind == "finished":
            ident = e.get("module_id") or e.get("unit_id") or e["task_id"]
            st.finished_at[ident] = _when(e)
            module = kb.modules.get(ident)
            if module is None:
                continue
            seen = module.level - 1 if e.get("form") == "one_shot" else module.level
            st.exposure[module.topic_id] = max(st.exposure.get(module.topic_id, 0), seen)
            start = st.started_at.get(ident)
            planned = int(e.get("base_minutes") or module.minutes)
            # time spent = finished - started, unless the caller tracked the sittings itself
            spent = e.get("spent_minutes")
            if spent is None and start is not None:
                spent = (_when(e) - start).total_seconds() / 60
            if spent is not None and e.get("form") != "one_shot":
                ratio = spent / planned
                # a very long gap is idle time, not slowness
                if 0 < ratio <= policy["idle_ratio"]:
                    st.ratios.append(ratio)
        elif kind == "claim":
            st.claimed.add(e["module_id"])
        elif kind == "score":
            topic, level, score = e["topic_id"], int(e["level"]), float(e["score"])
            source = e.get("source", "outside")
            if score >= policy["strong_score"]:
                st.topic_level[topic] = max(st.level(topic), level)
                st.weak.pop(topic, None)
                note(topic, "score", level, f"{source}: {score:.2f} at level {level} (strong)", e["at"])
            elif score < policy["weak_score"]:
                # a tested result outranks a grade or a claim
                st.topic_level[topic] = min(st.level(topic), level - 1)
                st.weak[topic] = (level, _when(e))
                note(topic, "score", level - 1, f"{source}: {score:.2f} at level {level} (weak)", e["at"])
            else:
                note(topic, "score", st.level(topic), f"{source}: {score:.2f} at level {level} (no change)", e["at"])
        else:
            raise ValueError(f"unknown event type: {kind}")

    window = st.ratios[-policy["pace_window"] :]
    if len(st.ratios) >= policy["pace_min_modules"]:
        pace = min(policy["pace_max"], max(policy["pace_min"], statistics.median(window)))
        st.pace = int(round(pace * 1000))
        spread = max(policy["min_spread"], statistics.pstdev(window) / pace)
        st.spread = int(round(spread * 1000))
    return st
