"""Student state, recomputed from the event log every time.

The log is append-only. Nothing here is stored: reset and admin edits are just a recompute.

What the student has shown comes from one model per topic (evidence.py), fed by one `answer` event per
counted answer. A course grade and a pass in the skill check only make a topic provisional: the first
module is skipped and the rest stay, so the next module's check confirms it.

A passed course vouches for its topics up to a level (`grade_level`, docs/roadmap/semester-and-roadmap.md 3.3 and 7): the
course's own level, at most 2 for B or better and 1 for B- to D (`policy.grade_levels`). A topic the bank can check
(`kb.checkable`) is tested out at that level: while its short check is booked (`testing`) the planner takes it as
known, a pass (a `test_out` event) keeps it so, a fail brings its modules back. A topic the bank can't check is
trusted at that level without a check (`trusted`). Either way it is a planning level, not a level shown: Mastery
still waits for answers, and the first wrong one ends what the grade vouched for.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from datetime import datetime

from .canon import canonical
from .evidence import GATEWAY_MASTERY, MASTERY, P0, P0_STRONG_GRADE, TopicState, add_answer, level, new_method, reason
from .kb import KB, Module


@dataclass
class State:
    topic_level: dict[str, int] = field(default_factory=dict)  # level shown so far: 2 mastered, 3 with a hands-on pass
    topics: dict[str, TopicState] = field(default_factory=dict)  # every topic with any evidence
    skip_first: dict[str, str] = field(default_factory=dict)  # topic -> why its first module is covered
    evidence: dict[str, list[dict]] = field(default_factory=dict)  # topic -> what the state rests on
    weak_grade: dict[str, str] = field(default_factory=dict)  # topic -> the weak pass (C to D) behind it
    exposure: dict[str, int] = field(default_factory=dict)  # topic -> level seen, never counted as shown
    started_at: dict[str, datetime] = field(default_factory=dict)
    finished_at: dict[str, datetime] = field(default_factory=dict)  # module, unit or extra task id
    weak: dict[str, tuple[int, datetime]] = field(default_factory=dict)  # topic -> (level, when)
    recall: set[str] = field(default_factory=set)  # weak topics whose mark is a missed re-check, not a low estimate
    ratios: list[float] = field(default_factory=list)  # time spent / planned, in finish order
    pace: int = 1000  # per mille
    spread: int = 300  # per mille of a module's planned minutes
    # (module level, time spent / planned, when) per finished module with a usable time, for F-027
    timed: list[tuple[int, float, datetime]] = field(default_factory=list)
    type_pace: dict[int, int] = field(default_factory=dict)  # module level -> per mille, only with enough data
    grade_level: dict[str, int] = field(default_factory=dict)  # topic -> the level a passed course vouches for
    grade_of: dict[str, str] = field(default_factory=dict)  # topic -> the grade behind it ("CH2-03 grade B")
    tested_out: dict[str, int] = field(default_factory=dict)  # topic -> the level a passed test-out check showed
    test_failed: set[str] = field(default_factory=set)  # topics whose test-out check was not passed: studied again
    testing: dict[str, int] = field(default_factory=dict)  # topic -> grade level, while its test-out check is booked
    trusted: dict[str, int] = field(default_factory=dict)  # topic -> grade level, for a topic the bank can't check

    def planned_level(self, topic_id: str) -> int:
        """The level the planner takes as known: shown, or a grade's level while its test-out check is booked or, for
        a topic the bank can't check, as the grade vouches for it."""
        return max(self.topic_level.get(topic_id, 0), self.testing.get(topic_id, 0), self.trusted.get(topic_id, 0))

    def pace_for(self, level: int) -> int:
        """Per mille of planned minutes for a module of this level: its own shrunk estimate (F-027) when there is
        enough recent data for that level, else the overall pace."""
        return self.type_pace.get(level, self.pace)

    def level(self, topic_id: str) -> int:
        return self.topic_level.get(topic_id, 0)

    def status(self, topic_id: str) -> str:
        ts = self.topics.get(topic_id)
        return ts.status if ts else "unknown"

    def covers_first(self, kb: KB, m: Module) -> bool:
        """Is this the first module of a topic whose start is covered (provisional or mastered)?
        The caller still has to check that a later module of the topic stays in the roadmap to confirm it."""
        chain = kb.chain.get(m.topic_id) or []
        return bool(chain) and chain[0].module_id == m.module_id and m.topic_id in self.skip_first

    def why(self, topic_id: str) -> str:
        ts = self.topics.get(topic_id)
        return reason(ts) if ts else "No evidence yet"

    def summary(self) -> dict:
        return {
            "pace": self.pace / 1000,
            "spread": self.spread / 1000,
            "finished": sorted(self.finished_at),
            "topic_level": dict(sorted(self.topic_level.items())),
            "status": {t: ts.status for t, ts in sorted(self.topics.items())},
            "skip_first": dict(sorted(self.skip_first.items())),
            "exposure": dict(sorted(self.exposure.items())),
            "weak": {t: lvl for t, (lvl, _) in sorted(self.weak.items())},
            "evidence": {t: self.evidence[t] for t in sorted(self.evidence)},
        }


