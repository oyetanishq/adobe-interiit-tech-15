"""SQL story cases (docs/assessment/sql-game/sql-story-questions.md) and the case room (docs/assessment/sql-game/sql-case-room.md).

A case is a set of SQL practicals that share a `story.case_id`, told in chapters, plus written debriefs set in the
same world. Nothing here grades: the grader compares results, as for any SQL practical. This module only:

- lists the cases with each chapter's state for one student, and the clue a solved chapter revealed;
- builds the case room's state: the chapters in order, which are open, the tables they release, and what solving
  them has revealed (people and their facts, evidence on the board, the verdict once the case is closed), with a
  display-only score. Nothing the student hasn't earned leaves the server;
- after a run or submission that doesn't match, says what differs on the sample data (row count, repeated rows,
  NULLs, columns), worked out by code from the comparison the grader already shows the student, and names a
  known mistake when the sample result is exactly one of the chapter's traps;
- reveals the chapter's hints one at a time, on request. Hints are written with the chapter and checked offline;
  they never contain the reference query, and hidden data is never described.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime
from typing import Any

from api import bank

# The case score (display only: mastery reads the attempts, not this). A chapter is worth 100, less 20 for each
# hint revealed before it was solved and 5 for each submit that missed; never below 20. Runs are free.
BASE, HINT_COST, MISS_COST, FLOOR = 100, 20, 5, 20
# Ranks as shares of the case's maximum (the template's 520 and 380 of 600), best first
RANKS = ((0.865, "Lead investigator"), (0.63, "Investigator"), (0.0, "Analyst"))
# The grader's SQL visual keeps the first 50 rows of a result: a trap is recognised only when it has no more
TRAP_ROWS = 50


def case_questions() -> dict[str, list[bank.Question]]:
    out: dict[str, list[bank.Question]] = {}
    for q in bank.bank().questions.values():
        if q.story and q.story.get("case_id"):
            out.setdefault(q.story["case_id"], []).append(q)
    return out


# ------------------------------------------------------------------------------------------------ history


def record(rows: list[dict[str, Any]], hint_times: list[datetime] | None = None) -> dict[str, Any]:
    """One chapter for one student, from its attempts (id order; runs included) and the times its hints were
    revealed. Solved means a graded submit at full marks, ever: a later miss doesn't take it back."""
    subs = [r for r in rows if r.get("context") != "run"]
    solved_row = next((r for r in subs if r.get("status") == "graded" and (r.get("score") or 0) >= 1), None)
    before = subs[: subs.index(solved_row)] if solved_row else subs
    misses = sum(1 for r in before if r.get("status") == "graded" and (r.get("score") or 0) < 1)
    solved_at = solved_row.get("at") if solved_row else None
    hints = hint_times or []
    paid = sum(1 for t in hints if solved_at is None or t is None or t <= solved_at)
    first = next((r.get("at") for r in rows if r.get("at")), None)
    seconds = int((solved_at - first).total_seconds()) if solved_at and first else None
    state = "solved" if solved_row else "tried" if subs or any(r.get("status") == "graded" for r in rows) else "new"
    return {"state": state, "misses": misses, "hints": len(hints), "paid_hints": paid, "solved_at": solved_at,
            "seconds": max(seconds, 1) if seconds is not None else None, "xp": score(paid, misses)}


def score(hints: int, misses: int) -> int:
    return max(FLOOR, BASE - HINT_COST * hints - MISS_COST * misses)


def rank(xp: int, best: int) -> str:
    return next(name for share, name in RANKS if xp >= share * best)


def _chapters_and_debriefs(qs: list[bank.Question]) -> tuple[list[bank.Question], list[bank.Question]]:
    chapters = sorted((q for q in qs if q.kind == "practical"), key=lambda q: q.story.get("chapter") or 0)
    debriefs = sorted((q for q in qs if q.kind != "practical"), key=lambda q: (q.story.get("after_chapter") or 0, q.id))
    return chapters, debriefs


