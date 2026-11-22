"""MIT OpenCourseWare via the MIT Learn search API (public, read-only) plus each course's own data.json pages.

  search : https://api.learn.mit.edu/api/v1/learning_resources_search/?platform=ocw&resource_type=course&q=...
  course : https://ocw.mit.edu/courses/<slug>/data.json
  pages  : https://ocw.mit.edu/courses/<slug>/pages/{calendar,lecture-notes,syllabus}/data.json  -> {"content": html}
"""
from __future__ import annotations

from typing import Any

from ..fetch import Http, html_to_lines
from . import Candidate

SEARCH_URL = "https://api.learn.mit.edu/api/v1/learning_resources_search/"
LICENCE = "CC BY-NC-SA 4.0"


def search(http: Http, query: str, limit: int = 10) -> list[dict[str, Any]]:
    data = http.get_json(SEARCH_URL, {"platform": "ocw", "resource_type": "course", "q": query, "limit": limit})
    return [r for r in (data or {}).get("results", []) if r.get("url", "").startswith("https://ocw.mit.edu/courses/")]


def to_candidate(r: dict[str, Any], skill_id: str) -> Candidate:
    runs = r.get("runs") or []
    instructors = []
    level = None
    for run in runs:
        for ins in run.get("instructors") or []:
            name = ins.get("full_name") or " ".join(x for x in (ins.get("first_name"), ins.get("last_name")) if x)
            if name and name not in instructors:
                instructors.append(name)
        level = level or [lv.get("name") if isinstance(lv, dict) else lv for lv in (run.get("level") or [])]
    hours = None
    wk_lo, wk_hi = r.get("min_weekly_hours"), r.get("max_weekly_hours")
    weeks = r.get("min_weeks") or r.get("max_weeks")
    if weeks and (wk_lo or wk_hi):
        hours = float(weeks) * float(((wk_lo or wk_hi) + (wk_hi or wk_lo)) / 2)
    return Candidate(
        provider="mit_ocw",
        url=r["url"].rstrip("/") + "/",
        title=r.get("title", ""),
        source_url=SEARCH_URL,
        discovery="ocw:search",
        description=(r.get("description") or "")[:1200],
        instructors=instructors,
        institution="MIT",
        hours_hint=hours,
        licence=LICENCE if r.get("license_cc", True) else "unknown",
        kind_hint="video_course" if "Lecture Videos" in str(r.get("course_feature") or "") else "notes",
        format_hint="video" if "Lecture Videos" in str(r.get("course_feature") or "") else "text",
        skill_hints=[skill_id],
        extra={
            "hours_basis": "source_stated" if hours else "llm_estimate",
            "readable_id": r.get("readable_id"),
            "topics": [t.get("name") for t in r.get("topics", []) if isinstance(t, dict)],
            "features": r.get("course_feature") or [],
            "level": level,
        },
    )


def newest_runs(cands: list[Candidate]) -> list[Candidate]:
    """readable_id looks like '6.006+spring_2020'. Keep one candidate per course number: the latest year."""
    import re

    best: dict[str, tuple[int, Candidate]] = {}
    for c in cands:
        rid = str(c.extra.get("readable_id") or "")
        num = rid.split("+")[0] or c.url
        m = re.search(r"(19|20)\d{2}", rid) or re.search(r"(19|20)\d{2}", c.url)
        year = int(m.group(0)) if m else 0
        if num not in best or year > best[num][0]:
            if num in best:  # carry over skill hints from the older run
                for h in best[num][1].skill_hints:
                    if h not in c.skill_hints:
                        c.skill_hints.append(h)
            best[num] = (year, c)
    return [c for _, c in best.values()]


def course_meta(http: Http, course_url: str) -> dict[str, Any]:
    return http.get_json(course_url + "data.json") or {}


def outline_lines(http: Http, course_url: str, max_lines: int = 60) -> tuple[str, list[str]]:
    """Best structured source first: calendar (session list), then lecture notes, then syllabus."""
    for page in ("pages/calendar", "pages/lecture-notes", "pages/syllabus"):
        data = http.get_json(f"{course_url}{page}/data.json")
        html = (data or {}).get("content")
        if html:
            lines = [l for l in html_to_lines(html) if len(l) > 3]
            if len(lines) >= 3:
                return page, lines[:max_lines]
    return "", []
