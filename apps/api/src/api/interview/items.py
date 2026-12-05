"""The interview seed (data/knowledge_base/questions/interview/*.jsonl): every HR, pitch, motivation, situational and format question, and
every template with slots, each with its marking guide written before any interview runs.

The marking guide has the question bank's written-item format (criteria with exactly two checks, each with `earns`
and `not_enough`, and three marked examples), so the bank's guided marker (api/llm.py) marks these answers unchanged.
`check` holds the rules every item must meet; scripts/append_interview.py runs it before anything is written.

The seed is synced into `interview_items` at startup (only rows whose hash changed), as api.questions does for the
bank, and read from there. Tests and scripts without a database read the files (QUESTIONS_SOURCE=seed).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from api.config import get_settings

log = logging.getLogger(__name__)

# The HR tracks. Finance and Business share the cbf bank for their technical rounds, but their questions differ.
TRACKS: dict[str, str] = {
    "sde": "Software engineering",
    "aiml": "AI & machine learning",
    "chemical": "Chemical core",
    "finance": "Finance",
    "business": "Business",
}
TRACK_DOMAINS: dict[str, str] = {"sde": "sde", "aiml": "aiml", "chemical": "chemical", "finance": "cbf", "business": "cbf"}

COMPETENCIES: dict[str, str] = {
    "ownership": "Ownership",
    "conflict": "Handling conflict",
    "failure": "Learning from failure",
    "teamwork": "Teamwork",
    "leadership": "Leadership",
    "ambiguity": "Working with ambiguity",
    "pressure": "Pressure and deadlines",
    "learning": "Learning fast",
    "ethics": "Ethics and integrity",
    "customer": "User and customer focus",
}

# What kind of turn an item is. Templates (resume, jd, explain) have slots filled at interview time.
ROUNDS: dict[str, str] = {
    "pitch": "Introduce yourself",
    "motivation": "Motivation",
    "behavioural": "Behavioural",
    "situational": "Situational",
    "format": "Selection round",
    "resume": "From your resume",
    "jd": "From the job description",
    "explain": "Explain your solution",
}
TEMPLATE_ROUNDS = {"resume", "jd", "explain"}

# The selection formats an opportunity's type maps to (docs/assessment/ai-interviewer.md, 3.4)
FORMATS: dict[str, str] = {
    "proposal_pitch": "Proposal pitch",
    "timed_screen": "Timed coding screen",
    "idea_pitch": "Idea pitch",
    "case_interview": "Case interview",
    "research_interview": "Research interview",
    "design_review": "Design review",
    "stock_pitch": "Stock pitch",
    "standard": "Standard interview",
}
OPPORTUNITY_FORMATS: dict[str, str] = {
    "Open-source programme": "proposal_pitch",
    "Open-source project": "proposal_pitch",
    "Coding competition": "timed_screen",
    "Hackathon": "idea_pitch",
    "Business plan competition": "idea_pitch",
    "Case competition": "case_interview",
    "Consulting club project": "case_interview",
    "Fellowship": "research_interview",
    "Research programme": "research_interview",
    "Plant-design contest": "design_review",
    "Simulation challenge": "design_review",
    "Design competition": "design_review",
    "Investment challenge": "stock_pitch",
}


def opportunity_format(kind: str) -> str:
    """The selection format for an opportunity's `type`: anything not listed gets the standard interview."""
    return OPPORTUNITY_FORMATS.get(kind, "standard")


# The words a template may leave blank, filled at interview time only with text found in the resume or JD (parse.py)
SLOTS: dict[str, str] = {
    "project": "a project named in the resume",
    "tech": "a technology named in the resume",
    "claim": "a claim the resume makes, quoted",
    "org": "an organisation in the resume",
    "role": "a role in the resume or the JD's job title",
    "skill": "a skill, by name",
    "task": "a hands-on task's title",
}
SLOT = re.compile(r"\{([a-z_]+)\}")
ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SNAKE = re.compile(r"^[a-z0-9_]+$")
MAX_STATEMENT = 1500
MAX_FOLLOW_UPS = 2


@dataclass
class Item:
    id: str
    round: str
    title: str
    statement_md: str
    marking: dict[str, Any]
    follow_ups: dict[str, str] = field(default_factory=dict)
    tracks: list[str] = field(default_factory=list)
    competency: str | None = None
    formats: list[str] = field(default_factory=list)
    level: int = 2
    time_s: int = 180
    slots: list[str] = field(default_factory=list)
    lead_in: bool = True  # may the model write one sentence of context in front of it?
    version: int = 1

    @property
    def points(self) -> int:
        return sum(len(c["checks"]) for c in self.marking["criteria"])

    def check_ids(self) -> list[str]:
        return [ch["id"] for c in self.marking["criteria"] for ch in c["checks"]]


