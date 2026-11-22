"""Link curation: up to N unique links for every unique skill in new-goals.json.

No model is involved and nothing is scored. Each source is asked for the skill by name, the answers are
de-duplicated and taken in turn (one from each source, round and round) until N links are collected, so the
order inside a source is the source's own ranking.

Each link keeps the metadata its source returned with it (snippet, author or channel, year, length, views,
rating) plus two facts from the crawl itself: its position in the source's list and how many result lists
returned it. These are stored as found, for a later re-ranking step; pages themselves are never opened.

  taxonomy/new-goals.json   goals -> variants -> skills (ids)
  taxonomy/new-skills.csv   skill_id, name (the phrase that is searched), crawl (yes/no)
  out/links/skill_links.csv one row per skill and link, with its metadata
  out/links/skills.csv      one row per skill: what was asked for and what was found
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .cache import DiskCache
from .config import Settings
from .fetch import Http
from .sources import Link, nptel, open_apis, youtube
from .sources.websearch import WebSearcher

DEFAULT_PER_SKILL = 50
SOURCES = ("web", "youtube", "mit", "nptel", "wikipedia", "books")
LINK_FIELDS = ["skill_id", "rank", "url", "title", "kind", "domain", "source", "query", "source_rank", "hits", "description",
               "author", "year", "duration_min", "views", "rating", "rating_count", "extra", "fetched_on"]
_META = ("description", "author", "year", "duration_min", "views", "rating", "rating_count")
SKILL_FIELDS = ["skill_id", "name", "goals", "variants", "requested", "links", *SOURCES, "note", "fetched_on"]

# Asked in this order. The first `--web-queries` are always asked; the rest only while a skill is still short of N.
WEB_TEMPLATES = ("{q} tutorial", "{q} explained", "{q} course", "{q} lecture notes", "{q} guide", "{q} practice questions",
                 "{q} book", "learn {q}")
YOUTUBE_EXTRA = ("{q} full course", "{q} lecture")

# A domain here is refused together with its subdomains.
BLOCKED_DOMAINS = (
    # social networks, forums and messaging
    "instagram.com", "facebook.com", "fb.com", "fb.watch", "twitter.com", "x.com", "reddit.com", "redd.it", "quora.com",
    "linkedin.com", "pinterest.com", "pinterest.co.uk", "tiktok.com", "threads.net", "threads.com", "snapchat.com", "t.me",
    "telegram.org", "telegram.me", "discord.com", "discord.gg", "whatsapp.com", "tumblr.com", "vk.com",
    # shops
    "flipkart.com", "ebay.com", "aliexpress.com", "etsy.com",
    # paywalled document and homework sites
    "scribd.com", "chegg.com", "coursehero.com", "studocu.com",
    # search engines: their result pages, ads and redirect links are not resources
    "bing.com", "duckduckgo.com", "startpage.com", "mojeek.com",
)
# Refused only as this exact host, because useful sites live on other subdomains (aws.amazon.com, developers.google.com).
BLOCKED_HOSTS = (
    "amazon.com", "amazon.in", "amazon.co.uk", "amazon.ca", "amazon.de", "amazon.com.au", "google.com", "google.co.in",
    "yahoo.com", "search.yahoo.com", "r.search.yahoo.com", "yandex.com", "search.brave.com",
)
COURSE_DOMAINS = ("nptel.ac.in", "swayam.gov.in", "ocw.mit.edu", "mitxonline.mit.edu", "coursera.org", "edx.org", "udemy.com",
                  "udacity.com", "khanacademy.org", "futurelearn.com", "classcentral.com")
_TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|msclkid|mc_cid|mc_eid|igshid|spm|si|feature|ref|ref_src)$", re.I)


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


# ----------------------------------------------------------------------------- urls

def _bare_host(host: str) -> str:
    host = host.lower().split(":")[0]
    for prefix in ("www.", "m.", "mobile."):
        host = host.removeprefix(prefix)
    return host


def clean_url(url: str) -> str | None:
    """Drop fragments and tracking parameters and bring YouTube links to one form. None if it is not a web link."""
    p = urlsplit((url or "").strip())
    if p.scheme not in ("http", "https") or not p.netloc:
        return None
    host = _bare_host(p.netloc)
    query = dict(parse_qsl(p.query))
    if host == "youtu.be" and p.path.strip("/"):
        return "https://www.youtube.com/watch?v=" + p.path.strip("/")
    if host in ("youtube.com", "music.youtube.com"):
        if p.path == "/watch" and query.get("v"):
            return "https://www.youtube.com/watch?v=" + query["v"]
        if p.path == "/playlist" and query.get("list"):
            return "https://www.youtube.com/playlist?list=" + query["list"]
    kept = urlencode([(k, v) for k, v in parse_qsl(p.query) if not _TRACKING.match(k)])
    return urlunsplit((p.scheme, p.netloc.lower(), p.path or "/", kept, ""))


def url_key(url: str) -> tuple[str, str, str]:
    """Two urls with the same key are the same page (http/https, www and a trailing slash do not matter)."""
    p = urlsplit(url)
    return _bare_host(p.netloc), p.path.rstrip("/"), p.query


def is_blocked(url: str) -> bool:
    host = _bare_host(urlsplit(url).netloc)
    return host in BLOCKED_HOSTS or any(host == d or host.endswith("." + d) for d in BLOCKED_DOMAINS)


def kind_of(url: str) -> str:
    p = urlsplit(url)
    host = _bare_host(p.netloc)
    if host in ("youtube.com", "youtu.be", "vimeo.com"):
        return "playlist" if p.path == "/playlist" else "video"
    if p.path.lower().endswith(".pdf"):
        return "pdf"
    if host in ("github.com", "gitlab.com"):
        return "repo"
    if host.endswith("wikipedia.org"):
        return "reference"
    if any(host == d or host.endswith("." + d) for d in COURSE_DOMAINS):
        return "course"
    return "article"


# ----------------------------------------------------------------------------- skills

def load_scope(goals_path: Path, skills_path: Path) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """Unique skill ids in first-seen order, and per skill: name, crawl flag, the goals and variants that use it."""
    data = json.loads(goals_path.read_text("utf-8"))
    info: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for g in data["goals"]:
        for v in g["variants"]:
            for sid in v["skills"]:
                if sid not in info:
                    order.append(sid)
                    info[sid] = {"name": sid.replace("_", " ").capitalize(), "crawl": True, "goals": [], "variants": []}
                if g["goal_id"] not in info[sid]["goals"]:
                    info[sid]["goals"].append(g["goal_id"])
                info[sid]["variants"].append(v["variant_id"])
    if skills_path.exists():
        with skills_path.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f, skipinitialspace=True):
                sid = (r.get("skill_id") or "").strip()
                if sid in info:
                    info[sid]["name"] = (r.get("name") or "").strip() or info[sid]["name"]
                    info[sid]["crawl"] = (r.get("crawl") or "yes").strip().lower() not in ("no", "false", "0")
    return order, info


def select(order: list[str], info: dict[str, dict[str, Any]], goals: list[str], variants: list[str], skills: list[str]) -> list[str]:
    known_goals = {g for i in info.values() for g in i["goals"]}
    known_variants = {v for i in info.values() for v in i["variants"]}
    for label, asked, known in (("goal", goals, known_goals), ("variant", variants, known_variants), ("skill", skills, set(info))):
        bad = [a for a in asked if a not in known]
        if bad:
            raise SystemExit(f"unknown {label}: {', '.join(bad)}")
    if not (goals or variants or skills):
        return list(order)
    return [s for s in order if s in skills or set(info[s]["goals"]) & set(goals) or set(info[s]["variants"]) & set(variants)]


def _plain(text: str) -> str:
    """Lower-case words only, with British endings folded to American so 'modelling' meets 'modeling'."""
    t = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    t = re.sub(r"isation\b", "ization", t)
    t = re.sub(r"is(e|ed|ing)\b", r"iz\1", t)
    return re.sub(r"ell(ing|ed)\b", r"el\1", t)


def core(name: str) -> str:
    """The name without its bracketed hint: 'Photolithography (semiconductor)' -> 'Photolithography'."""
    return re.sub(r"\s*\([^)]*\)", "", name).strip() or name


def phrase(name: str) -> str:
    """The name as one search phrase, brackets removed but their words kept."""
    return re.sub(r"\s+", " ", re.sub(r"[()]", " ", name)).strip()


# ----------------------------------------------------------------------------- crawler

class LinkCrawler:
    def __init__(self, goals_path: Path, skills_path: Path, out_dir: Path, per_skill: int = DEFAULT_PER_SKILL,
                 sources: tuple[str, ...] = SOURCES, web_queries: int = 3, delay: float = 3.0, refresh: bool = False):
        self.order, self.info = load_scope(goals_path, skills_path)
        self.out = out_dir / "links"
        self.per_skill = per_skill
        self.sources = sources
        self.web_queries = max(0, min(web_queries, len(WEB_TEMPLATES)))
        self.settings = Settings()
        self.cache = DiskCache(self.settings.cache_dir, enabled=not refresh)
        self.http = Http(self.settings, self.cache)
        self.web = WebSearcher(self.cache, delay=delay, backend=os.getenv("DATACRAWL_SEARCH_BACKEND", "auto"))
        self._nptel: list[tuple[str, dict[str, Any]]] | None = None   # (plain title, course fields)

    # ------------------------------------------------------------------ sources
    def _pause(self) -> None:
        if not self.http.last_from_cache:
            time.sleep(0.5)

    def _nptel_links(self, name: str) -> list[Link] | None:
        """Courses whose title holds the skill name as a phrase, then those that hold all of its words."""
        if self._nptel is None:
            courses, disciplines = nptel.load_catalogue(self.http)
            self._nptel = []
            for c in courses:
                title = nptel.clean_title(c.get("title", ""))
                professors = "; ".join(p.strip() for p in re.split(r"[\r\n;]+", c.get("professor") or "") if p.strip())
                self._nptel.append((_plain(title), {
                    "url": nptel.COURSE_URL.format(id=c["id"]), "title": title,
                    "author": ", ".join(x for x in (professors, c.get("instituteName") or "") if x),
                    "extra": {k: v for k, v in {
                        "institute": c.get("instituteName"), "discipline": disciplines.get(str(c.get("disciplineId"))),
                        "content": c.get("contentType"), "noc": str(c.get("noccourse")).lower() == "true",
                    }.items() if v not in (None, "")},
                }))
            if not self._nptel:
                log("    nptel: catalogue unavailable")
        if not self._nptel:
            return None
        want = _plain(core(name))
        words = [w for w in want.split() if len(w) > 2 and w not in ("and", "for", "the", "with")]
        # a word matches with or without a plural s: "system" meets "systems"
        patterns = [re.compile(rf"\b{re.escape(w[:-1] if w.endswith('s') and not w.endswith('ss') else w)}s?\b") for w in words]
        exact, loose = [], []
        for plain, c in self._nptel:
            if f" {want} " in f" {plain} ":
                match = "title holds the phrase"
            elif patterns and all(p.search(plain) for p in patterns):
                match = "title holds every word"
            else:
                continue
            link = Link(url=c["url"], title=c["title"], source="nptel", kind="course", query=core(name), author=c["author"],
                        extra={**c["extra"], "match": match})
            (exact if match.endswith("phrase") else loose).append(link)
        return exact + loose

    def _buckets(self, name: str) -> tuple[list[tuple[str, Callable[[], list[Link] | None]]], list[tuple[str, Callable[[], list[Link] | None]]]]:
        """(always asked, asked only while short of N), each as (source, call). Order here is the order links are taken in."""
        q, c, n = phrase(name), core(name), self.per_skill
        web = [("web", (lambda t=t: self.web.search(t.format(q=q)))) for t in WEB_TEMPLATES]
        fixed = {
            "youtube": lambda: youtube.search(self.http, q, "video"),
            "mit": lambda: open_apis.mit_learn(self.http, q, n),
            "youtube_playlists": lambda: youtube.search(self.http, q, "playlist"),
            "nptel": lambda: self._nptel_links(name),
            "wikipedia": lambda: open_apis.wikipedia(self.http, q),
            "books": lambda: open_apis.open_library(self.http, c, min(n, 20)),
        }
        base_web, more_web = web[: self.web_queries], web[self.web_queries:]
        layout = ["web", "youtube", "mit", "web", "youtube_playlists", "nptel", "web", "wikipedia", "books"]
        base: list[tuple[str, Callable[[], list[Link] | None]]] = []
        for slot in layout:
            if slot == "web":
                if base_web:
                    base.append(base_web.pop(0))
            else:
                base.append((slot.split("_")[0], fixed[slot]))
        base += base_web   # --web-queries above three
        extra = more_web + [("youtube", (lambda t=t: youtube.search(self.http, t.format(q=q), "video"))) for t in YOUTUBE_EXTRA]
        keep = lambda items: [(s, f) for s, f in items if s in self.sources]  # noqa: E731
        return keep(base), keep(extra)

    # ------------------------------------------------------------------ one skill
    def collect(self, skill_id: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        name = self.info[skill_id]["name"]
        base, extra = self._buckets(name)
        results: list[list[Link]] = []
        failed: list[str] = []
        seen: dict[tuple[str, str, str], Link] = {}
        web_refused_before = self.web.failed_queries

        def run(source: str, call: Callable[[], list[Link] | None]) -> None:
            self.http.last_from_cache = True   # stays true unless this call really goes to the network
            try:
                found = call()
            except Exception as e:  # noqa: BLE001 - one broken source must not end the run
                log(f"    {source}: {type(e).__name__}: {str(e)[:120]}")
                found = None
            if source != "web":
                self._pause()
            if found is None:
                if source not in failed:
                    failed.append(source)
                return
            bucket: list[Link] = []
            in_this_list: set[tuple[str, str, str]] = set()
            for position, link in enumerate(found, start=1):
                url = clean_url(link.url)
                if not url or is_blocked(url):
                    continue
                key = url_key(url)
                if key in in_this_list:
                    continue
                in_this_list.add(key)
                if key in seen:
                    _merge(seen[key], link)   # found again: count it and keep any metadata the first find lacked
                    continue
                link.url, link.source_rank = url, position
                seen[key] = link
                bucket.append(link)
            results.append(bucket)

        for source, call in base:
            run(source, call)
        for source, call in extra:
            if len(seen) >= self.per_skill:
                break
            run(source, call)
        if self.web.failed_queries > web_refused_before and "web" not in failed:
            failed.append("web")   # a refused search can still return a result or two: the skill's web links are incomplete

        # one link from each answer in turn, so no single source fills the list
        picked: list[Link] = []
        depth = 0
        while len(picked) < self.per_skill and any(depth < len(b) for b in results):
            for b in results:
                if depth < len(b) and len(picked) < self.per_skill:
                    picked.append(b[depth])
            depth += 1

        today = date.today().isoformat()
        rows = [_row(skill_id, i, l, today) for i, l in enumerate(picked, start=1)]
        notes = []
        if failed:
            notes.append("failed: " + ", ".join(failed))
        if len(rows) < self.per_skill:
            notes.append(f"only {len(seen)} unique links found")
        summary = self._summary(skill_id, rows, "; ".join(notes), today)
        return rows, summary

    def _summary(self, skill_id: str, rows: list[dict[str, Any]], note: str, today: str) -> dict[str, Any]:
        i = self.info[skill_id]
        return {"skill_id": skill_id, "name": i["name"], "goals": ";".join(i["goals"]), "variants": len(i["variants"]),
                "requested": self.per_skill, "links": len(rows), **{s: sum(r["source"] == s for r in rows) for s in SOURCES},
                "note": note, "fetched_on": today}

    # ------------------------------------------------------------------ run
    def run(self, skill_ids: list[str]) -> dict[str, Any]:
        self.out.mkdir(parents=True, exist_ok=True)
        links_path, skills_path = self.out / "skill_links.csv", self.out / "skills.csv"
        links: dict[str, list[dict[str, Any]]] = {}
        for r in _read(links_path):
            links.setdefault(r["skill_id"], []).append(r)
        summaries = {r["skill_id"]: r for r in _read(skills_path)}
        stale = sorted(s for s in links if s not in self.info)
        if stale:   # only skills in the goals file are written back, so say what is being left out
            log(f"!! {sum(len(links[s]) for s in stale)} existing rows belong to skill ids that are not in the goals file "
                f"and will not be kept: {', '.join(repr(s) for s in stale[:5])}")
            for s in stale:
                del links[s]

        todo = [s for s in skill_ids if self.info[s]["crawl"]]
        skipped = [s for s in skill_ids if not self.info[s]["crawl"]]
        for s in skipped:
            links.pop(s, None)
            summaries[s] = self._summary(s, [], "not crawled: depends on the student's own choice", date.today().isoformat())
        log(f"skills: {len(todo)} to crawl" + (f", {len(skipped)} skipped ({', '.join(skipped)})" if skipped else "")
            + f"  per skill: {self.per_skill}  sources: {', '.join(self.sources)}")

        short, with_failures = [], []
        for n, sid in enumerate(todo, start=1):
            rows, summary = self.collect(sid)
            links[sid], summaries[sid] = rows, summary
            by = ", ".join(f"{s} {summary[s]}" for s in SOURCES if summary[s])
            log(f"[{n}/{len(todo)}] {sid:<38} {len(rows):>4} links  ({by})" + (f"  !! {summary['note']}" if summary["note"] else ""))
            if len(rows) < self.per_skill:
                short.append(sid)
            if summary["note"].startswith("failed"):
                with_failures.append(sid)
            # written after every skill: a stopped run loses nothing, and the cache makes the next run skip what is done
            _write(links_path, [r for s in self.order if s in links for r in links[s]], LINK_FIELDS)
            _write(skills_path, [summaries[s] for s in self.order if s in summaries], SKILL_FIELDS)
        if not todo:
            _write(skills_path, [summaries[s] for s in self.order if s in summaries], SKILL_FIELDS)

        return {"crawled": len(todo), "skipped": skipped, "links_this_run": sum(len(links[s]) for s in todo),
                "links_on_disk": sum(len(v) for v in links.values()), "skills_on_disk": len(links), "short": short,
                "with_failures": with_failures, "web_requests": self.web.requests, "web_failed_queries": self.web.failed_queries,
                "web_stopped": self.web.stopped, "links_path": str(links_path), "skills_path": str(skills_path)}


# ----------------------------------------------------------------------------- rows

def _merge(kept: Link, again: Link) -> None:
    """The same page came back from another search. Count it, and fill fields the first find left empty
    (a video first met in a web search gets its views and length when YouTube returns it too)."""
    kept.hits += 1
    for name in _META:
        if getattr(kept, name) in (None, "") and getattr(again, name) not in (None, ""):
            setattr(kept, name, getattr(again, name))
    kept.title = kept.title or again.title
    kept.kind = kept.kind or again.kind
    for k, v in again.extra.items():
        kept.extra.setdefault(k, v)
    if again.source != kept.source:
        also = kept.extra.setdefault("also_found_by", [])
        if again.source not in also:
            also.append(again.source)


def _one_line(text: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _row(skill_id: str, rank: int, l: Link, today: str) -> dict[str, Any]:
    blank = lambda v: "" if v is None else v  # noqa: E731 - keeps a real 0
    return {
        "skill_id": skill_id, "rank": rank, "url": l.url, "title": _one_line(l.title, 200), "kind": l.kind or kind_of(l.url),
        "domain": _bare_host(urlsplit(l.url).netloc), "source": l.source, "query": l.query, "source_rank": l.source_rank,
        "hits": l.hits, "description": _one_line(l.description, 500), "author": _one_line(l.author, 200), "year": blank(l.year),
        "duration_min": blank(l.duration_min), "views": blank(l.views), "rating": blank(l.rating),
        "rating_count": blank(l.rating_count),
        "extra": json.dumps(l.extra, ensure_ascii=False, sort_keys=True) if l.extra else "", "fetched_on": today,
    }


# ----------------------------------------------------------------------------- csv

def _read(path: Path) -> list[dict[str, str]]:
    """Tolerant of a file that an editor has re-saved: a byte-order mark, or cells padded to line the columns up.
    Without this a padded 'dsa   ' would not match 'dsa' and the skill's rows would be lost on the next write."""
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return [{k.strip(): (v or "").strip() for k, v in r.items() if isinstance(k, str)}
                for r in csv.DictReader(f, skipinitialspace=True)]


def _write(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)
