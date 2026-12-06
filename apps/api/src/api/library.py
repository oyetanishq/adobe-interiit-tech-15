"""Practice: every question in the bank as one list, with search, filters and counts (docs/assessment/practice-library.md).

The list is built once from the bank (`index`) and kept with it, so `bank.reload()` drops it too. A request filters
and counts it in memory; the only database reads are what the student has done (`mine`) and which questions sit in a
check or a timed set that hasn't ended (`sealed`).

A row is what anyone may see of a question: never an MCQ's statement, options, answer or explanation, a written
item's marking guide, a practical's files or a story's clue and hints. An MCQ the student hasn't met is listed, but it
is opened only in a check, so their first answer can count (docs/assessment/practice-library.md, section 2).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from api import answers, bank
from api.engine import Conn, kb

KIND_RANK = {"practical": 0, "written": 1, "mcq": 2}
MINE = ("new", "tried", "passed")
CASE_ROOM = "case_room"  # the Type filter's "SQL case rooms" (see _values)
FACETS = ("kind", "software", "language", "level", "mine", "skill", "topic")
LIMIT = 50
MAX_LIMIT = 100


@dataclass(frozen=True)
class Row:
    id: str
    kind: str  # mcq | written | practical
    software: str
    languages: tuple[str, ...]
    level: int | None
    title: str
    topic_id: str
    topic_name: str
    skill_id: str
    skill_name: str
    story: dict[str, Any] | None  # a SQL story chapter or debrief: its case and chapter, nothing else
    order: tuple[Any, ...]  # course order: skill, topic, level, kind, title
    text: str  # what search reads: title, topic, skill and case, lower-cased

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "software": self.software,
            "languages": list(self.languages),
            "level": self.level,
            "title": self.title,
            "topic_id": self.topic_id,
            "topic_name": self.topic_name,
            "skill_id": self.skill_id,
            "skill_name": self.skill_name,
            "story": self.story,
        }


def _row(q: bank.Question) -> Row:
    t = kb().topics.get(q.topic_id)
    skill_id = t.skill_id if t else q.skill_id
    skill_name = kb().skills.get(skill_id, skill_id)
    topic_name = t.name if t else q.topic_id
    story = {k: q.story[k] for k in ("case_id", "case_title", "chapter") if k in q.story} if q.story else None
    text = " ".join([q.title, topic_name, skill_name, (story or {}).get("case_title") or ""]).lower()
    # topics the roadmap doesn't know go last; inside a topic, easiest first, then hands-on, written, quiz
    order = (t is None, skill_name.lower(), t.order if t else 0, topic_name.lower(), q.level or 0, KIND_RANK[q.kind], q.title.lower(), q.id)
    return Row(q.id, q.kind, q.software, tuple(q.languages), q.level, q.title, q.topic_id, topic_name, skill_id, skill_name, story, order, text)


def index() -> list[Row]:
    """Every question in course order, built once per bank."""
    b = bank.bank()
    if b.library is None:
        b.library = sorted((_row(q) for q in b.questions.values()), key=lambda r: r.order)
    return b.library


# ---------------------------------------------------------------- what the student has done


@dataclass
class Mine:
    state: str = "new"  # new | tried | passed
    score: float | None = None  # the best mark of a written or hands-on answer, 0-1
    at: str | None = None  # the last answer (the engine's clock)
    grading: bool = False  # a hands-on submission still with the grader
    example: bool = False  # shown as a worked example (an MCQ): met, but never answered

    def public(self) -> dict[str, Any]:
        return {"state": self.state, "score": self.score, "at": self.at, "grading": self.grading, "example": self.example}


def mine(db: Conn, uid: int) -> dict[str, Mine]:
    """Each question the student has met: answered (an editor run is not an answer) or seen as a worked example."""
    rows = db.execute(
        "SELECT question_id, kind, max(at) AS at, max(score) FILTER (WHERE status = 'graded') AS best, "
        "bool_or(correct) AS right, bool_or(status = 'pending') AS grading "
        "FROM live_attempts WHERE user_id = %s AND context <> 'run' GROUP BY question_id, kind",
        (uid,),
    ).fetchall()
    out: dict[str, Mine] = {}
    for r in rows:
        passed = bool(r["right"]) if r["kind"] == "mcq" else answers.passes(r["kind"], r["best"])
        out[r["question_id"]] = Mine(
            state="passed" if passed else "tried",
            score=None if r["kind"] == "mcq" or r["best"] is None else round(float(r["best"]), 3),
            at=r["at"].isoformat() if r["at"] else None,
            grading=bool(r["grading"]),
        )
    for qid in answers.examples(db, uid):
        out.setdefault(qid, Mine(state="tried", example=True))
    return out


def sealed(db: Conn, uid: int) -> set[str]:
    """Questions in a check or a timed set the student hasn't finished: their answers show only when it ends."""
    rows = db.execute(
        "SELECT a.question_id FROM live_attempts a JOIN checks c ON c.id = a.check_id "
        "WHERE a.user_id = %s AND c.status IN ('open', 'grading')",
        (uid,),
    ).fetchall()
    out = {r["question_id"] for r in rows}
    sets = db.execute(
        "SELECT questions FROM assessment_sets WHERE user_id = %s AND finished_at IS NULL "
        "AND started_real + make_interval(mins => minutes) > now()",
        (uid,),
    ).fetchall()
    for s in sets:
        out |= {str(q) for q in s["questions"] or []}
    return out


