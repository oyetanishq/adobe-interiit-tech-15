"""List topics in different domains that look like the same skill (docs/roadmap/shared-skills.md, section 4).

Reads every domain folder in data/knowledge_base/domains (except `core`) and compares each topic with every topic of
the *other* domains. A pair is scored on three things:

- text: TF-IDF cosine similarity of the topic's name, description and module titles;
- resources: the share of resource URLs (and, more weakly, course names) the two topics have in common;
- name: whether the topic names share a "head word" such as sql, python or statistics.

The script is deterministic (the same files give the same list) and makes no network calls. It only *suggests*
pairs: a person decides which become merge, split or related links in scripts/shared_topics/shared_topics.json.

    uv run python scripts/find_shared_topics.py                 # top pairs to stdout
    uv run python scripts/find_shared_topics.py --csv out.csv   # every pair over --min, as CSV
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOMAINS = ROOT / "data" / "knowledge_base" / "domains"

STOP = set(
    """a an and are as at be by for from in into is it its of on or that the this to with using use via vs
    basic basics introduction intro fundamentals part course lecture chapter unit week module notes
    i ii iii iv v 1 2 3 4 5 6 7 8 9 10 more advanced""".split()
)


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z0-9+#]*", text.lower()) if w not in STOP and len(w) > 1]


def rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load() -> dict[str, dict]:
    """topic_id -> {domain, name, text, urls, courses}."""
    out: dict[str, dict] = {}
    for folder in sorted(p for p in DOMAINS.iterdir() if (p / "domain.json").exists()):
        meta = json.loads((folder / "domain.json").read_text())
        if meta.get("shared"):
            continue
        domain = meta["domain"]
        titles: dict[str, list[str]] = defaultdict(list)
        for m in rows(folder / "modules.csv"):
            titles[m["topic_id"]].append(m["title"])
        urls: dict[str, set[str]] = defaultdict(set)
        courses: dict[str, set[str]] = defaultdict(set)
        for r in rows(folder / "resources.csv"):
            if r.get("url"):
                urls[r["topic_id"]].add(r["url"].split("#")[0].rstrip("/"))
            courses[r["topic_id"]].add(r["name"].strip().lower())
        for t in rows(folder / "topics.csv"):
            tid = t["topic_id"]
            out[tid] = {
                "domain": domain,
                "name": t["name"],
                # the name counts three times: it says what the topic is; module titles say how it is taught
                "text": " ".join([t["name"]] * 3 + [t.get("description", "")] + titles[tid]),
                "urls": urls[tid],
                "courses": courses[tid],
            }
    return out


def tfidf(docs: dict[str, list[str]]) -> dict[str, dict[str, float]]:
    df = Counter(w for ws in docs.values() for w in set(ws))
    n = len(docs)
    vecs = {}
    for key, ws in docs.items():
        tf = Counter(ws)
        v = {w: (1 + math.log(c)) * math.log((1 + n) / (1 + df[w])) for w, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs[key] = {w: x / norm for w, x in v.items()}
    return vecs


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(w, 0.0) for w, x in a.items())


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def pairs(topics: dict[str, dict], min_score: float) -> list[dict]:
    vecs = tfidf({tid: words(t["text"]) for tid, t in topics.items()})
    heads = {tid: set(words(t["name"])) for tid, t in topics.items()}
    ids = sorted(topics)
    out = []
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            if topics[a]["domain"] == topics[b]["domain"]:
                continue
            text = cosine(vecs[a], vecs[b])
            urls = jaccard(topics[a]["urls"], topics[b]["urls"])
            courses = jaccard(topics[a]["courses"], topics[b]["courses"])
            name = 1.0 if heads[a] & heads[b] else 0.0
            score = round(0.6 * text + 0.25 * max(urls, 0.5 * courses) + 0.15 * name, 4)
            if score >= min_score:
                out.append(
                    {
                        "score": score,
                        "text": round(text, 3),
                        "shared_urls": len(topics[a]["urls"] & topics[b]["urls"]),
                        "shared_courses": len(topics[a]["courses"] & topics[b]["courses"]),
                        "topic_a": a,
                        "name_a": topics[a]["name"],
                        "topic_b": b,
                        "name_b": topics[b]["name"],
                    }
                )
    out.sort(key=lambda p: (-p["score"], p["topic_a"], p["topic_b"]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--min", type=float, default=0.2, help="lowest score to list (default 0.2)")
    ap.add_argument("--top", type=int, default=40, help="pairs to print when not writing CSV")
    ap.add_argument("--csv", type=Path, help="write every pair over --min to this file")
    args = ap.parse_args()
    found = pairs(load(), args.min)
    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(found[0]) if found else ["score"])
            w.writeheader()
            w.writerows(found)
        print(f"{len(found)} pairs written to {args.csv}")
        return
    for p in found[: args.top]:
        print(f"{p['score']:.3f}  urls={p['shared_urls']:<2} {p['topic_a']:<60} {p['topic_b']}")


if __name__ == "__main__":
    main()
