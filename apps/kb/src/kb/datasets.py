"""Step 2 for the job datasets: count how often each skill is asked for in a variant.

A dataset is a table, so code reads it and no model is involved. Postings are chosen and
assigned to variants by the title rules in taxonomy/dataset-rules.json, and tags are mapped to
skills by taxonomy/aliases.csv. Only counts are kept, never posting text.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import urllib.request
import zipfile
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Iterator

from .evidence import Evidence
from .normalise import Matcher

RULES_FILE = "dataset-rules.json"
USER_AGENT = "kb-dataset-fetch/0.1"
MIN_COUNT = 3  # a skill counted in fewer postings of a variant than this is not written as evidence
TOP_TAGS = 6  # how many tags are named in a record's locator


@dataclass
class Posting:
    key: str
    title: str
    tags: frozenset[str]
    experience: int | None = None  # the lowest number of years asked for, where the dataset says
    country: str | None = None


def load_rules(folder: Path) -> dict:
    return json.loads((folder / RULES_FILE).read_text())


def words(text: str) -> str:
    """Lower case, with everything except letters, digits, + and # turned into spaces."""
    return " ".join(re.sub(r"[^a-z0-9+#]+", " ", text.lower()).split())


def has_any(title: str, phrases: list[str]) -> bool:
    """True when the title holds one of the phrases as whole words. `title` is already through words()."""
    padded = f" {title} "
    return any(f" {words(p)} " in padded for p in phrases)


def rules_problems(rules: dict, inputs) -> list[str]:
    """What is wrong with dataset-rules.json, checked against goals.json and the registry."""
    out = []
    owner = {v.variant_id: v.goal_id for v in inputs.variants}
    for source_id, config in rules.get("datasets", {}).items():
        where = f"{RULES_FILE}: {source_id}"
        if source_id not in inputs.sources:
            out.append(f"{where} is not a source in the registry")
        if config.get("format") not in READERS:
            out.append(f"{where} has the format {config.get('format')}, which no reader parses")
        if config.get("goal") not in inputs.goal_ids:
            out.append(f"{where} names the goal {config.get('goal')}, which is not in goals.json")
        for variant_id in config.get("variants", {}):
            if owner.get(variant_id) != config.get("goal"):
                out.append(f"{where} lists {variant_id}, which is not a variant of {config.get('goal')}")
    return out


# ---- readers, one per file format ----


def read_naukri_jsonl(path: Path) -> Iterator[Posting]:
    seen: set[str] = set()
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            key = str(row.get("jobId") or "")
            if not key or key in seen:
                continue
            seen.add(key)
            years = re.match(r"\s*(\d+)", str(row.get("experience") or ""))
            tags = frozenset(t.strip().lower() for t in str(row.get("tagsAndSkills") or "").split(",") if t.strip())
            yield Posting(key, words(str(row.get("title") or "")), tags, int(years.group(1)) if years else None, "in")


def read_linkedin_skills_zip(path: Path) -> Iterator[Posting]:
    """job_skills.csv has only a job link and a skill list, so the title and country come from the link."""
    csv.field_size_limit(10**9)
    seen: set[str] = set()
    with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace"))
        next(reader, None)
        for row in reader:
            if len(row) < 2 or row[0] in seen:
                continue
            link = re.match(r"https?://([a-z]+)\.linkedin\.com/jobs/view/(.+)-at-", row[0])
            if not link:
                continue
            seen.add(row[0])
            tags = frozenset(t.strip().lower() for t in row[1].split(",") if t.strip())
            yield Posting(row[0], words(link.group(2)), tags, None, "us" if link.group(1) == "www" else link.group(1))


def read_it_roles_csv(path: Path) -> Iterator[Posting]:
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            title = str(row.get("Job Title") or "")
            tags = frozenset(t.strip().lower() for t in str(row.get("Skills") or "").split(",") if t.strip())
            if title and tags:
                yield Posting(title, words(title), tags)


READERS = {"naukri_jsonl": read_naukri_jsonl, "linkedin_skills_zip": read_linkedin_skills_zip, "it_roles_csv": read_it_roles_csv}


# ---- fetching ----


def fetch(rules: dict, raw: Path, manifest_path: Path, today: str | None = None) -> list[dict]:
    """Download each dataset file that is not on disk yet, and record every file in the manifest
    with its link, size, hash and date. A file that is already there is not downloaded again."""
    known = {m["file"]: m for m in (json.loads(manifest_path.read_text()) if manifest_path.exists() else [])}
    out = []
    for source_id, config in rules["datasets"].items():
        target = raw / source_id / config["file"]
        relative = f"{source_id}/{config['file']}"
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            request = urllib.request.Request(config["url"], headers={"User-Agent": USER_AGENT})
            partial = target.with_suffix(target.suffix + ".part")
            with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as f:
                while chunk := response.read(1 << 20):
                    f.write(chunk)
            partial.rename(target)
            fetched_at = today or date.today().isoformat()
        else:
            fetched_at = known.get(relative, {}).get("fetched_at") or date.fromtimestamp(target.stat().st_mtime).isoformat()
        digest = hashlib.sha256()
        with target.open("rb") as f:
            while chunk := f.read(1 << 20):
                digest.update(chunk)
        out.append({"source_id": source_id, "file": relative, "url": config["url"], "bytes": target.stat().st_size, "sha256": digest.hexdigest(), "fetched_at": fetched_at})
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(out, indent="\t") + "\n")
    return out


