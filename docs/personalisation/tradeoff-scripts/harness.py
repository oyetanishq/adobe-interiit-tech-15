"""Scratch harness for docs/personalisation/tradeoffs_and_adaptation.md. Read-only on the product: it imports the pure roadmap engine
and the seed files, builds profiles the way api/engine.py does (minus Postgres), and prints what the planner decides.

Run from apps/api (the env vars point the engine at the real seed, not the test fixtures):

    SEED=/path/to/data/seed ../../../apps/api/.venv/bin/python ../../../docs/personalisation/tradeoff-scripts/run_scenarios.py
"""

from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path

SEED = Path(os.environ["SEED"])
os.environ.setdefault("SEED_DIR", str(SEED))
os.environ.setdefault("ENGINE_SEED_DIR", str(SEED / "roadmap"))
os.environ.setdefault("CATALOGUE_DIR", str(SEED / "roadmap"))
os.environ.setdefault("QUESTIONS_DIR", str(SEED / "questions"))
os.environ.setdefault("QUESTIONS_SOURCE", "seed")
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "apps" / "api" / "src"))

from api import seedfiles  # noqa: E402
from api.engine import kb as _kb  # noqa: E402
from api.roadmap import tracks  # noqa: E402
from api.roadmap.build import build_plan  # noqa: E402
from api.roadmap.replan import diff, fit_options, replan  # noqa: E402
from api.roadmap.state import build_state  # noqa: E402
from api.roadmap.verify import verify  # noqa: E402

KB = _kb()
TODAY = date(2026, 8, 3)  # a Monday inside the 2026-odd teaching weeks (midsem 2-8 Sep 2026)

# The seeded personas (scripts/seed_journeys.py STUDENTS): domain, tracks, months to the target, Mon..Sun minutes
PERSONAS = {
    "S1001": ("aiml", ["classical_ml"], 7, [120, 120, 90, 120, 90, 180, 150]),
    "S1002": ("sde", ["dsa"], 4, [150, 150, 150, 150, 120, 240, 240]),
    "S1003": ("sde", ["dsa"], 8, [120, 120, 120, 120, 120, 180, 120]),
    "S1004": ("sde", ["full_stack"], 6, [90, 90, 90, 90, 90, 120, 240]),
    "S1005": ("sde", ["dsa", "backend"], 6, [120, 90, 120, 90, 60, 180, 180]),
    "S1006": ("chemical", ["transfer"], 9, [60, 60, 60, 60, 60, 120, 120]),
    "S1007": ("aiml", ["llm_apps", "nlp"], 4, [150, 150, 150, 150, 150, 240, 180]),
    "S1008": ("cbf", ["corporate_finance", "investments"], 6, [90, 90, 90, 90, 90, 150, 120]),
    "S1009": ("aiml", ["deep_learning"], 8, [90, 60, 90, 60, 90, 150, 120]),
    "S1010": ("aiml", ["data_science"], 10, [60, 60, 60, 60, 60, 120, 90]),
    "S1011": ("aiml", ["nlp"], 5, [120, 120, 120, 120, 90, 180, 180]),
}


def months_ahead(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    return date(d.year + y, m + 1, min(d.day, 28))


def academic(roll: str) -> dict:
    """api/engine.py academic_profile, from the seed files: later attempts overwrite earlier grades."""
    s = next(p for p in seedfiles.student_profiles() if p["roll_no"] == roll)
    rows = sorted((r for r in seedfiles.student_courses() if r["roll_no"] == roll), key=lambda r: (r["attempt"], r["semester"]))
    grades, electives = {}, {}
    for r in rows:
        if r["grade"] is not None:
            grades[r["course_id"]] = r["grade"]
        if r["slot_id"]:
            electives[r["slot_id"]] = r["course_id"]
    known = KB.courses
    return {
        "student_id": roll,
        "programme": s["programme_id"],
        "semester": s["current_semester"],
        "honours": s["honours"],
        "electives": {k: v for k, v in electives.items() if k in known and v in known},
        "grades": {k: v for k, v in grades.items() if k in known},
    }


def profile(roll: str, goal_id: str | None = None, minutes: list[int] | None = None, hard: date | None = None, **extra) -> dict:
    domain, trk, months, mins = PERSONAS[roll]
    p = academic(roll)
    p.update(
        {
            "hours": {"weekday_minutes": list(minutes or mins)},
            "breaks": [],
            "exam_pause": {"on": False},
            "include_semester": True,
            "extra_tasks": [],
            "goal": {"variant_id": goal_id or tracks.make_id(KB, domain, trk), "hard_date": (hard or months_ahead(TODAY, months)).isoformat()},
        }
    )
    p.update(extra)
    return p


def plan(p: dict, events: list | None = None, today: date = TODAY, mode: str = "full", **kw) -> dict:
    return build_plan(KB, p, events or [], today, mode=mode, **kw)


def summary(pl: dict) -> dict:
    s = pl["summary"]
    cls = {}
    for m in pl["modules"].values():
        cls[m["class"]] = cls.get(m["class"], 0) + 1
    return {
        "status": pl["status"],
        "goal_h": round(s["goal_minutes"] / 60, 1),
        "capacity_h": round(s["goal_capacity_minutes"] / 60, 1),
        "buffer_h": round(s["buffer_minutes"] / 60, 1),
        "slack_h": round(s["slack_minutes"] / 60, 1),
        "short_h": round(s["shortfall_minutes"] / 60, 1),
        "finish": s["finish_date"],
        "modules": len(pl["modules"]),
        "classes": cls,
        "cuts": len(pl["cuts"]),
        "note": pl.get("note"),
    }


def answers(topic: str, pattern: str, start: date = TODAY, source: str = "practice", kind: str = "mcq") -> list[dict]:
    """Counted answers on one topic: pattern like '1110' (1 right, 0 wrong), one a minute."""
    out = []
    for i, ch in enumerate(pattern):
        out.append(
            {
                "type": "answer",
                "topic_id": topic,
                "question_id": f"sim-{topic}-{i}",
                "kind": kind,
                "correct": ch == "1",
                "source": source,
                "at": f"{start.isoformat()}T10:{i:02d}:00",
                "seq": i,
            }
        )
    return out


def module_diff(before: dict, after: dict, events: list, p: dict) -> list[dict]:
    return diff(KB, before, after, build_state(KB, p, events))


__all__ = [
    "KB", "TODAY", "PERSONAS", "tracks", "profile", "plan", "summary", "answers", "module_diff",
    "fit_options", "replan", "verify", "build_state", "academic", "months_ahead", "timedelta", "date",
]
