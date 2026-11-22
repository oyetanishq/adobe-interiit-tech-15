"""NPTEL. The public site is a SvelteKit app; its data endpoints return the full catalogue and per-course outlines.

  catalogue : https://nptel.ac.in/courses/__data.json            (~3.5k courses, discipline ids)
  outline   : https://nptel.ac.in/courses/<id>/__data.json       (units -> lessons with YouTube ids)
  syllabus  : https://archive.nptel.ac.in/content/syllabus_pdf/<id>.pdf
"""
from __future__ import annotations

import re
from typing import Any

from ..devalue import first_data
from ..fetch import Http
from . import Candidate

CATALOGUE_URL = "https://nptel.ac.in/courses/__data.json"
COURSE_URL = "https://nptel.ac.in/courses/{id}"
OUTLINE_URL = "https://nptel.ac.in/courses/{id}/__data.json"
SYLLABUS_URL = "https://archive.nptel.ac.in/content/syllabus_pdf/{id}.pdf"
LICENCE = "CC BY-NC-SA 4.0"

# Discipline ids from the catalogue. CS and Maths are always scanned; other disciplines are added when a
# skill name or keyword contains one of the trigger words below (UPSC -> humanities/economics/law, startup -> management...).
DEFAULT_DISCIPLINES = {"106": "Computer Science and Engineering", "111": "Mathematics"}
DISCIPLINE_TRIGGERS: dict[str, tuple[str, ...]] = {
    "109": ("humanities", "history", "polity", "political", "sociology", "geography", "psychology", "philosophy",
            "public administration", "ethics", "english", "linguistics", "literature", "social science", "anthropology"),
    "130": ("economics", "economy", "econometrics"),
    "129": ("law", "legal", "constitution", "intellectual property"),
    "110": ("management", "business", "entrepreneurship", "marketing", "finance", "startup", "product management",
            "accounting", "strategy", "operations", "organisational", "organizational"),
    "115": ("physics", "mechanics", "quantum"),
    "104": ("chemistry", "biochemistry"),
    "102": ("biotechnology", "biology", "bioinformatics", "genetics"),
    "117": ("electronics", "signal processing", "vlsi", "embedded", "communication systems"),
    "108": ("electrical", "power systems", "control systems"),
    "112": ("mechanical", "thermodynamics", "manufacturing", "robotics"),
    "105": ("civil", "structural", "geotechnical", "transportation"),
    "103": ("chemical engineering", "process control"),
    "101": ("aerospace", "aeronautics"),
    "120": ("environmental",),
    "131": ("climate", "energy", "sustainability"),
    "119": ("atmospheric",),
    "124": ("building architecture", "urban planning", "architectural design"),
    "126": ("agriculture",),
}


def disciplines_for(skill_text: str) -> set[str]:
    text = skill_text.lower()
    ids = set(DEFAULT_DISCIPLINES)
    for did, words in DISCIPLINE_TRIGGERS.items():
        if any(w in text for w in words):
            ids.add(did)
    return ids


def load_catalogue(http: Http) -> tuple[list[dict[str, Any]], dict[str, str]]:
    payload = http.get_json(CATALOGUE_URL)
    if not payload:
        return [], {}
    data = first_data(payload) or {}
    courses = [c for c in data.get("courses", []) if isinstance(c, dict) and c.get("id")]
    disciplines = {str(d["id"]): d["name"] for d in data.get("disciplines", []) if isinstance(d, dict)}
    return courses, disciplines


def clean_title(t: str) -> str:
    return re.sub(r"^\s*NOC\s*:\s*", "", t or "").strip()


def catalogue_candidates(http: Http, courses: list[dict[str, Any]], discipline_ids: set[str]) -> list[Candidate]:
    out = []
    for c in courses:
        if str(c.get("disciplineId")) not in discipline_ids:
            continue
        cid = str(c["id"])
        out.append(
            Candidate(
                provider="nptel",
                url=COURSE_URL.format(id=cid),
                title=clean_title(c.get("title", "")),
                source_url=CATALOGUE_URL,
                discovery="nptel:catalogue",
                instructors=[p.strip() for p in re.split(r"[\r\n;]+", c.get("professor") or "") if p.strip()],
                institution=c.get("instituteName"),
                licence=LICENCE,
                credit_eligible=True,
                kind_hint="video_course" if (c.get("contentType") or "Video") == "Video" else "notes",
                format_hint="video" if (c.get("contentType") or "Video") == "Video" else "text",
                extra={"nptel_id": cid, "noc": bool(c.get("noccourse")), "discipline_id": str(c.get("disciplineId"))},
            )
        )
    return out


def fetch_outline(http: Http, nptel_id: str) -> dict[str, Any] | None:
    payload = http.get_json(OUTLINE_URL.format(id=nptel_id))
    if not payload:
        return None
    data = first_data(payload) or {}
    return data.get("courseOutline")


def outline_units(outline: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalise to [{name, lessons:[{name, youtube_id}]}]. Old (non-NOC) courses often have one giant unit."""
    units = []
    for u in outline.get("units") or []:
        lessons = [{"name": (l.get("name") or "").strip(), "youtube_id": l.get("youtube_id")} for l in (u.get("lessons") or []) if isinstance(l, dict)]
        lessons = [l for l in lessons if l["name"]]
        if lessons:
            units.append({"name": (u.get("name") or "").strip(), "lessons": lessons})
    return units


HOURS_PER_LESSON = {True: 0.45, False: 1.5}   # NOC: ~20 min video + practice; legacy: ~55 min lecture + practice
TARGET_MODULE_HOURS = 2.5
MAX_MODULE_HOURS = 3.5


def chunk_units(units: list[dict[str, Any]], noc: bool) -> list[dict[str, Any]]:
    """Split each unit (a NOC week, or a legacy course's single giant unit) into modules of about 1-3 hours,
    the smallest scheduled unit in the report (§7.1). A unit that already fits stays whole.
    Each chunk gets `hours` and `hours_basis` = lesson_count_estimate."""
    per = HOURS_PER_LESSON[noc]
    out = []
    for u in units:
        ls = u["lessons"]
        total = len(ls) * per
        if total <= MAX_MODULE_HOURS:
            out.append({"name": u["name"], "lessons": ls, "hours": round(max(1.0, total), 1)})
            continue
        n_chunks = max(1, -(-int(total * 10) // int(3.0 * 10)))  # ceil(total / 3h): no chunk above ~3 hours
        size = -(-len(ls) // n_chunks)  # ceil
        for i in range(0, len(ls), size):
            part = ls[i : i + size]
            label = f"{u['name']} (part {i // size + 1})" if u["name"] else f"lessons {i + 1}-{i + len(part)}"
            out.append({"name": label, "lessons": part, "hours": round(max(1.0, len(part) * per), 1)})
    return out


def syllabus_text(http: Http, nptel_id: str, max_chars: int = 3000) -> str:
    raw = http.get_bytes(SYLLABUS_URL.format(id=nptel_id))
    if not raw:
        return ""
    try:
        import io

        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw))
        text = "\n".join((p.extract_text() or "") for p in reader.pages[:3])
        return re.sub(r"[ \t]+", " ", text)[:max_chars]
    except Exception:  # noqa: BLE001 - a broken PDF must never stop the crawl
        return ""
