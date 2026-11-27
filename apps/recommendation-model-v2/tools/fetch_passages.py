"""Fetch the Wikipedia articles named in seed/quiz/sources.json as plain text.

    uv run python tools/fetch_passages.py            # fetch what is missing
    uv run python tools/fetch_passages.py --refresh  # fetch everything again (this changes paragraph numbers)

Writes data/raw/wikipedia/<slug>.txt and manifest.json. The folder is a cache and is not in git:
the paragraphs that questions cite are copied into seed/quiz/passages.jsonl by `tools/quiz.py passages`.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from recmodel2.bank import sha256, slug  # noqa: E402

API = "https://en.wikipedia.org/w/api.php"
AGENT = "quiz-passage-fetcher/0.1"


def fetch(title: str) -> dict | None:
    query = urllib.parse.urlencode(
        {
            "action": "query",
            "prop": "extracts|revisions",
            "rvprop": "ids|timestamp",
            "explaintext": 1,
            "redirects": 1,
            "format": "json",
            "formatversion": 2,
            "titles": title,
        }
    )
    request = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": AGENT})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                page = json.load(response)["query"]["pages"][0]
            break
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == 5:
                raise
            wait = int(error.headers.get("Retry-After") or 0) or 10 * (attempt + 1)
            print(f"asked to slow down, waiting {wait} s")
            time.sleep(wait)
    if page.get("missing") or not page.get("extract"):
        return None
    return {"title": page["title"], "revid": page["revisions"][0]["revid"], "timestamp": page["revisions"][0]["timestamp"], "text": page["extract"]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()

    sources = json.loads((ROOT / "seed/quiz/sources.json").read_text())
    raw = ROOT / "data/raw/wikipedia"
    raw.mkdir(parents=True, exist_ok=True)
    manifest_path = raw / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    wanted: dict[str, list[str]] = {}
    for topic, titles in sources["topics"].items():
        for title in titles:
            wanted.setdefault(title, []).append(topic)

    def save() -> None:
        manifest_path.write_text(json.dumps(dict(sorted(manifest.items())), indent=2, ensure_ascii=False) + "\n")

    missing = []
    for title, topics in wanted.items():
        # a title may redirect, so an article is known by every title it was asked for under
        have = next((n for n, m in manifest.items() if title in m.get("requested", []) and (raw / f"{n}.txt").exists()), None)
        if have is not None and not args.refresh:
            manifest[have]["topics"] = sorted(set(manifest[have].get("topics", [])) | set(topics))
            continue
        page = fetch(title)
        time.sleep(1.5)
        if page is None:
            missing.append(title)
            print(f"missing: {title}")
            continue
        name = slug(page["title"])
        old = manifest.get(name, {})
        if old.get("revid") == page["revid"] and (raw / f"{name}.txt").exists():
            old["requested"] = sorted(set(old.get("requested", [])) | {title})
            old["topics"] = sorted(set(old.get("topics", [])) | set(topics))
            save()
            continue
        (raw / f"{name}.txt").write_text(page["text"])
        manifest[name] = {
            "title": page["title"],
            "requested": sorted(set(old.get("requested", [])) | {title}),
            "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(page["title"].replace(" ", "_")),
            "revid": page["revid"],
            "revision_time": page["timestamp"],
            "licence": sources["licence"],
            "sha256": sha256(page["text"]),
            "fetched_on": date.today().isoformat(),
            "topics": sorted(set(old.get("topics", [])) | set(topics)),
        }
        save()
        print(f"fetched: {page['title']} (revision {page['revid']}, {len(page['text'])} characters)")

    save()
    print(f"{len(manifest)} articles in {raw.relative_to(ROOT)}, {len(missing)} missing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
