"""YouTube search without an API key.

The public results page embeds its data as JSON (`var ytInitialData = {...}`); we read the first page only.

  videos    : https://www.youtube.com/results?search_query=<q>&sp=EgIQAQ==   (about 20 per page)
  playlists : https://www.youtube.com/results?search_query=<q>&sp=EgIQAw==   (about 20 per page)

Kept per video: channel, view count, length, description snippet, how long ago it was published, verified badge.
Kept per playlist: channel, number of videos, description. Likes and comments are not on this page.

This is an unofficial page format and can change without notice; when it does, `search` returns None and the
caller records YouTube as failed for that skill instead of storing nothing silently.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

from ..fetch import Http
from . import Link

RESULTS_URL = "https://www.youtube.com/results"
FILTERS = {"video": "EgIQAQ==", "playlist": "EgIQAw=="}
# The page is only served in full to a browser-like client.
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}
_DATA = re.compile(r"var ytInitialData = (\{.*?\});</script>", re.S)
_AGO = re.compile(r"(\d+)\s*(y|yr|year|mo|month|w|wk|week|d|day|h|hr|hour|min|minute)s?\b", re.I)
_DAYS = {"y": 365, "yr": 365, "year": 365, "mo": 30, "month": 30, "w": 7, "wk": 7, "week": 7, "d": 1, "day": 1}


def _text(node: Any) -> str:
    if not isinstance(node, dict):
        return ""
    if "simpleText" in node:
        return str(node["simpleText"])
    if "content" in node:
        return str(node["content"])
    return "".join(str(r.get("text", "")) for r in node.get("runs", []) if isinstance(r, dict))


def _find(node: Any, key: str) -> list[Any]:
    """Every value stored under `key` anywhere inside `node`."""
    out: list[Any] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                out.append(v)
            out += _find(v, key)
    elif isinstance(node, list):
        for x in node:
            out += _find(x, key)
    return out


def _int(text: str) -> int | None:
    m = re.search(r"\d[\d,]*", text or "")
    return int(m.group(0).replace(",", "")) if m else None


def _minutes(length: str) -> int | None:
    """'48:50:20' -> 2930, '12:34' -> 13."""
    parts = (length or "").split(":")
    if not parts or not all(p.isdigit() for p in parts):
        return None
    seconds = 0
    for p in parts:
        seconds = seconds * 60 + int(p)
    return max(1, round(seconds / 60))


def _year(ago: str) -> int | None:
    """'2 years ago' -> the year that was. Approximate by design: the page gives no date."""
    m = _AGO.search(ago or "")
    if not m:
        return None
    days = int(m.group(1)) * _DAYS.get(m.group(2).lower(), 0)
    return (date.today() - timedelta(days=days)).year


def _items(data: dict[str, Any]) -> list[dict[str, Any]]:
    try:
        sections = data["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"]["sectionListRenderer"]["contents"]
    except (KeyError, TypeError):
        return []
    out = []
    for s in sections:
        out += [i for i in (s.get("itemSectionRenderer") or {}).get("contents", []) if isinstance(i, dict)]
    return out


def _video(v: dict[str, Any], query: str) -> Link:
    snippets = " ".join(_text(s.get("snippetText")) for s in v.get("detailedMetadataSnippets") or [] if isinstance(s, dict))
    ago = _text(v.get("publishedTimeText"))
    views = _text(v.get("viewCountText"))
    extra: dict[str, Any] = {}
    if ago:
        extra["published"] = ago
    if any("VERIFIED" in str(b.get("metadataBadgeRenderer", {}).get("style", "")) for b in v.get("ownerBadges") or [] if isinstance(b, dict)):
        extra["verified_channel"] = True
    return Link(url=f"https://www.youtube.com/watch?v={v['videoId']}", title=_text(v.get("title")), source="youtube", kind="video",
                query=query, description=snippets, author=_text(v.get("ownerText")) or _text(v.get("longBylineText")),
                year=_year(ago), duration_min=_minutes(_text(v.get("lengthText"))),
                views=_int(views) if "view" in views.lower() else None, extra=extra)


def _playlist(lv: dict[str, Any], query: str) -> Link:
    meta = (lv.get("metadata") or {}).get("lockupMetadataViewModel") or {}
    rows = ((meta.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or []
    lines = [[_text(p.get("text")) for p in r.get("metadataParts") or [] if isinstance(p, dict)] for r in rows if isinstance(r, dict)]
    lines = [[t for t in parts if t] for parts in lines]
    lines = [parts for parts in lines if parts]
    author = lines[0][0] if lines else ""
    # the last row is the playlist's own description when it has one; rows in between list the first videos
    last = lines[-1][0] if len(lines) > 1 else ""
    description = "" if last == "View full playlist" or re.search(r"·\s*\d+:\d+", last) else last
    count = next((n for b in _find(lv.get("contentImage"), "thumbnailBadgeViewModel") if isinstance(b, dict)
                  for n in [_int(str(b.get("text", "")))] if n is not None), None)
    return Link(url=f"https://www.youtube.com/playlist?list={lv['contentId']}", title=_text(meta.get("title")), source="youtube",
                kind="playlist", query=query, description=description, author=author,
                extra={"videos": count} if count is not None else {})


def search(http: Http, query: str, kind: str = "video") -> list[Link] | None:
    """First page of results for `query`. Returns None when the page could not be read (so it is not mistaken for 'no results')."""
    params = {"search_query": query, "sp": FILTERS[kind], "hl": "en"}
    html = http.get_text(RESULTS_URL, params, headers=HEADERS)
    m = _DATA.search(html or "")
    if not m:
        http.forget(RESULTS_URL, params)   # a consent or error page: do not keep it in the cache
        return None
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        http.forget(RESULTS_URL, params)
        return None

    links: list[Link] = []
    for item in _items(data):
        if "videoRenderer" in item:
            if item["videoRenderer"].get("videoId"):
                links.append(_video(item["videoRenderer"], query))
        elif "lockupViewModel" in item:   # current layout for playlists
            lv = item["lockupViewModel"]
            if lv.get("contentType") == "LOCKUP_CONTENT_TYPE_PLAYLIST" and lv.get("contentId"):
                links.append(_playlist(lv, query))
        elif "playlistRenderer" in item:  # older layout
            p = item["playlistRenderer"]
            if p.get("playlistId"):
                links.append(Link(url=f"https://www.youtube.com/playlist?list={p['playlistId']}", title=_text(p.get("title")),
                                  source="youtube", kind="playlist", query=query, author=_text(p.get("longBylineText")),
                                  extra={"videos": n} if (n := _int(str(p.get("videoCount", "")))) is not None else {}))
    return links
