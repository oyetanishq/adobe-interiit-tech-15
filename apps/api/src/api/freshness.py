"""How fresh and how valid an official fact is, and whether Kibo may state it as fact (strategy B16).

Every academic rule or record Kibo uses is described the same way:

- Freshness (F-049): F = exp(−age_days / 180), age counted from the day someone last checked it (`checked`).
  RECENT when F ≥ 0.85 (about a month), REVIEW SOON when 0.60 ≤ F < 0.85, REVIEW NOW when F < 0.60 (about three
  months). With no `checked` date the band is UNDATED: nobody has said when it was last checked.
- Validity (F-049): a separate, hard yes/no. A rule holds for a date only when valid_from ≤ that date ≤ valid_to and
  no newer version replaces it. Outside that window it is BLOCK. One bound missing leaves that side open; both missing
  is UNKNOWN (the file doesn't say when the rule applies).
- State (F-081): CONFLICT when the file marks it disputed; STALE when blocked or REVIEW NOW; UNKNOWN when no source is
  recorded at all; otherwise CURRENT. Only CURRENT (or UNKNOWN) facts may drive a decision: a STALE or CONFLICT rule
  turns its check into "unknown" in api/eligibility.py, never a pass.
- Official status (F-083): PLACEHOLDER (stand-in data), STALE (blocked, review now or disputed), VERIFIED (a source is
  named and nothing hedges it) or ASSUMED (anything else).
- can_assert (F-083): True only when VERIFIED and VALID. Otherwise the buddy says the rule is assumed or unverified
  and points to the academic office (it abstains from stating it as official).
- Non-official sources (F-083): quality Q = A · exp(−age/180) · (1 − conflict) · completeness, where A is 1 only when
  the source may be used (see api/consent.py for the student's own data). DIRECT when Q ≥ 0.95, QUALIFY when
  0.80 ≤ Q < 0.95, ABSTAIN below 0.80.

The fields a seed file's status/source block may carry (all optional; today's files have none of them):
`valid_from`, `valid_to`, `checked` (ISO dates), `version`, `superseded_by` (a newer version exists) and `conflict`
(true, or a note saying what disagrees). Pure functions: nothing here reads the database.
"""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any

from api import clock

TAU_DAYS = 180
RECENT_MIN = 0.85
REVIEW_NOW_BELOW = 0.60
DIRECT_MIN = 0.95
QUALIFY_MIN = 0.80

BAND_LABEL = {"RECENT": "Checked recently", "REVIEW_SOON": "Review soon", "REVIEW_NOW": "Review now", "UNDATED": "Never dated"}
META_FIELDS = ("valid_from", "valid_to", "checked", "version", "superseded_by", "conflict")
# weakest first: a group of sources is only as sure as its weakest one
STATUS_ORDER = ("STALE", "PLACEHOLDER", "ASSUMED", "VERIFIED")


