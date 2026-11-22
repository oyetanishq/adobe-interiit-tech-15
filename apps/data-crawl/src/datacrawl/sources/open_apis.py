"""Three public, key-free search APIs used by link curation. Each returns None when the request fails.

  MIT Learn    : https://api.learn.mit.edu/api/v1/learning_resources_search/?q=...   (OCW, MITx: courses and videos)
  Wikipedia    : https://en.wikipedia.org/w/api.php?action=query&generator=search&gsrsearch=...
  Open Library : https://openlibrary.org/search.json?q=...                           (book records)

Each keeps the metadata that comes back with the result: summaries, instructors or authors, view counts, and for
books the reader ratings.
"""
from __future__ import annotations

import html
import re
from typing import Any

from ..fetch import Http
from . import Link

MIT_URL = "https://api.learn.mit.edu/api/v1/learning_resources_search/"
WIKI_URL = "https://en.wikipedia.org/w/api.php"
OPENLIB_URL = "https://openlibrary.org/search.json"
OPENLIB_FIELDS = ("key,title,subtitle,author_name,first_publish_year,edition_count,ratings_average,ratings_count,"
                  "want_to_read_count,already_read_count,number_of_pages_median,ebook_access,subject,first_sentence,language")

_MIT_KIND = {"course": "course", "program": "course", "video": "video", "video_playlist": "playlist", "podcast": "article",
             "podcast_episode": "article", "document": "article"}


def _plain(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup or ""))).strip()


def _names(items: Any, key: str = "name") -> list[str]:
    out = []
    for i in items or []:
        name = i.get(key) if isinstance(i, dict) else i
        if name and str(name) not in out:
            out.append(str(name))
    return out


def _compact(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}


def mit_learn(http: Http, query: str, limit: int = 50) -> list[Link] | None:
    data = http.get_json(MIT_URL, {"q": query, "limit": max(1, min(limit, 50))})
    if data is None:
        return None
    out = []
    for r in data.get("results", []):
        url = (r.get("url") or "").strip()
        if not url.startswith("http"):
            continue
        runs = [x for x in r.get("runs") or [] if isinstance(x, dict)]
        instructors = [n for run in runs for n in _names(run.get("instructors"), "full_name")]
        year = next((int(run["year"]) for run in runs if str(run.get("year") or "").isdigit()), None)
        extra = _compact({
            "type": r.get("resource_category") or r.get("resource_type"),
            "platform": (r.get("platform") or {}).get("code"),
            "topics": _names(r.get("topics")),
            "departments": _names(r.get("departments")),
            "level": sorted({n for run in runs for n in _names(run.get("level"))}),
            "features": _names(r.get("course_feature")),
            "free": r.get("free"),
            "certification": r.get("certification"),
            "last_modified": (r.get("last_modified") or "")[:10],
        })
        out.append(Link(url=url, title=r.get("title") or "", source="mit", kind=_MIT_KIND.get(r.get("resource_type") or "", ""),
                        query=query, description=_plain(r.get("description") or ""),
                        author="; ".join(dict.fromkeys(instructors)) or (r.get("offered_by") or {}).get("name") or "",
                        year=year, views=r.get("views") if isinstance(r.get("views"), int) else None, extra=extra))
    return out


def wikipedia(http: Http, query: str, limit: int = 5) -> list[Link] | None:
    """One request: the search hits together with each page's short description, opening sentences and 30-day page views."""
    data = http.get_json(WIKI_URL, {
        "action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": max(1, min(limit, 20)),
        "prop": "description|extracts|pageviews|info", "exintro": 1, "explaintext": 1, "exsentences": 2, "exlimit": "max",
        "pvipdays": 30, "format": "json", "formatversion": 2,
    })
    if data is None:
        return None
    pages = sorted((data.get("query") or {}).get("pages") or [], key=lambda p: p.get("index", 0))
    out = []
    for p in pages:
        if not p.get("title"):
            continue
        views = p.get("pageviews")
        summary = " ".join(x for x in (p.get("description"), _plain(p.get("extract") or "")) if x)
        out.append(Link(url="https://en.wikipedia.org/wiki/" + p["title"].replace(" ", "_"), title=p["title"], source="wikipedia",
                        kind="reference", query=query, description=summary,
                        views=sum(v or 0 for v in views.values()) if isinstance(views, dict) else None,
                        extra=_compact({"length": p.get("length"), "last_edited": (p.get("touched") or "")[:10]})))
    return out


def open_library(http: Http, query: str, limit: int = 20) -> list[Link] | None:
    data = http.get_json(OPENLIB_URL, {"q": query, "limit": max(1, min(limit, 50)), "fields": OPENLIB_FIELDS})
    if data is None:
        return None
    out = []
    for d in data.get("docs", []):
        if not d.get("key") or not d.get("title"):
            continue
        first = d.get("first_sentence")
        rating = d.get("ratings_average")
        extra = _compact({
            "editions": d.get("edition_count"), "pages": d.get("number_of_pages_median"),
            "want_to_read": d.get("want_to_read_count"), "already_read": d.get("already_read_count"),
            "ebook_access": d.get("ebook_access"), "subjects": (d.get("subject") or [])[:8], "language": (d.get("language") or [])[:3],
        })
        out.append(Link(url="https://openlibrary.org" + d["key"], title=d["title"], source="books", kind="book", query=query,
                        description=" ".join(x for x in (d.get("subtitle"), first[0] if isinstance(first, list) and first else first) if x),
                        author="; ".join((d.get("author_name") or [])[:4]), year=d.get("first_publish_year"),
                        rating=round(float(rating), 2) if isinstance(rating, (int, float)) else None,
                        rating_count=d.get("ratings_count") if isinstance(d.get("ratings_count"), int) else None, extra=extra))
    return out
