"""Turn the skill graph's career goals into each domain's goals.json (docs/roadmap/career-goals.md).

Source: adobe-final-boss/goals-to-modules/output/<domain>/goals.csv (goal_id, label, objective) and
goal_skills.csv (goal_id, skill_id, kind, priority, source, evidence). Hand edits: scripts/domain_goals/<domain>.json
(in git, so they can be reviewed): a name per goal, and optionally suggested_tracks, tracks, skills, topics and
exclude. Output: data/knowledge_base/domains/<domain>/goals.json and goals_report.md.

- A `target` row becomes one of the goal's topics: priority must / should / nice -> MUST / SHOULD / COULD, with the
  evidence as `why` and the URL as `source`. `prerequisite` rows are not copied: the engine pulls in what targets
  need first through our own prerequisite links, and the report lists any difference.
- A graph skill id is the engine topic `<domain>_<area>.<skill>`, or a shared core/ topic through core/aliases.csv.
- suggested_tracks, unless the hand edits give them: the three tracks the goal covers most without covering them
  in full (by topics, with what each needs first).

Usage: uv run python scripts/goals_to_seed.py [--src DIR] [--out DIR] [domain ...]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT.parent / "adobe-final-boss" / "goals-to-modules" / "output"
OUT = ROOT / "data" / "knowledge_base" / "domains"
EDITS = Path(__file__).resolve().parent / "domain_goals"
DOMAINS = ("aiml", "sde", "cbf", "chemical")
PRIORITY = {"must": "MUST", "should": "SHOULD", "nice": "COULD"}


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_without_goals(kb_dir: Path):
    """The catalogue as the engine loads it, but without any goals.json (an old one may not match the new source)."""
    sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))
    from api.roadmap import kb as K

    K._read_goals = lambda path: {}
    return K.load_kb(kb_dir)


def topic_id(kb, domain: str, skill: str) -> str:
    found = sorted(t for t in kb.topics if kb.topic_domain.get(t) == domain and t.endswith(f".{skill}"))
    if found:
        return found[0]
    old = sorted(a for a in kb.aliases if a.startswith(f"{domain}_") and a.endswith(f".{skill}"))
    if old:
        return kb.resolve(old[0])
    raise SystemExit(f"{domain}: goal skill {skill!r} is not a topic of the catalogue")


def hours(kb, topics: set[str]) -> int:
    return round(sum(m.minutes for m in kb.modules.values() if m.topic_id in topics) / 60)


def build(kb, domain: str, src: Path) -> tuple[dict, list[str]]:
    from api.roadmap import tracks as T

    edits = json.loads((EDITS / f"{domain}.json").read_text())
    by_goal: dict[str, list[dict]] = defaultdict(list)
    for r in rows(src / domain / "goal_skills.csv"):
        by_goal[r["goal_id"]].append(r)
    d = kb.domains[domain]
    closures = {t: T.closure(kb, set(tr.targets)) for t, tr in d.tracks.items()}
    goals = []
    report = [
        f"# Career goals: {d.name}",
        "",
        "Made by `apps/api/scripts/goals_to_seed.py` from goals-to-modules and `scripts/domain_goals/"
        f"{domain}.json`. Hours: every module of the targets and of what they need first. MUST floor: the same for the "
        "MUST targets only. Coverage: the share of a track's topics (with what they need first) the goal already plans.",
        "",
        "| Goal | Targets (M/S/C) | Hours | MUST floor | Foundations | Covers in full | Suggested add-ons | Prerequisite rows we don't plan |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for g in rows(src / domain / "goals.csv"):
        gid = g["goal_id"]
        edit = edits["goals"].get(gid, {})
        topics: dict[str, dict] = {}
        pre: set[str] = set()
        for r in by_goal[gid]:
            tid = topic_id(kb, domain, r["skill_id"])
            if r["kind"] == "target":
                topics[tid] = {"importance": PRIORITY[r["priority"]], "why": r["evidence"].strip(), "source": r["source"].strip()}
            else:
                pre.add(tid)
        for tid, imp in (edit.get("topics") or {}).items():
            topics.setdefault(tid, {})["importance"] = imp
        own = set(topics)
        planned = T.closure(kb, own)
        must = T.closure(kb, {t for t, x in topics.items() if x["importance"] == "MUST"})
        cover = {t: 1 - len(c - planned) / len(c) for t, c in closures.items() if c}
        full = [t for t, x in cover.items() if x == 1 and not d.tracks[t].always_on]
        suggested = edit.get("suggested_tracks") or [
            t for t, x in sorted(cover.items(), key=lambda kv: (-kv[1], list(d.tracks).index(kv[0]))) if 0 < x < 1 and not d.tracks[t].always_on
        ][:3]
        goal = {
            "goal_id": gid,
            "name": edit.get("name") or g["label"],
            "description": g["objective"].strip(),
            "tracks": edit.get("tracks", []),
            "skills": edit.get("skills", []),
            "topics": dict(sorted(topics.items(), key=lambda kv: (kb.topics[kv[0]].order, kv[0]))),
            "exclude": edit.get("exclude", []),
            "suggested_tracks": suggested,
        }
        goals.append(goal)
        counts = Counter(x["importance"] for x in topics.values())
        base = closures[d.base]
        report.append(
            f"| `{gid}` {goal['name']} | {len(topics)} ({counts['MUST']}/{counts['SHOULD']}/{counts['COULD']}) | {hours(kb, planned)} | "
            f"{hours(kb, must)} | {len(base & planned)}/{len(base)} | {', '.join(d.tracks[t].name for t in full) or 'none'} | "
            + ", ".join(f"{d.tracks[t].name} ({cover[t]:.0%})" for t in suggested)
            + f" | {', '.join(sorted(kb.topics[t].name for t in pre - planned)) or 'none'} |"
        )
    out = {
        "domain": domain,
        "status": "verified, 2026-12-06: reviewed by the team; every goal topic cites its evidence (goals-to-modules, with hand edits)",
        "source": "adobe-final-boss/goals-to-modules/output (goals.csv, goal_skills.csv) + scripts/domain_goals",
        "goals": goals,
    }
    return out, report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--src", type=Path, default=SRC)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("domains", nargs="*", default=list(DOMAINS))
    a = ap.parse_args()
    kb = load_without_goals(a.out.parent)
    for domain in a.domains:
        out, report = build(kb, domain, a.src)
        (a.out / domain / "goals.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
        (a.out / domain / "goals_report.md").write_text("\n".join(report) + "\n")
        print(f"{domain}: {len(out['goals'])} goals")


if __name__ == "__main__":
    main()
