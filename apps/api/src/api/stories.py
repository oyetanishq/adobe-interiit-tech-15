"""SQL story cases (docs/sql-story-questions.md): the case board and the hints after a wrong run.

A case is a set of SQL practicals that share a `story.case_id`, told in chapters, plus written debriefs set in the
same world. Nothing here grades: the grader compares results, as for any SQL practical. This module only:

- lists the cases with each chapter's state for one student, and the clue a solved chapter revealed;
- after a run or submission that doesn't match, says what differs on the sample data (row count, repeated rows,
  NULLs, columns), worked out by code from the comparison the grader already shows the student, and gives the
  chapter's next hint. Hints are written with the chapter and checked offline; they never contain the reference
  query, and hidden data is never described.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from api import bank


def case_questions() -> dict[str, list[bank.Question]]:
    out: dict[str, list[bank.Question]] = {}
    for q in bank.bank().questions.values():
        if q.story and q.story.get("case_id"):
            out.setdefault(q.story["case_id"], []).append(q)
    return out


def board(done: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Every case, its chapters in order with the student's state, and its written debriefs.
    `done` is practice._attempted: each question's latest attempt (not a run)."""
    cases = []
    for case_id, qs in sorted(case_questions().items()):
        chapters, debriefs = [], []
        for q in qs:
            a = done.get(q.id)
            solved = bool(a and a.get("status") == "graded" and (a.get("score") or 0) >= 1)
            state = "solved" if solved else "tried" if a else "new"
            if q.kind == "practical":
                chapters.append({
                    "id": q.id, "chapter": q.story.get("chapter"), "title": q.title, "level": q.level, "state": state,
                    "clue": q.story.get("clue") if solved else None,
                })
            else:
                debriefs.append({"id": q.id, "after_chapter": q.story.get("after_chapter"), "title": q.title, "level": q.level,
                                 "state": "done" if a else "new"})
        chapters.sort(key=lambda c: c["chapter"] or 0)
        debriefs.sort(key=lambda d: (d["after_chapter"] or 0, d["id"]))
        first = next((q for q in qs if q.kind == "practical"), qs[0])  # a debrief may sit on another topic
        solved = sum(1 for c in chapters if c["state"] == "solved")
        nxt = next((c["id"] for c in chapters if c["state"] != "solved"), None)
        cases.append({
            "case_id": case_id, "title": first.story.get("case_title"), "topic_id": first.topic_id,
            "chapters": chapters, "debriefs": debriefs, "solved": solved, "next": nxt,
            "closed": bool(chapters) and solved == len(chapters),
        })
    return cases


# ------------------------------------------------------------------------------------------------ hints


def _rows(t: dict[str, Any] | None) -> list[tuple]:
    return [tuple("" if v is None else str(v) for v in r) for r in (t or {}).get("rows") or []]


def diagnose(visual: dict[str, Any] | None) -> str | None:
    """What differs between the student's sample result and the expected one, in words. None if it matched or
    didn't run (the error is shown already)."""
    if not visual or visual.get("kind") != "sql":
        return None
    sample = next((d for d in visual.get("datasets") or [] if d.get("group") == "sample"), None)
    if not sample or sample.get("verdict") in ("accepted", "error") or "actual" not in sample:
        return None
    exp, act = sample.get("expected") or {}, sample.get("actual") or {}
    ecols = [str(c).lower() for c in exp.get("columns") or []]
    acols = [str(c).lower() for c in act.get("columns") or []]
    missing = [c for c in ecols if c not in acols]
    extra = [c for c in acols if c not in ecols]
    if missing or extra:
        parts = []
        if missing:
            parts.append("it has no column named " + ", ".join(f"`{c}`" for c in missing))
        if extra:
            parts.append("it has a column the task doesn't ask for: " + ", ".join(f"`{c}`" for c in extra))
        return "Check the columns: " + "; ".join(parts) + ". Name them with AS exactly as the task says."
    n_exp, n_act = int(exp.get("total") or 0), int(act.get("total") or 0)
    rows = _rows(act)
    if n_act > n_exp:
        dup = [r for r, k in Counter(rows).items() if k > 1]
        if dup and len(set(_rows(exp))) == len(_rows(exp)):
            return (f"Your result has {n_act} rows where {n_exp} are expected, and some rows appear more than once. "
                    "Something repeats them: a join that matches several rows, or a missing DISTINCT.")
        return f"Your result has {n_act} rows where {n_exp} are expected: a filter or a join condition lets in rows it shouldn't."
    if n_act < n_exp:
        if n_act == 0:
            return f"Your query returns no rows where {n_exp} are expected: a condition is never true. Check comparisons with dates, NULLs and exact text."
        return f"Your result has {n_act} rows where {n_exp} are expected: a filter is too strict, or an inner join drops rows that have no match."
    exp_nulls = any(v == "" for r in _rows(exp) for v in r)
    act_nulls = any(v == "" for r in rows for v in r)
    if act_nulls and not exp_nulls:
        return "The row count is right, but your result has empty (NULL) values where the expected one has none."
    if exp_nulls and not act_nulls:
        return "The row count is right, but the expected result keeps some empty (NULL) values that yours has filled in or dropped."
    note = sample.get("note")
    return "The row count is right, but some values differ" + (f": {note}." if note else ".")


def missed(a: dict[str, Any]) -> bool:
    """A graded attempt that didn't get there: a submit short of full marks, or a run whose sample didn't match
    (a run has no score)."""
    if a.get("status") != "graded":
        return False
    if a.get("context") != "run":
        return (a.get("score") or 0) < 1
    sample = next((d for d in ((a.get("result") or {}).get("visual") or {}).get("datasets") or [] if d.get("group") == "sample"), None)
    return not sample or sample.get("verdict") != "accepted"


def hint(q: bank.Question, failures: int) -> dict[str, Any] | None:
    """The chapter's hint for the n-th failed try (1-based): one more each time, the last one repeated."""
    hints = (q.story or {}).get("hints") or []
    if not hints or failures < 1:
        return None
    k = min(failures, len(hints))
    return {"text": hints[k - 1], "step": k, "of": len(hints)}


def story_help(q: bank.Question, result: dict[str, Any] | None, failures: int) -> dict[str, Any] | None:
    """For a story chapter's run or submission that didn't match: what differs, and the next hint."""
    if not q.story or q.kind != "practical":
        return None
    return {"diagnosis": diagnose((result or {}).get("visual")), "hint": hint(q, failures)}
