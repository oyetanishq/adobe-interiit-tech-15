"""The question bank (data/bank/questions), loaded once and held in memory.

MCQ answers stay on the server: `public_*` functions never include them.
Practicals (coding tasks in C++ or Python, SQL, notebooks, dwsim, freecad, openfoam) go to the practical grader; written answers by the LLM against the
reviewer rubric in their statement.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from api.config import get_settings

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
    folder: Path
    statement_file: Path
    options: list[dict[str, str]] = field(default_factory=list)
    answer: str | None = None
    explanation: str | None = None
    difficulty: str | None = None
    languages: list[str] = field(default_factory=list)  # coding tasks: e.g. ["cpp", "python"]
    # written tasks: the marking guide (marking.yaml), when one is written. Checks worth a point each, and example
    # answers already scored. It stays on the server, like an MCQ's answer.
    marking: dict[str, Any] | None = None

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


def _topic_id(entry: dict[str, Any]) -> str:
    topic = entry["topic"]
    return topic if "." in topic else f"{entry['skill']}.{topic}"


@lru_cache
def bank() -> Bank:
    root = Path(get_settings().bank_dir)
    index_file = root / "index.json"
    questions: dict[str, Question] = {}
    by_topic: dict[str, list[str]] = {}
    if not index_file.exists():
        return Bank({}, {})
    for e in json.loads(index_file.read_text()):
        statement = root / e["statement"]
        q = Question(
            id=e["id"],
            topic_id=_topic_id(e),
            skill_id=e["skill"],
            software=e["software"],
            title=e.get("topic_name", e["id"]),
            folder=statement.parent,
            statement_file=statement,
        )
        meta_file = root / e["metadata"] if e.get("metadata") else None
        if meta_file and meta_file.exists():
            meta = yaml.safe_load(meta_file.read_text()) or {}
            q.title = meta.get("title", q.title)
            q.options = [{"id": str(o["id"]), "text": str(o["text"])} for o in meta.get("options", [])]
        if q.software == "manual" and (q.folder / "marking.yaml").exists():
            q.marking = yaml.safe_load((q.folder / "marking.yaml").read_text()) or None
        if q.software == "mcq":
            ans = q.folder / "answer.yaml"
            if not ans.exists() or not q.options:
                continue
            a = yaml.safe_load(ans.read_text()) or {}
            q.answer = str(a.get("correct_option_id"))
            q.explanation = a.get("explanation")
        elif e.get("spec"):
            spec = root / e["spec"]
            if spec.exists():
                spec_data = yaml.safe_load(spec.read_text()) or {}
                q.difficulty = spec_data.get("difficulty")
                q.languages = [str(x) for x in spec_data.get("languages") or []]
        questions[q.id] = q
        by_topic.setdefault(q.topic_id, []).append(q.id)
    for ids in by_topic.values():
        ids.sort()
    return Bank(questions, by_topic)


def get(question_id: str) -> Question | None:
    return bank().questions.get(question_id)


def topic_questions(topic_id: str, kind: str | None = None) -> list[Question]:
    qs = [bank().questions[i] for i in bank().by_topic.get(topic_id, [])]
    return [q for q in qs if kind is None or q.kind == kind]


def statement(q: Question) -> str:
    text = q.statement_file.read_text() if q.statement_file.exists() else ""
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
    }


def grade_mcq(q: Question, option_id: str) -> dict[str, Any]:
    return {"correct": option_id == q.answer, "correct_option_id": q.answer, "explanation": q.explanation}


def counts_by_topic() -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for q in bank().questions.values():
        out.setdefault(q.topic_id, {}).setdefault(q.kind, 0)
        out[q.topic_id][q.kind] += 1
    return out