# ---- counting ----


def in_pool(p: Posting, config: dict) -> bool:
    """The postings a dataset contributes: the right kind of title, not a look-alike, not senior."""
    if config.get("include") and not has_any(p.title, config["include"]):
        return False
    if has_any(p.title, config.get("exclude", [])) or has_any(p.title, config.get("senior", [])):
        return False
    limit = config.get("max_experience")
    return limit is None or (p.experience is not None and p.experience <= limit)


def in_variant(p: Posting, rule: dict) -> bool:
    limit = rule.get("max_experience")
    if limit is not None and (p.experience is None or p.experience > limit):
        return False
    return bool(rule.get("all")) or has_any(p.title, rule.get("title", []))


def count_dataset(source_id: str, config: dict, path: Path, matcher: Matcher, min_postings: int) -> tuple[list[Evidence], dict]:
    """Evidence records for one dataset, and a report of what was counted and what was left out."""
    goal_id, counted = config["goal"], config.get("counted", True)
    postings = {v: 0 for v in config["variants"]}
    skill_counts: dict[str, Counter] = {v: Counter() for v in config["variants"]}
    tag_counts: dict[tuple[str, str], Counter] = {}  # (variant, skill) -> the tags that stood for it
    mentions = Counter()  # mapped, ignored, unmatched
    unmatched, countries = Counter(), Counter()
    read = pool = 0
    for p in READERS[config["format"]](path):
        read += 1
        if not in_pool(p, config):
            continue
        pool += 1
        countries[p.country or "unknown"] += 1
        skills: dict[str, list[str]] = {}
        for tag in p.tags:
            found = matcher.match(goal_id, tag)
            if found is None:
                mentions["unmatched"] += 1
                unmatched[tag] += 1
            elif not found:
                mentions["ignored"] += 1
            else:
                mentions["mapped"] += 1
                for skill_id in found:
                    skills.setdefault(skill_id, []).append(tag)
        for variant_id, rule in config["variants"].items():
            if not in_variant(p, rule):
                continue
            postings[variant_id] += 1
            for skill_id, tags in skills.items():
                skill_counts[variant_id][skill_id] += 1
                tag_counts.setdefault((variant_id, skill_id), Counter()).update(tags)

    evidence: list[Evidence] = []
    file_name = path.name
    for variant_id, total in postings.items():
        if total < (min_postings if counted else 1):
            continue
        for skill_id, count in sorted(skill_counts[variant_id].items()):
            if counted and count < MIN_COUNT:
                continue
            top = tag_counts[(variant_id, skill_id)].most_common(TOP_TAGS)
            evidence.append(
                Evidence(
                    evidence_id=f"{source_id}:{variant_id}:{skill_id}",
                    source_id=source_id,
                    goal_id=goal_id,
                    skill_id=skill_id,
                    stance="mentions",  # a tag does not say whether the skill is required or preferred
                    variants=(variant_id,),
                    count=count if counted else None,
                    total=total if counted else None,
                    document_id=file_name,
                    locator="tags: " + ", ".join(f"{tag} ({n})" for tag, n in top),
                    phrase=top[0][0],
                    verified=True,  # a row counted by code from the table
                )
            )
    all_mentions = sum(mentions.values()) or 1
    report = {
        "source_id": source_id,
        "goal_id": goal_id,
        "postings_read": read,
        "postings_in_pool": pool,
        "countries": dict(countries.most_common(6)),
        "variants": {v: {"postings": n, "used": n >= (min_postings if counted else 1), "skills": sum(1 for e in evidence if e.variants == (v,))} for v, n in postings.items()},
        "tag_mentions": {k: {"count": mentions[k], "share": round(100 * mentions[k] / all_mentions, 1)} for k in ("mapped", "ignored", "unmatched")},
        "top_unmatched": dict(unmatched.most_common(60)),
    }
    return evidence, report


def write_evidence(path: Path, records: list[Evidence]) -> None:
    """One JSON record per line, leaving out the fields that are at their default."""
    blank = asdict(Evidence(evidence_id="", source_id="", goal_id="", skill_id=None))
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for e in sorted(records, key=lambda e: e.evidence_id):
        row = {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(e).items() if k in ("evidence_id", "source_id", "goal_id", "skill_id") or v != blank[k]}
        lines.append(json.dumps(row, ensure_ascii=False))
    path.write_text("\n".join(lines) + ("\n" if lines else ""))