def _when(event: dict) -> datetime:
    return datetime.fromisoformat(event["at"])


# F-027: per-type durations, shrunk to the type's prior mean so one long session cannot swing them
DURATION_KAPPA = 4.0
DURATION_HALF_LIFE_DAYS = 30.0  # w = exp(-age / 30)
DURATION_MIN_NEFF = 3.0  # below this the estimate is LOW_CONFIDENCE and is not used
ACTIVE_MINUTES_MIN, ACTIVE_MINUTES_MAX = 1, 180  # raw observations are capped to this


def clamp_minutes(minutes: float | None) -> int | None:
    """A measured active time, capped to 1-180 minutes. None or nothing measured stays None."""
    if minutes is None or minutes <= 0:
        return None
    return int(min(ACTIVE_MINUTES_MAX, max(ACTIVE_MINUTES_MIN, round(minutes))))


def shrunk_duration(mu: float, observations: list[tuple[float, float]], kappa: float = DURATION_KAPPA) -> dict:
    """F-027: D = (kappa * mu + sum w_i t_i) / (kappa + sum w_i), w_i = exp(-age_i / 30 days).
    `observations` are (t_i, age in days). n_eff = sum w_i; under 3 the result is LOW_CONFIDENCE.
    Example: mu 20, kappa 4, 30 and 25 minutes at age 0 -> (80 + 55) / 6 = 22.5."""
    weights = [(math.exp(-max(0.0, age) / DURATION_HALF_LIFE_DAYS), t) for t, age in observations]
    n_eff = sum(w for w, _ in weights)
    estimate = (kappa * mu + sum(w * t for w, t in weights)) / (kappa + n_eff)
    return {"estimate": estimate, "n_eff": n_eff, "confidence": "LOW_CONFIDENCE" if n_eff < DURATION_MIN_NEFF else "OK"}


