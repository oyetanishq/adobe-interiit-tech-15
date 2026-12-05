"""The question bank, read from the `questions` table (filled from data/knowledge_base/questions by api.questions.sync)
and held in memory.

MCQ answers stay on the server: `public_*` functions never include them.
Practicals (coding tasks in C++ or Python, SQL, notebooks, dwsim, freecad, openfoam) go to the practical grader, which
reads folders made from the same seed; written answers are marked by the LLM against the marking guide.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from api.config import get_settings
from api.db import connect

PRACTICAL = {"code", "sql", "notebook", "dwsim", "freecad", "openfoam"}
EDITOR = {"code", "sql", "notebook"}  # answered in the in-page editor (and also by upload)
LANGUAGE_FILES = {"cpp": "solution.cpp", "python": "solution.py"}
EDITOR_FILES = {"sql": "solution.sql", "notebook": "solution.ipynb"}
_OPTION_LINE = re.compile(r"^- \*\*[A-Z]\*\* — ")


@dataclass
class Question:
    id: str
    topic_id: str
    skill_id: str
    software: str  # mcq | code | sql | notebook | dwsim | freecad | openfoam | manual
    title: str
    statement_md: str = ""
    version: int = 1  # the grader reports the same number for its copy of a practical
    level: int | None = None
    options: list[dict[str, str]] = field(default_factory=list)
    answer: str | None = None
    explanation: str | None = None
    difficulty: str | None = None
    cognitive_action: str | None = None
    objective: str | None = None  # what the item tests: a check asks each objective once  # remember .. create: with the level, the item's starting difficulty and guess
    languages: list[str] = field(default_factory=list)  # coding tasks: e.g. ["cpp", "python"]
    # written tasks: the marking guide, when one is written. Checks worth a point each, and example answers
    # already scored. It stays on the server, like an MCQ's answer.
    marking: dict[str, Any] | None = None
    # the roadmap module a question was written for, when its title named a concept (None: the whole topic)
    module_id: str | None = None
    # a chapter of a SQL story case (docs/assessment/sql-game/sql-story-questions.md): case_id, case_title, chapter, chapters, its
    # story and task, clue and hints for a practical, the traps' result fingerprints and the case block (people, board,
    # verdict: docs/assessment/sql-game/sql-case-room.md); case_id, case_title and after_chapter for a written debrief.
    # Only STORY_PUBLIC leaves the server.
    story: dict[str, Any] | None = None
    # a practical's reference solution, written with it: never shown to a student; Interview Studio's "explain your
    # solution" marker reads it (api/interview/run.py)
    editorial_md: str | None = None

    @property
    def kind(self) -> str:
        if self.software == "mcq":
            return "mcq"
        if self.software == "manual":
            return "written"
        return "practical"


@dataclass
class Bank:
    questions: dict[str, Question]
    by_topic: dict[str, list[str]]
    # the Practice page's list of every question (api/library.py), built on first use and dropped with the bank
    library: list[Any] | None = None


def from_record(r: dict[str, Any]) -> Question:
    answer = r.get("answer") or {}
    return Question(
        id=r["id"],
        topic_id=r["topic_id"],
        skill_id=r["skill_id"],
        software=r["software"],
        title=r["title"],
        statement_md=r.get("statement_md") or "",
        version=int(r.get("version") or 1),
        level=r.get("level"),
        options=[{"id": str(o["id"]), "text": str(o["text"])} for o in r.get("options") or []],
        answer=answer.get("correct_option_id"),
        explanation=answer.get("explanation"),
        difficulty=r.get("difficulty"),
        cognitive_action=r.get("cognitive_action"),
        objective=r.get("objective"),
        languages=[str(x) for x in r.get("languages") or []],
        marking=r.get("marking"),
        module_id=r.get("module_id"),
        story=r.get("story"),
        editorial_md=r.get("editorial_md"),
    )


def build(records: list[dict[str, Any]]) -> Bank:
    questions: dict[str, Question] = {}
    by_topic: dict[str, list[str]] = {}
    for r in records:
        q = from_record(r)
        if q.kind == "mcq" and (not q.options or q.answer is None):
            continue
        questions[q.id] = q
        by_topic.setdefault(q.topic_id, []).append(q.id)
    for ids in by_topic.values():
        ids.sort()
    return Bank(questions, by_topic)


@lru_cache
def bank() -> Bank:
    if get_settings().questions_source == "seed":
        from api import questions

        return build(questions.records())
    with connect() as db:
        rows = db.execute("SELECT record, version FROM questions").fetchall()
    return build([{**r["record"], "version": r["version"]} for r in rows])


def reload() -> None:
    """After api.questions.sync: the next call reads the table again."""
    bank.cache_clear()


def get(question_id: str) -> Question | None:
    return bank().questions.get(question_id)


def topic_questions(topic_id: str, kind: str | None = None) -> list[Question]:
    qs = [bank().questions[i] for i in bank().by_topic.get(topic_id, [])]
    return [q for q in qs if kind is None or q.kind == kind]


def statement(q: Question) -> str:
    text = q.statement_md
    if q.kind == "mcq":
        # the options are rendered as buttons, so drop their markdown list and the title line
        lines = [ln for ln in text.splitlines() if not _OPTION_LINE.match(ln)]
        if lines and lines[0].startswith("# "):
            lines = lines[1:]
        text = "\n".join(lines).strip()
    return text


def public(q: Question) -> dict[str, Any]:
    return {
        "id": q.id,
        "kind": q.kind,
        "software": q.software,
        "topic_id": q.topic_id,
        "skill_id": q.skill_id,
        "title": q.title,
        "difficulty": q.difficulty,
        "languages": q.languages,
        "statement_md": statement(q),
        "options": q.options,
        "story": public_story(q),
    }


# what the statement already shows, split out for the case room (docs/assessment/sql-game/sql-case-room.md); never the clue,
# the hints, the traps or the case block (people, board, verdict)
STORY_PUBLIC = ("case_id", "case_title", "chapter", "chapters", "after_chapter",
                "story_md", "task_md", "columns", "ordered_rows", "tables", "concepts", "concept_label")


def public_story(q: Question) -> dict[str, Any] | None:
    """What a student may see of a story question's place in its case: never its hints or the clue it reveals."""
    return {k: q.story[k] for k in STORY_PUBLIC if k in q.story} if q.story else None


def grade_mcq(q: Question, option_id: str) -> dict[str, Any]:
    return {"correct": option_id == q.answer, "correct_option_id": q.answer, "explanation": q.explanation}


def counts_by_topic() -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for q in bank().questions.values():
        out.setdefault(q.topic_id, {}).setdefault(q.kind, 0)
        out[q.topic_id][q.kind] += 1
    return out
