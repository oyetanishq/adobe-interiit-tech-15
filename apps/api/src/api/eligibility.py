"""Three-valued eligibility: every academic rule the app checks is met (True), not met (False) or unknown (None).

Unknown means the data to decide is missing: no CGPA yet, a course with no grade, a rule the institute's documents
don't give, a class time that isn't out. Unknown is never approval (release gates POLICY-05 and COLD-08): a rule set
passes only when every rule is True, and the page tells the student to check an unknown rule with the academic office.

- `all_of` / `any_of`: AND and OR over three values (a rule set; a group of courses where any one will do).
- `provenance`: whether a rule is verified, assumed or placeholder, read from its seed file's `status`/`source` line,
  with its freshness, validity, state and whether it may be stated as fact (api/freshness.py, strategy B16).
- `usable` / `gate`: only a CURRENT rule decides (F-081). A STALE or CONFLICT rule turns a check into unknown.
- `course_passed`: a prerequisite course against the academic record (api/record.py).
- `overload_precheck`: may a backlog be taken again this term as an overload. A precheck, never an approval.
- `clash_check`: which chosen courses meet at the same time, and for how many minutes a week.

Pure functions: nothing here reads the database or the knowledge base.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date
from typing import Any

from api import freshness

Tri = bool | None

OFFICE = "verify with the academic office"


# ---------------------------------------------------------------- three-valued logic


def all_of(values: Iterable[Tri]) -> Tri:
    """AND: False if any is False, True if all are True (an empty set is True), else None."""
    seen = list(values)
    if any(v is False for v in seen):
        return False
    if all(v is True for v in seen):
        return True
    return None


def any_of(values: Iterable[Tri]) -> Tri:
    """OR, for a group where any one will do: True if any is True, False only if all are False (an empty group is
    False), else None."""
    seen = list(values)
    if any(v is True for v in seen):
        return True
    if all(v is False for v in seen):
        return False
    return None


def verdict(value: Tri) -> str:
    """'pass', 'fail' or 'unknown'."""
    return "pass" if value is True else "fail" if value is False else "unknown"


# ---------------------------------------------------------------- where a rule comes from

_PLACEHOLDER = re.compile(r"placeholder", re.IGNORECASE)
_ASSUMED = re.compile(r"assum|not checked|must be checked|not recorded|unverified|given by the project team|to be confirmed", re.IGNORECASE)


def provenance(*texts: str | None, meta: dict[str, Any] | None = None, today: date | None = None, target: date | None = None) -> dict[str, Any]:
    """'verified', 'assumed' or 'placeholder', from the status and source lines of the seed data a rule comes from.

    Placeholder if any line says so; assumed if any line hedges (assumed, not checked, clause not recorded) or no line
    names a source at all; verified only when a source is given and nothing hedges it. `meta` is the block's optional
    valid_from / valid_to / checked / version / superseded_by / conflict fields; with none of them the rule is undated
    and its validity unknown, so it can't be stated as official (can_assert False).
    """
    lines = [t.strip() for t in texts if t and t.strip()]
    if any(_PLACEHOLDER.search(t) for t in lines):
        label = "placeholder"
    elif not lines or any(_ASSUMED.search(t) for t in lines):
        label = "assumed"
    else:
        label = "verified"
    return {
        "label": label,
        "note": " ".join(lines) if lines else "No source recorded.",
        **freshness.describe(label, meta, today=today, target=target, has_source=bool(lines)),
    }


def usable(source: dict[str, Any] | None) -> bool:
    """May this rule decide a check? Not when it is STALE (out of its validity window, or not checked for months) or
    in CONFLICT (F-081). A rule with no source block at all is judged by the check itself."""
    return not source or source.get("state") not in ("STALE", "CONFLICT")


def gate(value: Tri, source: dict[str, Any] | None) -> Tri:
    """A three-valued result, or unknown when the rule behind it is stale or disputed."""
    return value if usable(source) else None


def _why_unusable(source: dict[str, Any]) -> str:
    if source.get("state") == "CONFLICT":
        return "the sources on file disagree"
    if (source.get("validity") or {}).get("status") == "BLOCK":
        return "the rule on file doesn't apply to this term"
    return "the rule on file hasn't been checked for months"


# ---------------------------------------------------------------- a course against the record


def course_passed(record: dict[str, Any], course_id: str, course_semesters: Iterable[int] | None, current_semester: int | None) -> tuple[Tri, str]:
    """Whether the record shows `course_id` passed, with a short reason.

    `course_semesters` are the semesters the course can be taken in (its own, or the semesters of the elective slots
    it fills). The outcome of a course is its latest graded attempt (api/record.py). True when that attempt passed.
    None when a later attempt, or the only one, has no grade yet (in progress, or a past semester's grade missing), or
    when the record can't say. False only when verified: the latest graded attempt failed with nothing after it, or
    the course isn't on the record and every past semester it could have been taken in is complete.
    """
    lines = [line for sem in record.get("semesters", []) for line in sem["courses"] if line["course_id"] == course_id]
    graded = sorted((line for line in lines if line["grade"] is not None), key=lambda line: line["attempt"])
    last = graded[-1] if graded else None
    if last and last["status"] == "passed":
        return True, "passed"
    pending = [line for line in lines if line["grade"] is None and (last is None or line["attempt"] > last["attempt"])]
    if pending:
        return None, "in progress, no grade yet" if any(line["status"] == "in progress" for line in pending) else "no grade on record yet"
    if last:
        return False, f"not passed (latest grade {last['grade']})"
    when = sorted(set(course_semesters or []))
    if not when or current_semester is None:
        return None, f"not on your record: {OFFICE}"
    past = [n for n in when if n < current_semester]
    if not past:
        return False, f"not taken yet (semester {when[0]})"
    by_number = {s["semester"]: s for s in record.get("semesters", [])}
    # a past semester with a grade missing or an elective slot with nothing recorded could hold this course
    if any(n not in by_number or any(line["grade"] is None for line in by_number[n]["courses"]) for n in past):
        return None, f"not on your record, and semester {past[0]}'s record is incomplete"
    return False, "not taken"


# ---------------------------------------------------------------- overloads


def overload_precheck(
    *,
    semester: int | None,
    season: str,
    in_term: bool,
    cgpa: float | None,
    credits_after: int,
    limit: dict[str, Any],
    rule: dict[str, Any] | None,
) -> dict[str, Any]:
    """Whether a backlog course may be taken again this term as an overload: a precheck, never approval.

    `semester` is the course's own semester (it runs in odd or even terms like it); `credits_after` the semester's
    credits with every overload added; `limit` the credit limit with its provenance; `rule` the institute's overload
    rule (rules.json, programmes.<id>.overload), None when the rules don't give one. Missing data leaves a check
    unknown. Permission from the academic office is a separate step after any result.
    """
    assumed_parity = provenance("assumed: a course runs in odd or even terms only, like the semester it belongs to")
    checks: list[dict[str, Any]] = []

    # only an assumption, so it can pass but never fail: records show backlogs retaken in the next semester, of the
    # other parity (S1011, B12), and the precheck said "not possible" for them
    runs = None if semester is None else (semester % 2 == 1) == (season == "odd") or None
    checks.append({
        "key": "offered",
        "label": "Runs this term",
        "pass": runs,
        "detail": f"not in the catalogue: {OFFICE}" if semester is None else (
            "runs this term" if runs else f"usually runs in {'odd' if semester % 2 else 'even'} terms: {OFFICE}"),
        "source": assumed_parity,
    })
    checks.append({"key": "not_in_term", "label": "Not already this semester", "pass": not in_term, "detail": "already in this semester" if in_term else "not in this semester yet", "source": None})

    high = limit.get("max")
    checks.append({
        "key": "credits",
        "label": f"Within the {high}-credit limit" if high is not None else "Within the credit limit",
        "pass": None if high is None else credits_after <= high,
        "detail": f"no credit limit on file: {OFFICE}" if high is None else f"{credits_after} of {high} credits",
        "source": limit.get("provenance"),
    })

    rule = rule or {}
    rule_source = provenance(rule.get("status"), rule.get("source"), meta=rule) if rule else None
    if rule.get("cgpa_min") is not None:
        floor = rule["cgpa_min"]
        checks.append({
            "key": "cgpa",
            "label": f"CGPA {floor} or higher for an overload",
            "pass": None if cgpa is None else cgpa >= floor,
            "detail": f"no CGPA yet: {OFFICE}" if cgpa is None else f"yours is {cgpa:.2f}",
            "source": rule_source,
        })
    else:
        checks.append({"key": "cgpa", "label": "CGPA needed for an overload", "pass": None, "detail": f"no overload CGPA rule on file: {OFFICE}", "source": None})
    if rule.get("terms"):
        allowed = season in rule["terms"]
        checks.append({"key": "term", "label": "Overloads allowed this term", "pass": allowed, "detail": f"allowed in {', '.join(rule['terms'])} terms", "source": rule_source})
    else:
        checks.append({"key": "term", "label": "Overloads allowed this term", "pass": None, "detail": f"no rule on file for when overloads are allowed: {OFFICE}", "source": None})

    for c in checks:  # a stale or disputed rule never passes (or fails) a check: it is unknown (F-081)
        if c["pass"] is not None and not usable(c["source"]):
            c["pass"] = None
            c["detail"] = f"{c['detail']}, but {_why_unusable(c['source'])}: {OFFICE}"

    result = all_of(c["pass"] for c in checks)
    status = {True: "PASS", False: "FAIL", None: "UNKNOWN"}[result]
    if result is False:
        failing = [c["label"].lower() for c in checks if c["pass"] is False]
        next_step = f"Not possible as planned: {', '.join(failing)}."
    elif result is None:
        unknown = [c["label"].lower() for c in checks if c["pass"] is None]
        next_step = f"Unknown: {', '.join(unknown)}. {OFFICE.capitalize()} before you count on it."
    else:
        next_step = "Precheck passed. This is not an approval: ask the academic office for permission."
    return {
        "status": status,
        "checks": checks,
        "next_step": next_step,
        "permission": "A separate step: the academic office approves an overload, Kibo can't.",
    }


# ---------------------------------------------------------------- timetable clashes


def minutes(hhmm: Any) -> int | None:
    """'09:05' -> 545; None when it isn't a time."""
    if not isinstance(hhmm, str):
        return None
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", hhmm.strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def _interval(session: dict[str, Any]) -> tuple[str, int, int] | None:
    start, end = minutes(session.get("start")), minutes(session.get("end"))
    day = session.get("day")
    if not day or start is None or end is None or end <= start:
        return None
    return day, start, end


def overlap(a: tuple[int, int], b: tuple[int, int]) -> int:
    """Minutes two intervals on the same day share: max(0, min(ends) - max(starts))."""
    return max(0, min(a[1], b[1]) - max(a[0], b[0]))


def clash_check(sections: list[dict[str, Any]], source: dict[str, Any] | None = None) -> dict[str, Any]:
    """Which of the chosen courses meet at the same time.

    `sections` is [{course_id, sessions}], sessions a list of {day, start, end} or None when the course's times aren't
    known. Returns every clashing pair of courses with its overlap in minutes a week and each overlapping meeting.
    CLASH if any pair overlaps; otherwise CLEAR only when every course's times are known, else UNKNOWN. When the
    timetable itself (`source`, its provenance) is stale or disputed, the answer is UNKNOWN either way (F-081).
    """
    seen: dict[str, list[tuple[str, int, int, dict[str, Any]]]] = {}
    unresolved: list[str] = []
    for s in sections:
        cid = s["course_id"]
        if cid in seen or cid in unresolved:
            continue
        if s.get("sessions") is None:
            unresolved.append(cid)
            continue
        rows = []
        for session in s["sessions"]:
            iv = _interval(session)
            if iv is None:
                if cid not in unresolved:
                    unresolved.append(cid)
                continue
            rows.append((*iv, session))
        seen[cid] = rows

    pairs = []
    ids = list(seen)
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            meetings = []
            for day_a, s_a, e_a, _ in seen[a]:
                for day_b, s_b, e_b, _ in seen[b]:
                    if day_a != day_b:
                        continue
                    m = overlap((s_a, e_a), (s_b, e_b))
                    if m > 0:
                        meetings.append({"day": day_a, "minutes": m, "a": f"{s_a // 60:02d}:{s_a % 60:02d}–{e_a // 60:02d}:{e_a % 60:02d}", "b": f"{s_b // 60:02d}:{s_b % 60:02d}–{e_b // 60:02d}:{e_b % 60:02d}"})
            if meetings:
                pairs.append({"courses": [a, b], "minutes": sum(m["minutes"] for m in meetings), "meetings": meetings})
    status = "CLASH" if pairs else "UNKNOWN" if unresolved else "CLEAR"
    if not usable(source):
        return {"status": "UNKNOWN", "pairs": pairs, "unresolved": unresolved, "stale_source": _why_unusable(source or {})}
    return {"status": status, "pairs": pairs, "unresolved": unresolved}