def build_state(kb: KB, profile: dict, events: list[dict]) -> State:
    policy = kb.policy
    st = State(spread=int(policy["default_spread"] * 1000))
    strong: dict[str, int] = {}  # topic -> the level a strongly passed course covers it to
    vouched: dict[str, tuple[int, str]] = {}  # topic -> (the level a passed course vouches for, the grade behind it)

    def note(topic: str, source: str, detail: str, at: str | None = None) -> None:
        st.evidence.setdefault(topic, []).append({"source": source, "level": 0, "detail": detail, "at": at})

    def apply_grade(course_id: str, grade: str, at: str | None) -> None:
        strength = policy["grade_levels"].get(grade, 0)
        for topic, covered in sorted(kb.course_topics.get(course_id, {}).items()):
            if strength >= 1 and min(covered, strength) > vouched.get(topic, (0, ""))[0]:
                vouched[topic] = (min(covered, strength), f"{course_id} grade {grade}")
            if strength >= 2:
                strong[topic] = max(strong.get(topic, 0), covered)
                st.weak_grade.pop(topic, None)
                note(topic, "grade", f"{course_id} grade {grade}: a strong pass, it sets the starting point", at)
            elif strength == 1:
                if topic not in strong:
                    st.weak_grade[topic] = f"{course_id} grade {grade}"
                note(topic, "grade", f"{course_id} grade {grade}: a weak pass, it vouches for level 1 at most", at)

    def topic_state(topic: str) -> TopicState:
        ts = st.topics.get(topic)
        if ts is None:
            ts = st.topics[topic] = TopicState(
                topic,
                prior=P0_STRONG_GRADE if topic in strong else P0,
                threshold=GATEWAY_MASTERY if topic in kb.gateway or topic in kb.mcq_only else MASTERY,
                needs_produce=topic in kb.produce,
            )
        return ts

    # grades first, wherever they sit in the log: they set the starting estimate of every answer
    for course_id, grade in sorted(profile.get("grades", {}).items()):
        apply_grade(course_id, grade, None)
    # same events in any order give the same state; `seq` keeps answers saved in the same second in order
    ordered = sorted(events, key=lambda e: (e["at"], e.get("seq", 0), canonical(e)))
    for e in ordered:
        if e["type"] == "grade":
            apply_grade(e["course_id"], e["grade"], e["at"])

    for e in ordered:
        kind = e["type"]
        if kind == "grade":
            continue
        if kind == "started":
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
            # time spent: the active minutes the client measured (capped 1-180), else finished - started
            spent = clamp_minutes(e.get("spent_minutes"))
            if spent is None and start is not None:
                spent = (_when(e) - start).total_seconds() / 60
            if spent is not None and e.get("form") != "one_shot":
                ratio = spent / planned
                # a very long gap is idle time, not slowness; a very short one means the work happened where we
                # could not see it (material studied away from Kibo), not speed
                if 1 / policy["idle_ratio"] <= ratio <= policy["idle_ratio"]:
                    st.ratios.append(ratio)
                    st.timed.append((module.level, ratio, _when(e)))
        elif kind == "answer":
            add_answer(
                topic_state(e["topic_id"]), _when(e), bool(e["correct"]), e.get("kind", "mcq"), e.get("source", ""),
                score=e.get("score"), level=e.get("level"), action=e.get("action"), confidence=e.get("confidence"),
                question_id=e.get("question_id", ""), unverified=bool(e.get("unverified")),
            )
        elif kind == "method":
            if e["topic_id"] in st.topics:
                new_method(st.topics[e["topic_id"]], _when(e))
        elif kind == "score":
            continue  # one score per sitting, kept for the history pages: mastery reads the answers
        elif kind == "test_out":
            # a test-out check after a passed course: the last result stands
            topic = e["topic_id"]
            if e.get("passed"):
                st.tested_out[topic] = int(e["level"])
                st.test_failed.discard(topic)
            else:
                st.tested_out.pop(topic, None)
                st.test_failed.add(topic)
            note(topic, "test_out", f"test-out check {'passed' if e.get('passed') else 'not passed'} at level {e['level']}", e.get("at"))
        else:
            raise ValueError(f"unknown event type: {kind}")

    # A passed skill check also covers the start of what comes before it (marked "inferred"): the topics it
    # builds on, and the earlier topics of the same skill that are not harder. Only their first module is
    # skipped, and the first wrong answer on one of them ends it, so a wrong guess here costs little.
    passed = {t for t, ts in st.topics.items() if ts.check_passed and (ts.status == "mastered" or ts.clean)}
    sources: dict[str, list[str]] = {}
    for e in kb.edges:
        sources.setdefault(e.dst, []).append(e.src)
    inferred: set[str] = set()
    stack = sorted(passed)
    while stack:
        for src in sources.get(stack.pop(), []):
            if src not in inferred:
                inferred.add(src)
                stack.append(src)
    for topic in sorted(passed):
        this = kb.topics.get(topic)
        if this is not None:
            inferred |= {t.topic_id for t in kb.topics.values() if t.skill_id == this.skill_id and t.order < this.order and t.level <= this.level}

    # A mastered topic gives a head start on the topics close to it (kb.related, docs/roadmap/shared-skills.md): the same
    # deal as "inferred" above. The first module is skipped and the topic is provisional; the first wrong answer
    # ends it, and mastery still needs its own answers.
    mastered = {t for t, ts in st.topics.items() if ts.status == "mastered"}
    near = {x for t in mastered for x in kb.related.get(t, ())} - mastered

    for topic in sorted(set(strong) | inferred | near | set(st.topics)):
        ts = topic_state(topic)
        if ts.status in ("unknown", "learning") and ts.clean:
            basis = (
                "check" if ts.check_passed
                else "grade" if topic in strong
                else "inferred" if topic in inferred
                else "related" if topic in near
                else None
            )
            if basis is not None:
                ts.status, ts.basis = "provisional", basis
        if ts.status == "unknown":
            del st.topics[topic]  # a method change on a topic nothing else is known about
            continue
        shown = level(ts, topic in kb.hands_on)
        if shown:
            st.topic_level[topic] = shown
        chain = kb.chain.get(topic) or []
        if ts.status == "mastered" or (ts.status == "provisional" and (ts.basis != "grade" or (chain and strong[topic] >= chain[0].level))):
            st.skip_first[topic] = reason(ts)
        if ts.answers:
            at = ts.last_at.isoformat() if ts.last_at else None
            if ts.check_run:
                note(topic, "check", f"{sum(ts.check_run)} of {len(ts.check_run)} correct", None)
            note(topic, "answers", f"{ts.correct} of {ts.answers} counted answers correct, estimate {ts.estimate:.2f}", at)
        if ts.status in ("learning", "stuck") and (ts.low_at or ts.missed_at):
            done = [m.level for m in chain if m.module_id in st.finished_at]
            lvl = max(done) if done else (chain[0].level if chain else 1)
            if ts.low_at is not None:
                st.weak[topic] = (lvl, ts.low_at)
            else:
                st.weak[topic] = (lvl, ts.missed_at)
                st.recall.add(topic)

    # a passed test-out check counts the topic as shown up to the grade's level. Until then a grade the answers
    # haven't gone against is taken as known to its level: while its check is booked when the bank can check the
    # topic (build.testout_tasks), on the grade alone when it can't
    st.grade_level = {t: lvl for t, (lvl, _) in vouched.items()}
    st.grade_of = {t: why for t, (_, why) in vouched.items()}
    for topic, lvl in sorted(st.tested_out.items()):
        st.topic_level[topic] = max(st.topic_level.get(topic, 0), lvl)
    for topic, lvl in sorted(st.grade_level.items()):
        ts = st.topics.get(topic)
        if st.topic_level.get(topic, 0) >= lvl or topic in st.tested_out or topic in st.test_failed or (ts is not None and not ts.clean):
            continue
        (st.testing if topic in kb.checkable else st.trusted)[topic] = lvl

    window = st.ratios[-policy["pace_window"] :]
    if len(st.ratios) >= policy["pace_min_modules"]:
        pace = min(policy["pace_max"], max(policy["pace_min"], statistics.median(window)))
        st.pace = int(round(pace * 1000))
        spread = max(policy["min_spread"], statistics.pstdev(window) / pace)
        st.spread = int(round(spread * 1000))
    # F-027 per module level, in ratio space (prior 1.0 = the planned minutes, so D = planned x estimate). Ages are
    # counted back from the newest timed finish, not the wall clock, so the same log always gives the same plan.
    if st.timed:
        newest = max(at for _, _, at in st.timed)
        for lvl in sorted({lvl for lvl, _, _ in st.timed}):
            obs = [(r, (newest - at).total_seconds() / 86400) for l2, r, at in st.timed if l2 == lvl]
            est = shrunk_duration(1.0, obs)
            if est["confidence"] != "LOW_CONFIDENCE":
                st.type_pace[lvl] = int(round(min(policy["pace_max"], max(policy["pace_min"], est["estimate"])) * 1000))
    return st
