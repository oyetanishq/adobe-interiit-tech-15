"""Turn a skill-graph domain folder into the roadmap engine's seed files.

Source: one folder per domain from adobe-final-boss/question-generation/skills-requirement/<domain>/
(skills.csv, skill_prerequisites.csv, resource_skill_map.csv). Output: data/knowledge_base/domains/<domain>/
(skills.csv, topics.csv, modules.csv, prerequisites.csv, order_links.csv, resources.csv, domain.json,
tracks.json, report.md). The tracks are hand-written in scripts/domain_tracks/<domain>.json (in git, so they can be
reviewed); the script checks every target against the graph, then copies the file. Topics the graph lacks are added
from scripts/domain_extras/<domain>/ (the same three CSVs, appended to the graph's rows), e.g. chemical's FreeCAD
topic (docs/sim-practicals/README.md).

How the graph maps onto the engine (docs/roadmap/domain-roadmaps.md):
- a graph area ("Web development")       -> an engine skill   <domain>_<area>
- a graph skill ("backend_apis_nodejs")  -> an engine topic   <domain>_<area>.<skill>
- the units of the topic's main resource -> modules, merged to about an hour, long ones split
- every resource row                     -> resources.csv, attached to a module
- hard links -> blocking prerequisites (they also pull a track's missing prerequisites in);
  soft links only set the topic order (order_links.csv)
- names a student reads come from domains/titles.csv where it has them: a module's title and a resource unit's
  section, written by hand in Title Case without the source's numbering ("Lecture 3:", "Chapter 4:", "(part 1 of
  2)"). The source's own names are only the fallback, for modules and units the file doesn't list yet
- a module's minutes come from domains/minutes.csv where it has them: estimates for the modules whose source gave
  no time (a transcript's length, a book's pages), with how each was worked out. They replace the module's time
  after the modules are cut, so they never move a module's boundaries or its id
- a whole course with nothing saved is cut along its own lectures, labs or projects where domains/splits.csv lists
  them (one module per row, in order, with its title and minutes), instead of into equal parts by time

Usage: uv run python scripts/skill_graph_to_seed.py [--src DIR] [--out DIR] [domain ...]
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT.parent / "adobe-final-boss" / "question-generation" / "skills-requirement"
OUT = ROOT / "data" / "knowledge_base" / "domains"
TRACKS = Path(__file__).resolve().parent / "domain_tracks"
# topics the skill graph lacks, in its own CSV format, kept here in git (the skill graph folder is not versioned)
EXTRAS = Path(__file__).resolve().parent / "domain_extras"
TITLES = OUT / "titles.csv"  # kind (module | section), id (module id | unit id), title
MINUTES = OUT / "minutes.csv"  # module_id, minutes, basis
SPLITS = OUT / "splits.csv"  # unit_id, title, minutes, basis: a whole course cut along its own lectures and labs, in order

DOMAINS = {
    "sde": "Software engineering",
    "aiml": "AI & machine learning",
    "cbf": "Business & finance",
    "chemical": "Chemical engineering",
}

# chemical's areas are short tags in the source; these are their names
AREA_NAMES = {
    "chemistry": "Chemistry", "polymer": "Polymers", "thermo": "Thermodynamics", "process": "Process calculations",
    "fluid": "Fluid mechanics", "transport": "Transport phenomena", "math": "Engineering mathematics",
    "heat": "Heat transfer", "mass_transfer": "Mass transfer", "separation": "Separation processes",
    "particle": "Particle technology", "reaction": "Reaction engineering", "catalysis": "Catalysis",
    "reactor": "Reactor design", "bioprocess": "Bioprocess engineering", "design": "Process design",
    "economics": "Plant economics", "safety": "Process safety", "environment": "Environmental engineering",
    "energy": "Energy systems", "materials": "Materials", "petroleum": "Petroleum refining",
    "control": "Process control", "simulation": "Process simulation", "computing": "Computing for engineers",
    "cfd": "Computational fluid dynamics", "data_science": "Data science for engineers",
    "numerics": "Numerical methods", "optimization": "Optimisation",
}

# resource type in the source -> one format the app ranks by (api/resources.py maps the student's picks onto these)
FORMATS = [
    ("youtube", "youtube"), ("video", "video"), ("lecture", "video"), ("notebook", "code"), ("code", "code"),
    ("repo", "code"), ("open source", "code"), ("problem", "problems"), ("exercise", "problems"),
    ("challenge", "problems"), ("competition", "problems"), ("hackathon", "project"), ("project", "project"),
    ("game", "interactive"), ("interactive", "interactive"), ("tool", "interactive"), ("platform", "interactive"),
    ("tutorial", "reading"), ("course", "course"), ("certification", "course"), ("program", "course"),
    ("curriculum", "course"), ("book", "reading"), ("notes", "reading"), ("doc", "reading"), ("guide", "reading"),
    ("article", "reading"), ("blog", "reading"), ("paper", "reading"), ("reference", "reading"), ("site", "reading"),
    ("list", "reading"), ("data", "code"),
]

MIN_MODULE = 45  # merge short units until a module is about this long
MAX_MODULE = 150  # split a longer unit into parts of at most this
# a row for a whole course or book that was never split into lectures or chapters
WHOLE_MINUTES = {"course": 600, "video": 600, "reading": 480}
DEFAULT_MINUTES = {"course": 60, "video": 60, "youtube": 20, "reading": 75, "problems": 60, "code": 60, "project": 120, "interactive": 45}


def format_of(kind: str) -> str:
    k = kind.lower()
    for needle, fmt in FORMATS:
        if needle in k:
            return fmt
    return "reading"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return [{k.strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def write(path: Path, header: list[str], data: list[dict]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
        w.writeheader()
        for r in data:
            w.writerow({k: r.get(k, "") for k in header})


def unit_minutes(r: dict[str, str]) -> tuple[int, str]:
    """A unit's study minutes and where the number came from."""
    for col in ("minutes_attributed", "minutes"):
        v = float(r.get(col) or 0)
        if v > 0:
            return max(5, round(v)), "source"
    if r.get("section", "").lower().startswith("whole resource"):
        return WHOLE_MINUTES.get(format_of(r["resource_type"]), 240), "default"
    words = int(r.get("content_words") or 0)
    # word counts are trusted only for one page: a whole-resource scope counts a whole book
    if words and r.get("content_scope") != "whole resource" and words < 40000:
        return min(240, max(20, round(words / 50))), "words"
    return DEFAULT_MINUTES[format_of(r["resource_type"])], "default"