def as_date(value: Any) -> date | None:
    """A date from a date, a datetime or an ISO string; None when empty. Raises ValueError on a malformed string."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def meta_of(block: dict[str, Any] | None) -> dict[str, Any]:
    """The optional freshness and validity fields of a status/source block, dates parsed."""
    block = block or {}
    out: dict[str, Any] = {k: block.get(k) for k in META_FIELDS if block.get(k) not in (None, "")}
    for k in ("valid_from", "valid_to", "checked"):
        if k in out:
            out[k] = as_date(out[k])
    return out


# ---------------------------------------------------------------- freshness


def score(age_days: float) -> float:
    """F = exp(−age_days / 180); a future date counts as checked today."""
    return math.exp(-max(0.0, age_days) / TAU_DAYS)


def band(f: float | None) -> str:
    if f is None:
        return "UNDATED"
    if f >= RECENT_MIN:
        return "RECENT"
    if f >= REVIEW_NOW_BELOW:
        return "REVIEW_SOON"
    return "REVIEW_NOW"


def freshness(checked: Any, today: date) -> dict[str, Any]:
    d = as_date(checked)
    if d is None:
        return {"checked": None, "age_days": None, "score": None, "band": "UNDATED", "label": BAND_LABEL["UNDATED"]}
    age = (today - d).days
    f = score(age)
    b = band(f)
    return {"checked": d.isoformat(), "age_days": age, "score": round(f, 3), "band": b, "label": BAND_LABEL[b]}


# ---------------------------------------------------------------- validity


def validity(valid_from: Any, valid_to: Any, target: date, superseded_by: Any = None) -> dict[str, Any]:
    """VALID, BLOCK or UNKNOWN for the target date (the term the answer is about)."""
    start, end = as_date(valid_from), as_date(valid_to)
    base = {"valid_from": start.isoformat() if start else None, "valid_to": end.isoformat() if end else None, "target": target.isoformat()}
    if superseded_by:
        return {**base, "status": "BLOCK", "note": f"A newer version replaces it ({superseded_by})."}
    if start is None and end is None:
        return {**base, "status": "UNKNOWN", "note": "The file doesn't say which terms it applies to."}
    if start is not None and target < start:
        return {**base, "status": "BLOCK", "note": f"It only applies from {start.isoformat()}."}
    if end is not None and target > end:
        return {**base, "status": "BLOCK", "note": f"It applied until {end.isoformat()}: the rule for now is not on file."}
    return {**base, "status": "VALID", "note": None}


# ---------------------------------------------------------------- state, status, can_assert


def fact_state(label: str, fresh: dict[str, Any], valid: dict[str, Any], conflict: Any, has_source: bool = True) -> str:
    """CURRENT, STALE, CONFLICT or UNKNOWN (F-081)."""
    if conflict:
        return "CONFLICT"
    if valid["status"] == "BLOCK" or fresh["band"] == "REVIEW_NOW":
        return "STALE"
    if not has_source or label == "missing":
        return "UNKNOWN"
    return "CURRENT"


def official_status(label: str, state: str) -> str:
    """PLACEHOLDER, STALE, VERIFIED or ASSUMED (F-083)."""
    if label == "placeholder":
        return "PLACEHOLDER"
    if state in ("STALE", "CONFLICT"):
        return "STALE"
    return "VERIFIED" if label == "verified" else "ASSUMED"


def can_assert(status: str, valid: dict[str, Any]) -> bool:
    """F-083: an official rule is stated as fact only from a verified source that is valid for the target term."""
    return status == "VERIFIED" and valid["status"] == "VALID"


def describe(label: str, meta: dict[str, Any] | None = None, *, today: date | None = None, target: date | None = None, has_source: bool = True) -> dict[str, Any]:
    """Freshness, validity, state, official status and can_assert for a rule whose provenance label is known
    ('verified', 'assumed', 'placeholder' or 'missing'). `today` dates the freshness (the real day); `target` is
    the day the answer is about (defaults to today)."""
    today = today or clock.real_today()
    m = meta_of(meta)
    fresh = freshness(m.get("checked"), today)
    valid = validity(m.get("valid_from"), m.get("valid_to"), target or today, m.get("superseded_by"))
    state = fact_state(label, fresh, valid, m.get("conflict"), has_source)
    status = official_status(label, state)
    ok = can_assert(status, valid)
    return {
        "version": m.get("version"),
        "freshness": fresh,
        "validity": valid,
        "state": state,
        "official_status": status,
        "can_assert": ok,
        "answer_mode": "DIRECT" if ok else "ABSTAIN",
        **({"conflict": m["conflict"] if isinstance(m["conflict"], str) else "Sources on file disagree."} if m.get("conflict") else {}),
    }


def weakest(sources: list[dict[str, Any]]) -> dict[str, Any]:
    """The official status and can_assert of a group of sources: as sure as its weakest one."""
    present = [s for s in sources if s]
    if not present:
        return {"official_status": "ASSUMED", "can_assert": False}
    status = min((s.get("official_status", "ASSUMED") for s in present), key=STATUS_ORDER.index)
    return {"official_status": status, "can_assert": all(s.get("can_assert") for s in present)}


# ---------------------------------------------------------------- non-official sources (F-083)


def source_quality(allowed: bool, age_days: float | None, conflict: float = 0.0, completeness: float = 1.0) -> float:
    """Q = A · exp(−age/180) · (1 − conflict) · completeness. A is 1 only when the source may be used (never inferred);
    an undated source (age None) scores 0, so it is never stated directly."""
    if not allowed or age_days is None:
        return 0.0
    return score(age_days) * (1 - min(1.0, max(0.0, conflict))) * min(1.0, max(0.0, completeness))


def answer_mode(q: float) -> str:
    """DIRECT, QUALIFY or ABSTAIN for a non-official source's quality."""
    return "DIRECT" if q >= DIRECT_MIN else "QUALIFY" if q >= QUALIFY_MIN else "ABSTAIN"
