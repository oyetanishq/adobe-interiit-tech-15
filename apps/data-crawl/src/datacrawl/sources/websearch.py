"""General web discovery through DuckDuckGo (ddgs). Best effort: it is rate-limited and sometimes empty.
We only use it to find free books, notes and practice sites that the curated providers do not list."""
from __future__ import annotations

import re
import sys
from urllib.parse import urlparse

from ..fetch import Http
from . import Candidate, Link

BLOCKED_HOSTS = (
    "youtube.com", "youtu.be", "udemy.com", "coursera.org", "edx.org", "amazon.", "flipkart.", "udacity.com",
    "linkedin.com", "facebook.com", "twitter.com", "x.com", "instagram.com", "reddit.com", "quora.com",
    "medium.com", "pinterest.", "scribd.com", "chegg.com", "coursehero.com", "byjus.com", "simplilearn.com",
    "geeksforgeeks.org/courses", "scaler.com", "upgrad.com", "wikipedia.org",
)
QUERY_TEMPLATES = (
    "{skill} free online textbook open",
    "{skill} free practice problems site",
    "{skill} free course lecture notes university",
)


AGGREGATOR_TITLE = re.compile(r"\b\d+\s+(free|best|top)\b.*\b(books?|courses?|resources?|tutorials?|websites?|sites?)\b|\[pdf\]|read\s*&\s*download", re.I)


def is_aggregator(title: str, snippet: str = "") -> bool:
    """'31 Free Software Engineering Books [PDF]' is a list about resources, not a resource."""
    return bool(AGGREGATOR_TITLE.search(title or "")) or bool(AGGREGATOR_TITLE.search((snippet or "")[:160]))


def _ok(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    return url.startswith("http") and not any(b in host or b in url for b in BLOCKED_HOSTS)


def search(skill_name: str, max_per_query: int = 6) -> list[tuple[str, str, str]]:
    """Return (url, title, snippet) triples. Swallows every ddgs failure."""
    try:
        from ddgs import DDGS
    except ImportError:
        return []
    out: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for tpl in QUERY_TEMPLATES:
        q = tpl.format(skill=skill_name)
        try:
            results = DDGS().text(q, max_results=max_per_query, backend="auto")
        except Exception as e:  # noqa: BLE001
            print(f"    web search failed for {q!r}: {type(e).__name__}", file=sys.stderr)
            continue
        for r in results or []:
            url = (r.get("href") or "").strip()
            if is_aggregator(r.get("title", ""), r.get("body", "")):
                continue
            if url and _ok(url) and url not in seen:
                seen.add(url)
                out.append((url, r.get("title", ""), r.get("body", "")))
    return out


def to_candidate(http: Http, url: str, title: str, snippet: str, skill_id: str) -> Candidate | None:
    page = http.page_text(url, max_chars=2500)
    text = page[1] if page else snippet
    title = title or (page[0] if page else url)
    if not text:
        return None
    return Candidate(
        provider="web",
        url=url,
        title=title[:200],
        source_url=url,
        discovery="web:ddg",
        description=text[:1500],
        skill_hints=[skill_id],
    )


# ----------------------------------------------------------------------------- link curation (links.py)

class WebSearcher:
    """Free web search for link curation. Kept per result: url, title and the engine's own snippet. Pages are not opened.

    The engines behind ddgs refuse automated clients after a burst of requests, and a refusal does not look like
    an error: the answer just comes back empty, or with one or two results from the only engine still answering
    (a normal answer has seven or more). So an answer with fewer than `min_results` is treated as refused:
    it is retried once after `backoff` seconds, it is used for this run but never cached, and after
    `give_up_after` such answers in a row the searcher stops asking for the rest of the run. Good answers are
    cached on disk, and real requests are spaced `delay` seconds apart.
    """

    def __init__(self, cache, delay: float = 3.0, backoff: float = 30.0, give_up_after: int = 3, min_results: int = 3,
                 backend: str = "auto"):
        self.cache = cache
        self.delay = delay
        self.backoff = backoff
        self.give_up_after = give_up_after
        self.min_results = min_results
        self.backend = backend
        self.stopped = False
        self.requests = 0
        self.failed_queries = 0   # answers that stayed thin after the retry
        self._streak = 0
        self._last = 0.0
        self._client = None

    def _ask(self, query: str, max_results: int) -> list[dict]:
        import logging
        import time

        if self._client is None:
            from ddgs import DDGS

            logging.getLogger("ddgs").setLevel(logging.ERROR)
            self._client = DDGS()
        wait = self.delay - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self.requests += 1
        try:
            found = self._client.text(query, max_results=max_results, backend=self.backend) or []
        except Exception:  # noqa: BLE001 - ddgs raises its own errors for refusals, timeouts and empty answers alike
            found = []
        finally:
            self._last = time.monotonic()
        rows = [{"href": r.get("href") or "", "title": r.get("title") or "", "body": r.get("body") or ""} for r in found]
        return [r for r in rows if r["href"]]

    def search(self, query: str, max_results: int = 20) -> list[Link] | None:
        """Links for `query`. None when nothing came back; a thin answer is returned but counted in `failed_queries`."""
        import time

        from ..cache import DiskCache

        key = DiskCache.key("ddgs-text-v2", self.backend, query, str(max_results))   # v2: the snippet is stored too
        rows = self.cache.get_json("search", key)
        if rows is None:
            if self.stopped:
                return None
            rows = self._ask(query, max_results)
            if len(rows) < self.min_results:
                print(f"    web: {len(rows)} results for {query!r} (probably throttled), one retry in {self.backoff:.0f}s", file=sys.stderr, flush=True)
                time.sleep(self.backoff)
                again = self._ask(query, max_results)
                rows = again if len(again) > len(rows) else rows
            if len(rows) < self.min_results:
                self.failed_queries += 1
                self._streak += 1
                if self._streak >= self.give_up_after:
                    self.stopped = True
                    print(f"    web: {self._streak} searches in a row were refused; web search is off for the rest of this run", file=sys.stderr, flush=True)
                if not rows:
                    return None
            else:
                self._streak = 0
                self.cache.put_json("search", key, rows)
        return [Link(url=r["href"], title=r["title"], source="web", query=query, description=r.get("body", "")) for r in rows]