def board(history: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Every case, its chapters in order with the student's state, and its written debriefs.
    `history`: each question's attempts for this student, in id order."""
    cases = []
    for case_id, qs in sorted(case_questions().items()):
        chs, dbs = _chapters_and_debriefs(qs)
        chapters = []
        for q in chs:
            state = record(history.get(q.id, []))["state"]
            chapters.append({"id": q.id, "chapter": q.story.get("chapter"), "title": q.title, "level": q.level, "state": state,
                             "clue": q.story.get("clue") if state == "solved" else None})
        debriefs = [{"id": q.id, "after_chapter": q.story.get("after_chapter"), "title": q.title, "level": q.level,
                     "state": "done" if any(r.get("context") != "run" for r in history.get(q.id, [])) else "new"} for q in dbs]
        first = chs[0] if chs else qs[0]  # a debrief may sit on another topic
        solved = sum(1 for c in chapters if c["state"] == "solved")
        brief = (next((q.story["case"] for q in chs if q.story.get("case")), {}).get("brief")) or {}
        cases.append({
            "case_id": case_id, "title": first.story.get("case_title"), "topic_id": first.topic_id,
            "case_no": brief.get("case_no"), "tagline": brief.get("tagline"), "org": brief.get("org"),
            "chapters": chapters, "debriefs": debriefs, "solved": solved,
            "next": next((c["id"] for c in chapters if c["state"] != "solved"), None),
            "closed": bool(chapters) and solved == len(chapters),
        })
    return cases


# ------------------------------------------------------------------------------------------------ the room


def _seen(after: Any, solved: set[int], closed: bool) -> bool:
    """Revealed yet? `after` is the chapter whose solve reveals it, 0 from the start, "v" once the case is closed."""
    if after in (0, None):
        return True
    if after == "v":
        return closed
    return int(after) in solved


def _people(meta: dict[str, Any], solved: set[int], closed: bool) -> list[dict[str, Any]]:
    out = []
    for p in meta.get("people") or []:
        if not _seen(p.get("after", 0), solved, closed):
            continue
        status = [s for s in p.get("status") or [] if _seen(s[0], solved, closed)]
        last = status[-1] if status else [0, "Person of interest", ""]
        out.append({
            "key": p["key"], "name": p["name"], "role": p.get("role") or "", "statement": p.get("statement"),
            "facts": [f[1] for f in p.get("facts") or [] if _seen(f[0], solved, closed)],
            "status": {"text": last[1], "tone": last[2] if len(last) > 2 else ""}, "look": p.get("look") or {},
        })
    return out


def _board(meta: dict[str, Any], solved: set[int], closed: bool) -> dict[str, Any]:
    items = []
    for i in (meta.get("board") or {}).get("items") or []:
        if not _seen(i.get("after", 0), solved, closed):
            continue
        it = {k: v for k, v in i.items() if k not in ("stamps", "ring")}
        stamps = [s for s in i.get("stamps") or [] if _seen(s.get("after", 0), solved, closed)]
        it["stamp"] = {"text": stamps[-1]["text"], "tone": stamps[-1].get("tone") or ""} if stamps else None
        it["ring"] = bool(i.get("ring")) and _seen(i["ring"], solved, closed)
        items.append(it)
    ids = {i["id"] for i in items}
    links = [{"from": lk[0], "to": lk[1], "after": lk[2], "style": lk[3] if len(lk) > 3 else ""}
             for lk in (meta.get("board") or {}).get("links") or []
             if lk[0] in ids and lk[1] in ids and _seen(lk[2], solved, closed)]
    return {"items": items, "links": links}


def room(case_id: str, history: dict[str, list[dict[str, Any]]], hints: dict[str, list[datetime]]) -> dict[str, Any] | None:
    """The case room for one student: everything the page shows, gated by what they have solved."""
    qs = case_questions().get(case_id)
    if not qs:
        return None
    chs, dbs = _chapters_and_debriefs(qs)
    if not chs:
        return None
    meta = next((q.story["case"] for q in chs if q.story.get("case")), {})
    recs = {q.id: record(history.get(q.id, []), hints.get(q.id)) for q in chs}
    solved = {q.story["chapter"] for q in chs if recs[q.id]["state"] == "solved"}
    closed = len(solved) == len(chs)

    chapters, opened, prev_solved = [], set(), True
    for q in chs:
        r, s = recs[q.id], q.story
        # Open: the first chapter, the one after a solved chapter, and any chapter already started elsewhere
        is_open = prev_solved or r["state"] != "new"
        prev_solved = r["state"] == "solved"
        if is_open:
            opened.update(s.get("tables") or [])
        all_hints = s.get("hints") or []
        chapters.append({
            "id": q.id, "chapter": s["chapter"], "title": q.title, "short_title": _short(q.title), "level": q.level,
            "concept": s.get("concept_label") or "", "state": r["state"], "open": is_open, "tables": s.get("tables") or [],
            "clue": {"title": s.get("clue_title") or "", "text": s.get("clue"), "note": s.get("clue_note") or ""} if r["state"] == "solved" else None,
            "hints": all_hints[: r["hints"]], "hints_total": len(all_hints), "hints_paid": r["paid_hints"],
            "misses": r["misses"], "xp": r["xp"], "seconds": r["seconds"],
            "solved_at": r["solved_at"].isoformat() if r["solved_at"] else None,
        })
    nxt = next((c for c in chapters if c["state"] != "solved"), None)

    first_use: dict[str, str] = {}
    for c in chapters:
        for t in c["tables"]:
            first_use.setdefault(t, c["id"])
    tables = []
    for name, info in (meta.get("tables") or {}).items():
        if name not in first_use:
            continue
        tables.append({"name": name, "about": info.get("about", "").strip(), "open": name in opened, "file_from": first_use[name],
                       "columns": [{"name": k, "meaning": v} for k, v in (info.get("columns") or {}).items()] if name in opened else []})

    best = BASE * len(chs)
    xp = sum(c["xp"] for c in chapters if c["state"] == "solved")
    live = sum(c["xp"] for c in chapters)  # what's still reachable: solved chapters as scored, the rest at their live value
    verdict = meta.get("verdict") if closed else None
    return {
        "case_id": case_id, "title": chs[0].story.get("case_title"), "topic_id": chs[0].topic_id,
        "setting": meta.get("setting") or "", "intro_md": meta.get("intro_md") or "", "brief": meta.get("brief") or {},
        "chapters": chapters, "tables": tables,
        "debriefs": [{"id": q.id, "after_chapter": q.story.get("after_chapter"), "title": q.title, "level": q.level,
                      "state": "done" if any(r.get("context") != "run" for r in history.get(q.id, [])) else "new"} for q in dbs],
        "solved": len(solved), "total": len(chs), "next": nxt["id"] if nxt else None, "closed": closed,
        "people": _people(meta, solved, closed), "board": _board(meta, solved, closed), "verdict": verdict,
        "score": {"xp": xp, "max": best, "rank": rank(xp, best) if closed else None, "best_rank": rank(live, best),
                  "rules": {"base": BASE, "hint": HINT_COST, "miss": MISS_COST, "floor": FLOOR}},
    }


def _short(title: str) -> str:
    """'Case file 4: Too good to be private' -> 'Too good to be private'"""
    head, sep, rest = title.partition(": ")
    return rest if sep and head.lower().startswith("case file") else title


# ------------------------------------------------------------------------------------------------ hints


def hint_state(q: bank.Question, revealed: int) -> dict[str, Any] | None:
    """A story chapter's hints shown so far, and how many there are."""
    if not q.story or q.kind != "practical":
        return None
    hints = q.story.get("hints") or []
    return {"shown": hints[:revealed], "total": len(hints)}


# ------------------------------------------------------------------------------------------------ after a miss


def _rows(t: dict[str, Any] | None) -> list[tuple]:
    return [tuple("" if v is None else str(v) for v in r) for r in (t or {}).get("rows") or []]


def _sample(visual: dict[str, Any] | None) -> dict[str, Any] | None:
    if not visual or visual.get("kind") != "sql":
        return None
    return next((d for d in visual.get("datasets") or [] if d.get("group") == "sample"), None)


def diagnose(visual: dict[str, Any] | None) -> str | None:
    """What differs between the student's sample result and the expected one, in words. None if it matched or
    didn't run (the error is shown already)."""
    sample = _sample(visual)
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


def fingerprint(columns: list[Any], rows: list[list[Any]]) -> dict[str, Any]:
    """A result's identity, order ignored, so a student's sample result can be matched to a trap's without
    storing the trap's rows. Computed offline from the executor's own cells (questions-generator/part-b/lib/build.py)
    and here from the grader's visual, which carries the same cells."""
    body = sorted(json.dumps([None if v is None else str(v) for v in r]) for r in rows)
    digest = hashlib.sha256(json.dumps([[str(c).lower() for c in columns], body]).encode()).hexdigest()[:24]
    return {"rows": len(rows), "digest": digest if len(rows) <= TRAP_ROWS else None}


def nudge(q: bank.Question, visual: dict[str, Any] | None) -> str | None:
    """The known mistake a missed sample result is exactly: one of the chapter's traps, by its result."""
    sample = _sample(visual)
    if not sample or sample.get("verdict") != "wrong_answer" or "actual" not in sample:
        return None
    act = sample["actual"]
    total = int(act.get("total") or 0)
    if total > TRAP_ROWS:
        return None
    fp = fingerprint(act.get("columns") or [], act.get("rows") or [])
    for t in (q.story or {}).get("traps") or []:
        if t.get("digest") and t.get("rows") == total and t["digest"] == fp["digest"]:
            return t.get("why")
    return None


def missed(a: dict[str, Any]) -> bool:
    """A graded attempt that didn't get there: a submit short of full marks, or a run whose sample didn't match
    (a run has no score)."""
    if a.get("status") != "graded":
        return False
    if a.get("context") != "run":
        return (a.get("score") or 0) < 1
    sample = _sample((a.get("result") or {}).get("visual") or {})
    return not sample or sample.get("verdict") != "accepted"


def story_help(q: bank.Question, result: dict[str, Any] | None, revealed: int = 0) -> dict[str, Any] | None:
    """For a story chapter's run or submission that didn't match: what differs, the known mistake it matches, and
    the hints the student has revealed so far (more only on request)."""
    if not q.story or q.kind != "practical":
        return None
    visual = (result or {}).get("visual")
    return {"diagnosis": diagnose(visual), "nudge": nudge(q, visual), "hints": hint_state(q, revealed)}