def content_hash(record: dict[str, Any]) -> str:
    body = {k: v for k, v in record.items() if k not in ("version", "hash")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _slots_in(it: dict[str, Any]) -> set[str]:
    texts = [str(it.get("statement_md") or "")]
    for c in (it.get("marking") or {}).get("criteria") or []:
        texts.append(str(c.get("rubric") or ""))
        for ch in c.get("checks") or []:
            texts += [str(ch.get("earns") or ""), str(ch.get("not_enough") or "")]
    texts += [str(v) for v in (it.get("follow_ups") or {}).values()]
    return {m for t in texts for m in SLOT.findall(t)}


def check(it: dict[str, Any]) -> list[str]:
    """Why an item can't go in the seed (empty when it can). The rules of docs/assessment/ai-interviewer.md, section 7."""
    e: list[str] = []
    rnd = it.get("round")
    if rnd not in ROUNDS:
        e.append(f"round {rnd!r} is not one of {', '.join(ROUNDS)}")
    if it.get("id") is not None and not ID.match(str(it["id"])):
        e.append("id must be lower-case words joined by '-'")
    if rnd == "behavioural" and it.get("competency") not in COMPETENCIES:
        e.append(f"a behavioural item needs a competency: one of {', '.join(COMPETENCIES)}")
    if it.get("competency") is not None and it.get("competency") not in COMPETENCIES:
        e.append(f"unknown competency {it.get('competency')!r}")
    tracks = it.get("tracks") or []
    if not tracks or any(t not in TRACKS and t != "any" for t in tracks):
        e.append(f"tracks must be a non-empty list of {', '.join(TRACKS)} or 'any'")
    if rnd == "format":
        fm = it.get("formats") or []
        if not fm or any(f not in FORMATS for f in fm):
            e.append(f"a format item needs formats: some of {', '.join(FORMATS)}")
    if it.get("level") not in (1, 2, 3):
        e.append("level must be 1-3")
    if not isinstance(it.get("time_s"), int) or not 30 <= it["time_s"] <= 1800:
        e.append("time_s must be a whole number of seconds, 30-1800")
    for k in ("title", "statement_md"):
        if not str(it.get(k) or "").strip():
            e.append(f"missing {k}")
    if len(str(it.get("statement_md") or "")) > MAX_STATEMENT:
        e.append(f"statement_md is over {MAX_STATEMENT} characters: an interview question is short")

    # slots: declared, known, and used; only templates have them
    declared = list(it.get("slots") or [])
    used = _slots_in(it)
    if any(s not in SLOTS for s in declared):
        e.append(f"unknown slot in {declared}: slots are {', '.join(SLOTS)}")
    if used - set(declared):
        e.append(f"uses undeclared slots {sorted(used - set(declared))}")
    if rnd in TEMPLATE_ROUNDS and not declared:
        e.append("a template (resume, jd or explain) needs slots")
    if rnd not in TEMPLATE_ROUNDS and declared:
        e.append("only templates (resume, jd, explain) have slots")

    # the marking guide: the bank's written format
    marking = it.get("marking") or {}
    crit = marking.get("criteria") or []
    if not 2 <= len(crit) <= 4:
        e.append("needs 2-4 criteria")
    ids: list[str] = []
    for c in crit:
        if not SNAKE.match(str(c.get("id", ""))) or not str(c.get("rubric") or "").strip():
            e.append(f"criterion {c.get('id')!r} needs a snake_case id and a rubric")
        if len(c.get("checks") or []) != 2:
            e.append(f"criterion {c.get('id')} needs exactly 2 checks")
        for ch in c.get("checks") or []:
            cid = str(ch.get("id", ""))
            if not cid.startswith(f"{c.get('id')}.") or not str(ch.get("earns") or "").strip() or not str(ch.get("not_enough") or "").strip():
                e.append(f"check {cid!r} needs '<criterion>.<name>', earns and not_enough")
            ids.append(cid)
    if len(ids) != len(set(ids)):
        e.append("duplicate check ids")
    examples = marking.get("examples") or []
    ex = {x.get("label"): x for x in examples}
    if set(ex) != {"strong", "middle", "weak"} or len(examples) != 3:
        e.append("examples must be one strong, one middle, one weak")
    elif ids:
        for x in examples:
            if any(f not in ids for f in x.get("found") or []) or not str(x.get("answer") or "").strip():
                e.append(f"{x['label']} example: needs an answer, and found ids that exist")
        if set(ex["strong"].get("found") or []) != set(ids):
            e.append("the strong example must earn every check")
        if not 1 <= len(set(ex["middle"].get("found") or [])) < len(ids):
            e.append("the middle example must earn some checks, not all")
        if len(set(ex["weak"].get("found") or [])) > len(ids) / 4:
            e.append("the weak example earns more than a quarter")
        if declared and not all(x.get("from_task") for x in examples):
            e.append("a template's examples are written for a made-up project: mark each one from_task: true")

    # follow-ups: one question for one check, at most two
    fu = it.get("follow_ups") or {}
    if not isinstance(fu, dict) or len(fu) > MAX_FOLLOW_UPS:
        e.append(f"follow_ups: at most {MAX_FOLLOW_UPS}, as {{check id: question}}")
    else:
        for k, v in fu.items():
            if k not in ids:
                e.append(f"follow-up for {k!r}, which is not a check")
            if not str(v or "").strip() or len(str(v)) > 300:
                e.append(f"follow-up for {k!r} must be a short question")
    return e


def from_record(r: dict[str, Any]) -> Item:
    return Item(
        id=r["id"],
        round=r["round"],
        title=r["title"],
        statement_md=r["statement_md"],
        marking=r["marking"],
        follow_ups=dict(r.get("follow_ups") or {}),
        tracks=list(r.get("tracks") or []),
        competency=r.get("competency"),
        formats=list(r.get("formats") or []),
        level=int(r.get("level") or 2),
        time_s=int(r.get("time_s") or 180),
        slots=list(r.get("slots") or []),
        lead_in=bool(r.get("lead_in", True)),
        version=int(r.get("version") or 1),
    )


# ---------------------------------------------------------------- the seed and its table


def folder() -> Path:
    s = get_settings()
    return Path(s.interview_dir) if s.interview_dir else Path(s.questions_dir) / "interview"


def records(seed: Path | str | None = None) -> list[dict[str, Any]]:
    where = Path(seed or folder())
    out: list[dict[str, Any]] = []
    for f in sorted(where.glob("*.jsonl")):
        out += [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
    return out


def sync(db: Any, seed: Path | str | None = None) -> dict[str, int]:
    """Make `interview_items` match the seed. A missing folder changes nothing."""
    where = Path(seed or folder())
    if not where.is_dir():
        log.warning("interview seed %s not found: interview_items is left as it is", where)
        return {"written": 0, "removed": 0}
    rows = records(where)
    have = {r["id"]: r["hash"] for r in db.execute("SELECT id, hash FROM interview_items").fetchall()}
    written = 0
    with db.transaction():
        for r in rows:
            if have.get(r["id"]) == r["hash"]:
                continue
            db.execute(
                "INSERT INTO interview_items (id, version, hash, round, record, updated_at) VALUES (%s, %s, %s, %s, %s, now()) "
                "ON CONFLICT (id) DO UPDATE SET version = EXCLUDED.version, hash = EXCLUDED.hash, round = EXCLUDED.round, "
                "record = EXCLUDED.record, updated_at = now()",
                (r["id"], r.get("version", 1), r["hash"], r["round"], Jsonb(r)),
            )
            written += 1
        gone = sorted(set(have) - {r["id"] for r in rows})
        if gone:
            # a session that asked a removed item keeps what it showed and marked (interview_turns has its own copy)
            db.execute("DELETE FROM interview_items WHERE id = ANY(%s)", (gone,))
    return {"written": written, "removed": len(gone)}


@lru_cache
def _all() -> dict[str, Item]:
    if get_settings().questions_source == "seed":
        rows = records()
    else:
        from api.db import connect

        with connect() as db:
            rows = [{**r["record"], "version": r["version"]} for r in db.execute("SELECT record, version FROM interview_items").fetchall()]
    return {r["id"]: from_record(r) for r in rows}


def reload() -> None:
    _all.cache_clear()


def every() -> list[Item]:
    return sorted(_all().values(), key=lambda i: i.id)


def get(item_id: str) -> Item | None:
    return _all().get(item_id)


def for_track(track: str, rnd: str) -> list[Item]:
    """Items of one round written for a track, or for any track."""
    return [i for i in every() if i.round == rnd and (track in i.tracks or "any" in i.tracks)]


# ---------------------------------------------------------------- filling a template


def fill(text: str, values: dict[str, str]) -> str:
    """Fill a template's blanks. Only the slot names are replaced; anything else in braces stays."""
    return SLOT.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def filled(item: Item, values: dict[str, str] | None = None) -> dict[str, Any]:
    """The item as asked: its statement, marking guide and follow-ups with the slots filled. The guide's text is
    still what was written and checked at build time; only the nouns change."""
    v = values or {}
    marking = {
        **item.marking,
        "criteria": [
            {**c, "rubric": fill(c["rubric"], v), "checks": [{**ch, "earns": fill(ch["earns"], v), "not_enough": fill(ch["not_enough"], v)} for ch in c["checks"]]}
            for c in item.marking["criteria"]
        ],
    }
    return {
        "statement_md": fill(item.statement_md, v),
        "marking": marking,
        "follow_ups": {k: fill(t, v) for k, t in item.follow_ups.items()},
    }
