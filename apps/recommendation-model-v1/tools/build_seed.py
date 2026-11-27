"""Refresh the generated files in seed/ for the sde case.

seed/ is the only copy of the seed data. Most of it is written by hand and this script never
touches it: prerequisites.csv, calendar.json, courses.csv, course_topics.csv, rules.json,
policy.json, students/ and the hand-written rows of modules.csv.

Reads:  apps/data-crawl/taxonomy (skills, topics, the software goal profile)
        apps/data-crawl/out/catalogue (crawled lessons, used only to seed module minutes)
        seed/modules.csv (the hand-written rows, which are kept as they are)
Writes: seed/skills.csv, seed/topics.csv, seed/goals.json
        seed/modules.csv: the placeholder rows only, one "learn" and one "practise" module
            for every topic that has no hand-written module
        seed/policy.json, only when it is missing

Run from apps/recommendation-model-v1:  uv run python tools/build_seed.py
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
CRAWL = HERE.parent / "data-crawl"
OUT = HERE / "seed"

sys.path.insert(0, str(HERE / "src"))
from recmodel.policy import DEFAULTS  # noqa: E402

# the goal profile in apps/data-crawl that stands for the entry-level sde variant
VARIANT = {"variant_id": "sde_entry_level", "name": "Entry-level SDE", "from_goal_id": "software_placement"}


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        reader = csv.reader(f, skipinitialspace=True)
        header = [c.strip() for c in next(reader)]
        return [dict(zip(header, [c.strip() for c in row])) for row in reader if any(c.strip() for c in row)]


def write(path: Path, header: list[str], data: list[dict]) -> None:
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=header, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def necessity(priority: str, weight: float) -> int:
    """apps/kb will publish a 0-100 necessity score per skill. Until it does, place the
    data-crawl weight inside the band of its priority class (MUST 75+, SHOULD 50-74, COULD 30-49)."""
    base, width = {"MUST": (75, 25), "SHOULD": (50, 24), "COULD": (30, 19)}[priority]
    return base + round(width * weight)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    goals = json.loads((CRAWL / "taxonomy" / "goals.json").read_text())["goals"]
    goal = next(g for g in goals if g["goal_id"] == VARIANT["from_goal_id"])
    skill_ids = [s["skill_id"] for s in goal["skills"]]

    skills = [s for s in rows(CRAWL / "taxonomy" / "skills.csv") if s["skill_id"] in skill_ids]
    topics = [t for t in rows(CRAWL / "taxonomy" / "topics.csv") if t["skill_id"] in skill_ids]
    # Other role curricula are maintained directly in seed/.
    if (OUT / "skills.csv").exists():
        skills.extend(s for s in rows(OUT / "skills.csv") if s["skill_id"] not in skill_ids)
    if (OUT / "topics.csv").exists():
        topics.extend(t for t in rows(OUT / "topics.csv") if t["skill_id"] not in skill_ids)
    write(OUT / "skills.csv", ["skill_id", "name"], skills)
    write(OUT / "topics.csv", ["topic_id", "skill_id", "name", "level", "order"], topics)

    # crawled lessons per topic, to seed minutes for topics that have no hand-written modules
    lesson_minutes = {m["module_id"]: round(float(m["hours"]) * 60) for m in rows(CRAWL / "out" / "catalogue" / "modules.csv")}
    by_topic: dict[str, list[int]] = {}
    for link in rows(CRAWL / "out" / "catalogue" / "module_topics.csv"):
        if link["module_id"] in lesson_minutes:
            by_topic.setdefault(link["topic_id"], []).append(lesson_minutes[link["module_id"]])

    # every row that is not a placeholder was written by hand, and is written back unchanged
    modules_path = OUT / "modules.csv"
    authored = [m for m in rows(modules_path) if m["status"] != "placeholder"] if modules_path.exists() else []
    authored_topics = {m["topic_id"] for m in authored}
    modules = list(authored)
    for t in topics:
        if t["topic_id"] in authored_topics:
            continue
        level = int(t["level"])
        lessons = by_topic.get(t["topic_id"])
        if lessons:
            learn = min(240, max(60, round(2 * statistics.median(lessons) / 15) * 15))
            basis = f"2 x median of {len(lessons)} crawled lessons"
        else:
            learn = 60 if level == 1 else 120
            basis = "default, no crawled lesson"
        modules.append(
            {
                "module_id": f"{t['topic_id']}.learn",
                "topic_id": t["topic_id"],
                "title": t["name"],
                "level": level,
                "minutes": learn,
                "order": 1,
                "status": "placeholder",
                "source": f"generated: {basis}",
            }
        )
        modules.append(
            {
                "module_id": f"{t['topic_id']}.practise",
                "topic_id": t["topic_id"],
                "title": f"{t['name']}: practice on unseen problems",
                "level": min(level + 1, 4),
                "minutes": 90,
                "order": 2,
                "status": "placeholder",
                "source": "generated: default",
            }
        )
    write(OUT / "modules.csv", ["module_id", "topic_id", "title", "level", "minutes", "order", "also_topics", "tags", "status", "source"], modules)

    variant = {
        "variant_id": VARIANT["variant_id"],
        "name": VARIANT["name"],
        "status": "draft: skills, priority and level from apps/data-crawl/taxonomy/goals.json; necessity derived from priority and weight until apps/kb publishes scores",
        "skills": [
            {
                "skill_id": s["skill_id"],
                "importance": s["priority"],
                "required_level": s["target_level"],
                "necessity": necessity(s["priority"], s["weight"]),
            }
            for s in goal["skills"]
        ],
        "topic_levels": {},
    }
    goals_path = OUT / "goals.json"
    existing = json.loads(goals_path.read_text())["variants"] if goals_path.exists() else []
    variants = [variant, *(v for v in existing if v["variant_id"] != variant["variant_id"])]
    goals_path.write_text(json.dumps({"variants": variants}, indent=2) + "\n")

    # policy.json is edited by hand once it exists; a number it leaves out falls back to the default in policy.py
    if not (OUT / "policy.json").exists():
        (OUT / "policy.json").write_text(json.dumps(DEFAULTS, indent=2) + "\n")

    placeholders = sum(1 for m in modules if m["status"] == "placeholder")
    print(f"skills {len(skills)}, topics {len(topics)}, modules {len(modules)} ({len(authored)} hand-written, {placeholders} placeholders)")


if __name__ == "__main__":
    main()
