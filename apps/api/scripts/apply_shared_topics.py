"""Apply the approved shared topics (scripts/shared_topics/shared_topics.json) to the seed (docs/roadmap/shared-skills.md).

Each shared topic in the decisions file has:

- `chain`: the topics whose modules, in this order, become the shared topic's modules. They move to core with
  their module ids unchanged (only their topic changes), so stored progress on them still counts.
- `merge`: topics that disappear into the shared topic. Each becomes an alias (old id -> shared id). Modules of a
  merged topic that is not in `chain` become aliases of the chain module at the same point (their share of the
  way through), and their resources move to that module.
- `splits`: topics that stay in their domain but now build on the shared topic (a hard prerequisite is added).
  A split may be renamed, may give up its first modules (`up_to_order`: those become aliases of chain modules
  and their resources move), and may hand over named resources (`move_resources`). Its questions move to the
  shared topic unless they are listed in `stay_questions` or belong to one of its remaining modules.

What the script writes:

1. data/knowledge_base/domains/core/: domain.json (`"shared": true`), skills, topics, modules, resources (with a
   `from_domain` column), prerequisites, aliases.csv and related.csv.
2. The domain folders, without the merged topics and moved modules; every prerequisite, order link, track
   target and `also_topics` pointing at the current ids (self-links dropped, duplicates merged).
3. The question seed: moved questions go to data/knowledge_base/questions/core.jsonl with a new hash and version (the
   grader refuses an old version: restart it with `make grader`).

It is idempotent: on an applied seed it changes nothing. scripts/skill_graph_to_seed.py and
scripts/questions_to_seed.py rebuild domain folders and question files from their sources and run this after.

    uv run python scripts/apply_shared_topics.py [--dry-run]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from questions_to_seed import content_hash  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
DOMAINS = ROOT / "data" / "knowledge_base" / "domains"
QUESTIONS = ROOT / "data" / "knowledge_base" / "questions"
DECISIONS = Path(__file__).resolve().parent / "shared_topics" / "shared_topics.json"
CORE = DOMAINS / "core"

HEADERS = {
    "skills.csv": ["skill_id", "name"],
    "topics.csv": ["topic_id", "skill_id", "name", "level", "order", "description"],
    "modules.csv": ["module_id", "topic_id", "title", "level", "minutes", "order", "also_topics", "tags", "status", "source"],
    "resources.csv": ["unit_id", "module_id", "topic_id", "name", "kind", "format", "section", "url", "minutes", "difficulty", "confidence", "primary", "from_domain"],
    "prerequisites.csv": ["from_topic", "to_topic", "level", "status", "note"],
    "order_links.csv": ["from_topic", "to_topic", "strength", "confidence"],
    "aliases.csv": ["old_id", "new_id", "kind", "why"],
    "related.csv": ["topic_a", "topic_b", "why"],
}


def read(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Seed:
    """The CSV files in memory; `save` writes back only the ones that changed."""

    def __init__(self) -> None:
        self.files: dict[Path, list[dict[str, str]]] = {}
        self.before: dict[Path, list[dict[str, str]]] = {}

    def rows(self, path: Path) -> list[dict[str, str]]:
        if path not in self.files:
            self.files[path] = read(path)
            self.before[path] = [dict(r) for r in self.files[path]]
        return self.files[path]

    def set(self, path: Path, rows: list[dict[str, str]]) -> None:
        self.rows(path)
        self.files[path] = rows

    def save(self, dry: bool) -> list[str]:
        changed = []
        for path, rows in self.files.items():
            if rows == self.before[path] and (path.exists() or not rows):
                continue
            changed.append(str(path.relative_to(ROOT)))
            if dry:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            header = HEADERS.get(path.name) or (list(rows[0]) if rows else [])
            header = header + list(dict.fromkeys(k for r in rows for k in r if k not in header))
            with path.open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
                w.writeheader()
                for r in rows:
                    w.writerow({k: r.get(k, "") for k in header})
        return changed


def domain_folders() -> list[Path]:
    return sorted(p for p in DOMAINS.iterdir() if (p / "domain.json").exists() and p.name != "core")


def upsert(rows: list[dict[str, str]], new: dict[str, str], key: str | tuple[str, ...]) -> None:
    keys = (key,) if isinstance(key, str) else key
    for i, r in enumerate(rows):
        if all(r.get(k) == new.get(k) for k in keys):
            rows[i] = {**r, **new}
            return
    rows.append(new)


def chain_order(m: dict[str, str]) -> tuple:
    return (int(m["level"]), int(m["order"]), m["module_id"])


def owner(seed: Seed, topic_id: str) -> Path | None:
    """The domain folder that holds a topic, if any still does."""
    return next((f for f in domain_folders() if any(t["topic_id"] == topic_id for t in seed.rows(f / "topics.csv"))), None)


def at_same_point(i: int, n: int, chain: list[dict[str, str]]) -> str:
    """The chain module at the same share of the way through as item i of n."""
    return chain[min(len(chain) - 1, i * len(chain) // max(1, n))]["module_id"]


def move_resources(seed: Seed, folder: Path, pick, target_of, new_topic: str, report: Counter) -> None:
    """Move the resources `pick` selects from a domain folder to core, onto the module `target_of` names."""
    res = seed.rows(folder / "resources.csv")
    keep = []
    for r in res:
        if pick(r):
            upsert(seed.rows(CORE / "resources.csv"), {**r, "module_id": target_of(r), "topic_id": new_topic, "from_domain": r.get("from_domain") or folder.name}, ("unit_id", "module_id", "name", "section"))
            report["resources moved to core"] += 1
        else:
            keep.append(r)
    seed.set(folder / "resources.csv", keep)


def apply(dry: bool = False) -> dict[str, Any]:
    decisions = json.loads(DECISIONS.read_text())
    seed = Seed()
    report: Counter[str] = Counter()

    meta = {"domain": decisions["core"]["domain"], "name": decisions["core"]["name"], "shared": True}
    meta_changed = not (CORE / "domain.json").exists() or json.loads((CORE / "domain.json").read_text()) != meta
    for s in decisions["core"]["skills"]:
        upsert(seed.rows(CORE / "skills.csv"), {"skill_id": s["skill_id"], "name": s["name"]}, "skill_id")
    aliases = seed.rows(CORE / "aliases.csv")
    alias_map = {a["old_id"]: a["new_id"] for a in aliases}
    question_moves: dict[str, tuple[str, set[str], set[str]]] = {}  # split topic -> (shared id, stay ids, its modules)

    def alias(old: str, new: str, kind: str, why: str) -> None:
        upsert(aliases, {"old_id": old, "new_id": new, "kind": kind, "why": why}, "old_id")
        alias_map[old] = new

    for t in decisions["topics"]:
        new_id = t["topic_id"]
        upsert(
            seed.rows(CORE / "topics.csv"),
            {"topic_id": new_id, "skill_id": t["skill_id"], "name": t["name"], "level": str(t["level"]), "order": str(t["order"]), "description": t["description"]},
            "topic_id",
        )
        # the chain: modules move to core with their ids
        core_mods = seed.rows(CORE / "modules.csv")
        for old in t["chain"]:
            folder = owner(seed, old)
            if folder is None:
                continue  # already applied
            for m in sorted((m for m in seed.rows(folder / "modules.csv") if m["topic_id"] == old), key=chain_order):
                upsert(core_mods, {**m, "topic_id": new_id, "order": str(len([x for x in core_mods if x["topic_id"] == new_id]) + 1)}, "module_id")
        chain = sorted((m for m in core_mods if m["topic_id"] == new_id), key=lambda m: int(m["order"]))
        if not chain:
            raise SystemExit(f"{new_id}: none of {t['chain']} has modules")
        chain_ids = {m["module_id"] for m in chain}
        # merged topics: everything goes; modules outside the chain become aliases at the same point
        for old in t["merge"]:
            folder = owner(seed, old)
            if folder is None:
                continue
            mods = sorted((m for m in seed.rows(folder / "modules.csv") if m["topic_id"] == old and m["module_id"] not in chain_ids), key=chain_order)
            target = {m["module_id"]: at_same_point(i, len(mods), chain) for i, m in enumerate(mods)}
            for mid, to in target.items():
                alias(mid, to, "module", f"merged into {new_id}")
            move_resources(seed, folder, lambda r, old=old: r["topic_id"] == old, lambda r, target=target: target.get(r["module_id"], r["module_id"]), new_id, report)
            seed.set(folder / "topics.csv", [x for x in seed.rows(folder / "topics.csv") if x["topic_id"] != old])
            seed.set(folder / "modules.csv", [x for x in seed.rows(folder / "modules.csv") if x["topic_id"] != old])
            alias(old, new_id, "topic", t["why"][:200])
            report["topics merged"] += 1
        # splits: the topic stays, builds on the shared one, may give up its first modules and some resources
        for sp in t.get("splits", []):
            stay = sp["topic_id"]
            folder = owner(seed, stay)
            if folder is None:
                raise SystemExit(f"{stay}: a split topic must stay in its domain")
            mods = sorted((m for m in seed.rows(folder / "modules.csv") if m["topic_id"] == stay), key=chain_order)
            if sp.get("up_to_order"):
                given = [m for m in mods if int(m["order"]) <= sp["up_to_order"]]
                target = {m["module_id"]: at_same_point(i, len(given), chain) for i, m in enumerate(given)}
                for mid, to in target.items():
                    alias(mid, to, "module", f"the first part of {stay} is {new_id}")
                move_resources(seed, folder, lambda r, target=target: r["module_id"] in target, lambda r, target=target: target[r["module_id"]], new_id, report)
                seed.set(folder / "modules.csv", [x for x in seed.rows(folder / "modules.csv") if x["module_id"] not in target])
                mods = [m for m in mods if m["module_id"] not in target]
            names = tuple(sp.get("move_resources", []))
            if names:
                own = [m["module_id"] for m in mods]
                move_resources(
                    seed, folder,
                    lambda r, names=names: r["topic_id"] == stay and r["name"].startswith(names),
                    lambda r, own=own: at_same_point(own.index(r["module_id"]) if r["module_id"] in own else 0, len(own), chain),
                    new_id, report,
                )
            for x in seed.rows(folder / "topics.csv"):
                if x["topic_id"] == stay:
                    x["name"], x["description"] = sp.get("name", x["name"]), sp.get("description", x["description"])
            upsert(
                seed.rows(folder / "prerequisites.csv"),
                {"from_topic": new_id, "to_topic": stay, "level": "1", "status": "high", "note": f"{t['name']} first: the shared base (docs/roadmap/shared-skills.md)."},
                ("from_topic", "to_topic"),
            )
            question_moves[stay] = (new_id, set(sp.get("stay_questions", [])), {m["module_id"] for m in mods})

    # every link, track and also_topics points at the current ids
    def fix_links(path: Path) -> None:
        out, seen = [], set()
        for r in seed.rows(path):
            a, b = alias_map.get(r["from_topic"], r["from_topic"]), alias_map.get(r["to_topic"], r["to_topic"])
            if a == b or (a, b) in seen:
                report[f"{path.name}: links dropped"] += 1
                continue
            seen.add((a, b))
            out.append({**r, "from_topic": a, "to_topic": b})
        seed.set(path, out)

    for folder in [*domain_folders(), CORE]:
        fix_links(folder / "prerequisites.csv")
        if (folder / "order_links.csv").exists():
            fix_links(folder / "order_links.csv")
        for m in seed.rows(folder / "modules.csv"):
            if m.get("also_topics"):
                m["also_topics"] = ";".join(dict.fromkeys(alias_map.get(x, x) for x in m["also_topics"].split(";") if x))
    # a prerequisite between two shared topics lives in core
    for folder in domain_folders():
        rows = seed.rows(folder / "prerequisites.csv")
        both = [r for r in rows if r["from_topic"].startswith("core_") and r["to_topic"].startswith("core_")]
        if both:
            seed.set(folder / "prerequisites.csv", [r for r in rows if r not in both])
            for r in both:
                upsert(seed.rows(CORE / "prerequisites.csv"), r, ("from_topic", "to_topic"))
    seed.rows(CORE / "prerequisites.csv")  # written even when empty
    for a, b, why in decisions["related"]:
        upsert(seed.rows(CORE / "related.csv"), {"topic_a": a, "topic_b": b, "why": why}, ("topic_a", "topic_b"))

    tracks_changed = []
    for path in [f / "tracks.json" for f in domain_folders()]:
        raw = json.loads(path.read_text())
        changed = False
        for tr in raw["tracks"]:
            old = tr["targets"]
            new = list(dict.fromkeys(alias_map.get(x, x) for x in old))
            if new != old:
                tr["targets"], changed = new, True
            # a merged target keeps the highest importance of the targets it replaces (a target not marked is MUST)
            if tr.get("importance"):
                rank = ("COULD", "SHOULD", "MUST")
                imp: dict[str, str] = {}
                for x in old:
                    level = tr["importance"].get(x, "MUST")
                    y = alias_map.get(x, x)
                    imp[y] = max(imp[y], level, key=rank.index) if y in imp else level
                imp = {y: v for y, v in imp.items() if v != "MUST"}
                if imp != tr["importance"]:
                    tr["importance"], changed = imp, True
        if changed:
            tracks_changed.append(str(path.relative_to(ROOT)))
            if not dry:
                path.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n")

    files = seed.save(dry)
    if meta_changed:
        files.append(str((CORE / "domain.json").relative_to(ROOT)))
        if not dry:
            CORE.mkdir(parents=True, exist_ok=True)
            (CORE / "domain.json").write_text(json.dumps(meta, indent=2) + "\n")
    questions = retag_questions(alias_map, question_moves, dry)
    return {"files": files + tracks_changed, "counts": dict(report), "questions": questions}


def retag_questions(alias_map: dict[str, str], question_moves: dict[str, tuple[str, set[str], set[str]]], dry: bool) -> dict[str, int]:
    """Questions follow their topic: a merged topic's go to the shared one; a split topic's go too, unless listed in
    stay_questions or tied to one of the modules the split topic kept. Module ids follow their aliases."""
    files = {f: [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()] for f in sorted(QUESTIONS.glob("*.jsonl"))}
    core_file = QUESTIONS / "core.jsonl"
    files.setdefault(core_file, [])
    out: dict[Path, list[dict[str, Any]]] = {f: [] for f in files}
    moved = 0
    for f, rows in files.items():
        for r in rows:
            topic, module = r["topic_id"], r.get("module_id")
            new_topic = alias_map.get(topic, topic)
            if topic in question_moves:
                shared, stay, kept = question_moves[topic]
                if r["id"] not in stay and module not in kept:
                    new_topic = shared
            new_module = alias_map.get(module, module) if module else module
            if (new_topic, new_module) == (topic, module):
                out[f].append(r)
                continue
            r = {**r, "topic_id": new_topic, "domain": "core" if new_topic.startswith("core_") else r["domain"]}
            if "module_id" in r:
                r["module_id"] = new_module
            r["hash"], r["version"] = content_hash(r), int(r["version"]) + 1
            if r.get("grading"):
                r["grading"] = {**r["grading"], "challenge": {**r["grading"]["challenge"], "version": r["version"]}}
            out[core_file if r["domain"] == "core" else f].append(r)
            moved += 1
    if moved and not dry:
        for f, rows in out.items():
            rows.sort(key=lambda r: r["id"])
            if rows:
                f.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows), encoding="utf-8")
            elif f.exists():
                f.unlink()
    kinds = Counter(r["kind"] for r in out[core_file])
    return {"moved": moved, "in_core": len(out[core_file]), **{f"core_{k}": n for k, n in sorted(kinds.items())}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="report what would change, write nothing")
    args = ap.parse_args()
    print(json.dumps(apply(dry=args.dry_run), indent=2))


if __name__ == "__main__":
    main()