def unit_order(unit_id: str) -> tuple:
    return tuple(int(p) if p.isdigit() else p for p in re.split(r"[-_]", unit_id))


def topo_order(ids: list[str], edges: list[tuple[str, str]], level: dict[str, int]) -> list[str]:
    """Every topic in a valid learning order: lower level first, then the source's own order."""
    pos = {t: i for i, t in enumerate(ids)}
    succ: dict[str, list[str]] = defaultdict(list)
    indeg = {t: 0 for t in ids}
    for a, b in edges:
        succ[a].append(b)
        indeg[b] += 1
    ready = sorted((t for t in ids if indeg[t] == 0), key=lambda t: (level[t], pos[t]))
    out: list[str] = []
    while ready:
        t = ready.pop(0)
        out.append(t)
        for b in succ[t]:
            indeg[b] -= 1
            if indeg[b] == 0:
                ready.append(b)
        ready.sort(key=lambda t: (level[t], pos[t]))
    if len(out) != len(ids):
        raise SystemExit(f"prerequisite cycle among {sorted(set(ids) - set(out))}")
    return out


def source_rows(domain: str, src: Path, name: str) -> list[dict[str, str]]:
    """The skill graph's rows, then this repo's extra rows for the domain (scripts/domain_extras/<domain>/<name>)."""
    extra = EXTRAS / domain / name
    return rows(src / name) + (rows(extra) if extra.exists() else [])


