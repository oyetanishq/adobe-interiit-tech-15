"""OSSU Computer Science curriculum (github.com/ossu/computer-science). Its README is a set of markdown tables:

  Courses | Duration | Effort | Prerequisites | Discussion
  [Title](url) | 14 weeks | 6-10 hours/week | ... | ...
"""
from __future__ import annotations

import re

from ..fetch import Http
from . import Candidate

README_RAW = "https://raw.githubusercontent.com/ossu/computer-science/master/README.md"
REPO = "https://github.com/ossu/computer-science/blob/master/"
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
WEEKS = re.compile(r"(\d+)(?:\s*-\s*(\d+))?\s*weeks?", re.I)
HPW = re.compile(r"(\d+)(?:\s*-\s*(\d+))?\s*hours?/week", re.I)


def _mid(m: re.Match | None) -> float | None:
    if not m:
        return None
    lo = float(m.group(1))
    hi = float(m.group(2)) if m.group(2) else lo
    return (lo + hi) / 2


def _resolve(http: Http, href: str) -> str:
    if href.startswith("http"):
        return href
    page = REPO + href.lstrip("./")
    if href.startswith("coursepages/"):
        raw = http.get_text("https://raw.githubusercontent.com/ossu/computer-science/master/" + href.lstrip("./"))
        if raw:
            for m in LINK.finditer(raw):
                u = m.group(2)
                if u.startswith("http") and "github.com/ossu" not in u:
                    return u
    return page


def candidates(http: Http) -> list[Candidate]:
    md = http.get_text(README_RAW)
    if not md:
        return []
    out: list[Candidate] = []
    section = ""
    for line in md.splitlines():
        if line.startswith("#"):
            section = line.strip("# ").strip()
            continue
        if "|" not in line or line.startswith("Courses") or set(line.replace("|", "").strip()) <= set(":- "):
            continue
        cells = [c.strip() for c in line.split("|")]
        if len(cells) < 3:
            continue
        m = LINK.search(cells[0])
        if not m:
            continue
        title, href = m.group(1).strip(), m.group(2).strip()
        if "discord" in href or "reddit" in href:
            continue
        weeks, hpw = _mid(WEEKS.search(line)), _mid(HPW.search(line))
        hours = round(weeks * hpw, 1) if weeks and hpw else None
        prereq = cells[3] if len(cells) > 3 else ""
        url = _resolve(http, href)
        gated = any(h in url for h in ("coursera.org", "edx.org", "udacity.com", "udemy.com", "pluralsight", "educative.io", "brilliant.org"))
        out.append(
            Candidate(
                provider="ossu",
                url=url,
                title=title,
                source_url=README_RAW,
                discovery="ossu:readme",
                description=f"OSSU section: {section}. Prerequisites: {re.sub(LINK, r'\\1', prereq)}".strip(),
                hours_hint=hours,
                licence="unknown",
                kind_hint="video_course",
                format_hint="video",
                extra={"section": section, "weeks": weeks, "hours_per_week": hpw, "gated": gated,
                       "hours_basis": "weeks_x_hours_per_week" if hours else "llm_estimate"},
            )
        )
    # de-dup by url, keep first
    seen, uniq = set(), []
    for c in out:
        if c.url not in seen:
            seen.add(c.url)
            uniq.append(c)
    return uniq