# ---------------------------------------------------------------- search and filters


@dataclass
class Filters:
    q: str = ""
    goal: frozenset[str] | None = None  # the goal's topics; None: every topic
    kind: frozenset[str] = frozenset()
    software: frozenset[str] = frozenset()
    language: frozenset[str] = frozenset()
    level: frozenset[int] = frozenset()
    mine: frozenset[str] = frozenset()
    skill: frozenset[str] = frozenset()
    topic: frozenset[str] = frozenset()
    words: list[str] = field(init=False)

    def __post_init__(self) -> None:
        self.words = self.q.lower().split()


def _values(r: Row, state: str) -> dict[str, set[Any]]:
    """The facet values a row has (a coding task can have two languages)."""
    return {
        "kind": {r.kind},
        # a SQL case file is also its own type, "SQL case rooms": the same chapters, opened in their case room
        "software": ({r.software} | ({CASE_ROOM} if r.story and r.story.get("chapter") else set())) if r.kind == "practical" else set(),
        "language": set(r.languages) if r.software == "code" else set(),
        "level": {r.level} if r.level is not None else set(),
        "mine": {state},
        "skill": {r.skill_id},
        "topic": {r.topic_id},
    }


def search(rows: list[Row], f: Filters, done: dict[str, Mine]) -> tuple[list[Row], dict[str, Counter[Any]]]:
    """The rows that match every filter, and for each facet the counts its choices would give: every other filter
    applies, its own doesn't, so a count says what picking that choice shows."""
    chosen: dict[str, frozenset[Any]] = {name: getattr(f, name) for name in FACETS}
    hits: list[Row] = []
    counts: dict[str, Counter[Any]] = {name: Counter() for name in FACETS}
    rooms: set[str] = set()  # "SQL case rooms" counts cases, not their case files: the page shows a case as one row
    for r in rows:
        if f.goal is not None and r.topic_id not in f.goal:
            continue
        if f.words and not all(w in r.text for w in f.words):
            continue
        values = _values(r, (done.get(r.id) or Mine()).state)
        missed = [name for name in FACETS if chosen[name] and not (values[name] & chosen[name])]
        if not missed:
            hits.append(r)
        if len(missed) <= 1:  # a row that misses only one facet still counts toward that facet's choices
            for name in FACETS if not missed else missed:
                counts[name].update(values[name])
                if name == "software" and CASE_ROOM in values[name]:
                    rooms.add(r.story["case_id"] if r.story else r.id)
    if rooms:
        counts["software"][CASE_ROOM] = len(rooms)
    return hits, counts


def recent(rows: list[Row], done: dict[str, Mine]) -> list[Row]:
    """The rows the student has answered, last answered first; the rest after them in course order."""
    tried = sorted((r for r in rows if r.id in done and done[r.id].at), key=lambda r: done[r.id].at or "", reverse=True)
    seen = {r.id for r in tried}
    return tried + [r for r in rows if r.id not in seen]
