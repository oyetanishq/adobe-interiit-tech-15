from __future__ import annotations

import json
import time
from typing import Any

import httpx
import trafilatura
from bs4 import BeautifulSoup

from .cache import DiskCache
from .config import Settings


class Http:
    """GET-only client with retries and a disk cache. Nothing here ever POSTs.
    Every fetch is remembered in `fetched` (url -> {sha256, fetched_at, content_type}) for provenance rows."""

    def __init__(self, settings: Settings, cache: DiskCache):
        self.s = settings
        self.cache = cache
        self.fetched: dict[str, dict[str, str]] = {}
        self.last_from_cache = False   # lets a caller pause only after a real network request
        self.client = httpx.Client(
            timeout=settings.http_timeout,
            follow_redirects=True,
            headers={"User-Agent": settings.user_agent, "Accept": "*/*"},
        )

    def get_bytes(self, url: str, params: dict[str, Any] | None = None, retries: int = 3,
                  headers: dict[str, str] | None = None) -> bytes | None:
        full = str(httpx.URL(url, params=params)) if params else url
        key = DiskCache.key("GET", full)
        hit = self.cache.get_bytes("http", key)
        self.last_from_cache = hit is not None
        if hit is not None:
            data, meta = hit
            self.fetched[full] = meta
            return data
        delay = 1.0
        for attempt in range(retries):
            try:
                r = self.client.get(full, headers=headers)
                if r.status_code == 200:
                    meta = self.cache.put_bytes("http", key, r.content, full)
                    meta["content_type"] = r.headers.get("content-type", "")
                    self.fetched[full] = meta
                    return r.content
                if r.status_code in (404, 410):
                    return None
                if r.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError("retryable", request=r.request, response=r)
                return None
            except (httpx.HTTPError, httpx.TimeoutException):
                if attempt == retries - 1:
                    return None
                time.sleep(delay)
                delay *= 2
        return None

    def meta(self, url: str, params: dict[str, Any] | None = None) -> dict[str, str]:
        full = str(httpx.URL(url, params=params)) if params else url
        return self.fetched.get(full, {})

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any | None:
        raw = self.get_bytes(url, params)
        if raw is None:
            return None
        try:
            return json.loads(raw.decode("utf-8", "ignore"))
        except json.JSONDecodeError:
            return None

    def get_text(self, url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> str | None:
        raw = self.get_bytes(url, params, headers=headers)
        return raw.decode("utf-8", "ignore") if raw is not None else None

    def forget(self, url: str, params: dict[str, Any] | None = None) -> None:
        """Drop a cached response so the next run fetches it again."""
        full = str(httpx.URL(url, params=params)) if params else url
        self.cache.drop_bytes("http", DiskCache.key("GET", full))

    def page_text(self, url: str, max_chars: int = 4000) -> tuple[str, str] | None:
        """Return (title, main text) for an HTML page, trimmed. Used only to let the LLM classify a page;
        the text itself is never stored (report §4.2: descriptions, never content)."""
        html = self.get_text(url)
        if not html:
            return None
        soup = BeautifulSoup(html, "html.parser")
        title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
        text = trafilatura.extract(html, include_comments=False, include_tables=False) or ""
        if not text:
            text = soup.get_text(" ", strip=True)
        return title, text[:max_chars]


def html_to_lines(html: str) -> list[str]:
    """Flatten an HTML fragment (OCW calendar / lecture-notes tables) into one line per row."""
    soup = BeautifulSoup(html, "html.parser")
    lines: list[str] = []
    for tr in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        cells = [c for c in cells if c]
        if cells:
            lines.append(" | ".join(cells))
    if not lines:
        for el in soup.find_all(["li", "p", "h2", "h3", "h4"]):
            t = el.get_text(" ", strip=True)
            if t:
                lines.append(t)
    return lines