def convert(domain: str, src: Path, out: Path) -> dict:
    skills = source_rows(domain, src, "skills.csv")
    links = source_rows(domain, src, "skill_prerequisites.csv")
    res = source_rows(domain, src, "resource_skill_map.csv")
    report: list[str] = [f"# {DOMAINS[domain]}: conversion report", ""]

    # areas -> engine skills, graph skills -> engine topics
    areas: dict[str, str] = {}
    topic_of: dict[str, str] = {}
    level: dict[str, int] = {}
    area_of: dict[str, str] = {}
    for s in skills:
        aid = f"{domain}_{slug(s['domain'])}"
        areas.setdefault(aid, AREA_NAMES.get(s["domain"], s["domain"]))
        topic_of[s["skill_id"]] = f"{aid}.{s['skill_id']}"
        level[s["skill_id"]] = int(s["level"] or 1)
        area_of[s["skill_id"]] = aid

    all_edges = [(e["prereq_skill_id"], e["skill_id"]) for e in links]
    order = topo_order([s["skill_id"] for s in skills], all_edges, level)
    rank = {sid: i + 1 for i, sid in enumerate(order)}
    blocking = [e for e in links if e["strength"] == "hard"]
    report += [
        f"- Areas (engine skills): {len(areas)}. Topics: {len(skills)}.",
        f"- Links: {len(links)}. Blocking (hard): {len(blocking)}, of which {sum(1 for e in blocking if e['confidence'] in ('low', 'review'))} are low confidence or need review. "
        f"The other {len(links) - len(blocking)} only set the order.",
    ]

    # modules: the topic's main resource (most primary units, then most minutes), cut into about an hour each
    by_topic: dict[str, list[dict]] = defaultdict(list)
    for r in res:
        if r["skill_id"] in topic_of:
            by_topic[r["skill_id"]].append(r)
    modules: list[dict] = []
    resources: list[dict] = []
    sources = defaultdict(int)
    no_resource: list[str] = []
    splits: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows(SPLITS) if SPLITS.exists() else []:
        splits[r["unit_id"]].append(r)
    for s in skills:
        sid, tid = s["skill_id"], topic_of[s["skill_id"]]
        rs = sorted(by_topic.get(sid, []), key=lambda r: unit_order(r["unit_id"]))
        if not rs:
            no_resource.append(sid)
            modules.append({"module_id": f"{tid}.self_study", "topic_id": tid, "title": s["label"], "level": level[sid],
                            "minutes": 60, "order": 1, "status": "draft", "source": "no resource in the skill graph"})
            continue
        primary = [r for r in rs if r["is_primary"] == "1"] or rs
        weight: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for r in primary:
            weight[r["resource_name"]][0] += 1
            weight[r["resource_name"]][1] += unit_minutes(r)[0]
        main = max(weight, key=lambda n: (format_of(next(r["resource_type"] for r in primary if r["resource_name"] == n)) in ("course", "video"), *weight[n]))
        main_units = [r for r in primary if r["resource_name"] == main]

        # merge short units, split long ones
        groups: list[tuple[list[dict], int, str]] = []  # (units, minutes, title)
        cur: list[dict] = []
        cur_min = 0
        for r in main_units:
            m, how = unit_minutes(r)
            sources[how] += 1
            if r["unit_id"] in splits:
                if cur:
                    groups.append((cur, cur_min, ""))
                    cur, cur_min = [], 0
                groups += [([r], int(p["minutes"]), p["title"]) for p in splits[r["unit_id"]]]
                continue
            if m > MAX_MODULE:
                if cur:
                    groups.append((cur, cur_min, ""))
                    cur, cur_min = [], 0
                parts = -(-m // MAX_MODULE)
                for p in range(parts):
                    name = main if r["section"].lower().startswith("whole resource") or not r["section"] else r["section"]
                    groups.append(([r], round(m / parts), f"{name} (part {p + 1} of {parts})"))
                continue
            cur.append(r)
            cur_min += m
            if cur_min >= MIN_MODULE:
                groups.append((cur, cur_min, ""))
                cur, cur_min = [], 0
        if cur:
            if groups and not groups[-1][2] and groups[-1][1] + cur_min <= MAX_MODULE:
                prev = groups.pop()
                groups.append((prev[0] + cur, prev[1] + cur_min, ""))
            else:
                groups.append((cur, cur_min, ""))

        mids: list[str] = []
        seen_ids: set[str] = set()
        for i, (units, minutes, title) in enumerate(groups, 1):
            if not title:
                secs = [u["section"] for u in units if u["section"]]
                title = secs[0] if len(secs) <= 1 else f"{secs[0]} … {secs[-1]}"
                title = title or s["label"]
            base = slug(title)[:48] or f"part_{i}"
            mid = f"{tid}.{base}"
            if mid in seen_ids:
                mid = f"{mid}_{i}"
            seen_ids.add(mid)
            mids.append(mid)
            modules.append({"module_id": mid, "topic_id": tid, "title": title, "level": level[sid], "minutes": max(10, minutes),
                            "order": i, "status": "draft", "source": f"skill graph: {main}"})
            for u in units:
                resources.append(_resource(u, mid, tid, True))

        # every other resource of the topic joins the module at the same place in its own sequence
        others = [r for r in rs if r not in main_units]
        by_res: dict[str, list[dict]] = defaultdict(list)
        for r in others:
            by_res[r["resource_name"]].append(r)
        for units in by_res.values():
            n = len(units)
            for j, u in enumerate(units):
                resources.append(_resource(u, mids[min(len(mids) - 1, j * len(mids) // n)], tid, False))

    estimated = {r["module_id"]: int(r["minutes"]) for r in rows(MINUTES)} if MINUTES.exists() else {}
    for m in modules:
        m["minutes"] = estimated.get(m["module_id"], m["minutes"])
    report += [
        f"- Modules: {len(modules)}, {round(sum(m['minutes'] for m in modules) / 60)} h in all. "
        f"Minutes from the source: {sources['source']}, from word counts: {sources['words']}, defaults: {sources['default']}; "
        f"estimated in minutes.csv: {sum(m['module_id'] in estimated for m in modules)}.",
        f"- Resources: {len(resources)} ({sum(1 for r in resources if not r['url'])} without a link).",
        f"- Topics with no resource (one 60-minute self-study module): {', '.join(no_resource) or 'none'}.",
    ]

    # the names students read: hand-written ones where there are, the source's otherwise
    names = {(r["kind"], r["id"]): r["title"] for r in rows(TITLES)} if TITLES.exists() else {}
    for m in modules:
        m["title"] = names.get(("module", m["module_id"]), m["title"])
    for r in resources:
        r["section"] = names.get(("section", r["unit_id"]), r["section"])

    out.mkdir(parents=True, exist_ok=True)
    write(out / "skills.csv", ["skill_id", "name"], [{"skill_id": k, "name": v} for k, v in areas.items()])
    write(out / "topics.csv", ["topic_id", "skill_id", "name", "level", "order", "description"],
          [{"topic_id": topic_of[s["skill_id"]], "skill_id": area_of[s["skill_id"]], "name": s["label"], "level": level[s["skill_id"]],
            "order": rank[s["skill_id"]], "description": s["description"]} for s in skills])
    write(out / "modules.csv", ["module_id", "topic_id", "title", "level", "minutes", "order", "also_topics", "tags", "status", "source"], modules)
    write(out / "prerequisites.csv", ["from_topic", "to_topic", "level", "status", "note"],
          [{"from_topic": topic_of[e["prereq_skill_id"]], "to_topic": topic_of[e["skill_id"]], "level": level[e["prereq_skill_id"]],
            "status": e["confidence"], "note": e["rationale"]} for e in blocking])
    write(out / "order_links.csv", ["from_topic", "to_topic", "strength", "confidence"],
          [{"from_topic": topic_of[e["prereq_skill_id"]], "to_topic": topic_of[e["skill_id"]], "strength": e["strength"],
            "confidence": e["confidence"]} for e in links if e not in blocking])
    write(out / "resources.csv", ["unit_id", "module_id", "topic_id", "name", "kind", "format", "section", "url", "minutes",
                                  "difficulty", "confidence", "primary"], resources)
    meta = {"domain": domain, "name": DOMAINS[domain]}
    (out / "domain.json").write_text(json.dumps(meta, indent=2) + "\n")

    tracks_file = TRACKS / f"{domain}.json"
    if not tracks_file.exists():
        raise SystemExit(f"{tracks_file} is missing: write the domain's tracks first")
    tracks = json.loads(tracks_file.read_text())
    known = {s["skill_id"] for s in skills}
    bad = [f"{t['track_id']}: {x}" for t in tracks["tracks"] for x in t["targets"] if x not in known]
    if bad:
        raise SystemExit(f"{tracks_file}: unknown targets: {', '.join(bad)}")
    if sum(1 for t in tracks["tracks"] if t.get("always_on")) != 1:
        raise SystemExit(f"{tracks_file}: exactly one track must be always_on")
    # `importance` marks the targets that are not must-haves (SHOULD or COULD); it must name the track's own targets
    bad = [f"{t['track_id']}: {x}={v}" for t in tracks["tracks"] for x, v in (t.get("importance") or {}).items() if x not in t["targets"] or v not in ("MUST", "SHOULD", "COULD")]
    if bad:
        raise SystemExit(f"{tracks_file}: bad importance: {', '.join(bad)}")
    tracks["tracks"] = [
        {**t, "targets": [topic_of[x] for x in t["targets"]], **({"importance": {topic_of[x]: v for x, v in t["importance"].items()}} if t.get("importance") else {})}
        for t in tracks["tracks"]
    ]
    (out / "tracks.json").write_text(json.dumps(tracks, indent=1) + "\n")
    report.append(f"- Tracks: {', '.join(t['name'] for t in tracks['tracks'])}.")
    (out / "report.md").write_text("\n".join(report) + "\n")
    return {"domain": domain, "topics": len(skills), "modules": len(modules), "resources": len(resources),
            "hours": round(sum(m["minutes"] for m in modules) / 60)}


def _resource(u: dict, module_id: str, topic_id: str, primary: bool) -> dict:
    url = u["url"] if u.get("url", "").startswith("http") else ""
    m = float(u.get("minutes_attributed") or u.get("minutes") or 0)
    return {"unit_id": u["unit_id"], "module_id": module_id, "topic_id": topic_id, "name": u["resource_name"],
            "kind": u["resource_type"], "format": format_of(u["resource_type"]), "section": u["section"], "url": url,
            "minutes": round(m) if m > 0 else "", "difficulty": u.get("difficulty", ""), "confidence": u.get("confidence", ""),
            "primary": 1 if primary else 0}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--src", type=Path, default=SRC)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("domains", nargs="*", default=list(DOMAINS))
    a = p.parse_args()
    for d in a.domains:
        print(convert(d, a.src / d, a.out / d))
    if a.out == OUT:
        # the converter writes every domain's own copy of shared skills again: merge them back into core
        # (docs/roadmap/shared-skills.md, scripts/shared_topics/shared_topics.json)
        from apply_shared_topics import apply

        print(apply())


if __name__ == "__main__":
    main()
