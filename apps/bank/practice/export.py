"""Materialize the static bank into PRAXIS challenge folders."""

from __future__ import annotations

import argparse
import itertools
import json
import tempfile
from collections import Counter
from pathlib import Path

import yaml

import mcq
import numeric
import simulation

ROOT = Path(__file__).resolve().parent
APPS = ROOT.parent.parent
PRACTICAL_FORMATS = ("cpp", "dwsim", "freecad", "openfoam")


def load_taxonomy():
    catalogue = yaml.safe_load((ROOT.parent / "skills.yaml").read_text())["skills"]
    skills = {skill["id"]: skill["name"] for skill in catalogue}
    topics = {
        f"{skill['id']}.{topic['id']}": topic["name"]
        for skill in catalogue if skill["id"] != "dsa"
        for topic in skill["topics"]
    }
    return skills, topics


def write_manual(out, topic, lesson, variant):
    situation, prompt = list(itertools.product(lesson["situations"], lesson["prompts"]))[variant - 1]
    cid = f"manual-{topic.rsplit('.', 1)[-1].replace('_', '-')}-{variant:02d}"
    folder = out / "manual" / cid
    folder.mkdir(parents=True)
    grading = "\n".join(f"- {criterion}" for criterion in lesson["rubric"])
    (folder / "statement.md").write_text(
        f"# Interview practice {variant:02d}\n\n{situation}\n\n{prompt}\n\n"
        f"## Reviewer rubric\n\n{grading}\n"
    )
    return f"manual/{cid}"


def export(dest: Path, args):
    skills, topics = load_taxonomy()
    exercises = numeric.load_exercises(ROOT)
    concepts = mcq.load_concepts(ROOT)
    communication = yaml.safe_load((ROOT / "communication.yaml").read_text())
    coverage = Counter(exercise.topic for exercise in exercises)
    coverage.update(communication.keys())
    expected = {t for t in topics if not t.startswith(("cad_modeling.", "cfd_modeling."))}
    if set(coverage) != expected or any(count != 1 for count in coverage.values()):
        raise ValueError(f"Recommendation topic coverage mismatch: {set(coverage) ^ expected}")
    exercise_topics = {exercise.topic for exercise in exercises}
    if set(concepts) != exercise_topics:
        raise ValueError(f"MCQ coverage mismatch: {set(concepts) ^ exercise_topics}")
    for topic, questions in concepts.items():
        if len(questions) > 20 or len({q.prompt for q in questions}) != len(questions):
            raise ValueError(f"{topic}: too many or duplicate authored MCQs")

    references = yaml.safe_load((ROOT / "references.yaml").read_text())
    entries = []

    def include(topic, software):
        return (not args.topic or topic in args.topic) and (not args.engine or software in args.engine)

    def entry(cid, topic, software, ref, options=None):
        skill, _ = topic.split(".")
        item = {
            "id": Path(cid).name, "skill": skill, "skill_name": skills[skill],
            "topic": topic, "topic_name": topics[topic], "software": software,
            "spec": f"{cid}/challenge.yaml" if software in PRACTICAL_FORMATS else None,
            "statement": f"{cid}/statement.md",
            "references": references.get(ref, []),
        }
        folder = dest / cid
        files = {"statement": "statement.md"}
        for key, path in {
            "editorial": "editorial.md",
            "challenge": "challenge.yaml",
            "solution": "reference/solution.cpp",
            "reference_case": "reference/solution.zip",
            "reference_builder": "reference/build.py",
        }.items():
            if (folder / path).is_file():
                files[key] = path
        question = {
            "id": item["id"],
            "type": {"cpp": "coding", "manual": "written_response", "mcq": "mcq"}.get(software, "model_upload"),
            "version": 1,
            "title": (folder / "statement.md").read_text().splitlines()[0].removeprefix("# "),
            "skill": skill,
            "topic": topic.split(".")[1],
            "software": software,
            "references": item["references"],
            "files": files,
        }
        if options is not None:
            question["options"] = options
        (folder / "question.yaml").write_text(yaml.safe_dump(question, sort_keys=False, allow_unicode=True))
        item["metadata"] = f"{cid}/question.yaml"
        entries.append(item)

    for exercise in exercises:
        skill = exercise.topic.split(".")[0]
        ref = "chemical" if exercise.source == "chemical" else skill
        if skill in {
            "system_design", "web_backend", "backend_delivery", "service_resilience",
            "backend_caching", "event_processing", "api_operations",
        }:
            ref = "backend"
        if skill == "programming" and include(exercise.topic, "cpp"):
            for n in range(1, 21):
                entry(numeric.export(exercise, n, dest), exercise.topic, "cpp", ref)
        if include(exercise.topic, "mcq"):
            for n, item in enumerate(mcq.questions_for(exercise, concepts[exercise.topic]), 1):
                cid, options = mcq.export(exercise.topic, topics[exercise.topic], item, n, dest)
                entry(cid, exercise.topic, "mcq", ref, options)

    for family, (topic, _, software) in simulation.FAMILIES.items():
        if include(topic, software):
            for n in range(1, 21):
                cid, _ = simulation.export(family, n, dest, APPS / "parxis" / "challenges")
                entry(cid, topic, software, software)

    for topic, lesson in communication.items():
        if include(topic, "manual"):
            if len(lesson["situations"]) * len(lesson["prompts"]) != 20:
                raise ValueError(f"{topic}: expected 20 interview exercises")
            for n in range(1, 21):
                entry(write_manual(dest, topic, lesson, n), topic, "manual", "")

    if not entries:
        raise ValueError("No exercises matched the requested engine and topic filters")
    (dest / "index.json").write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")
    return Counter(item["software"] for item in entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the exported challenge folders")
    parser.add_argument("--engine", action="append", choices=(*PRACTICAL_FORMATS, "mcq", "manual"))
    parser.add_argument("--topic", action="append", help="Filter by recommendation topic ID or a CAD/CFD topic ID")
    args = parser.parse_args()
    dest = args.output.resolve()
    if dest.exists():
        parser.error(f"output already exists: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Build alongside the output so a validation error cannot expose a partial bank.
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staging = Path(tmp) / "bank"
        staging.mkdir()
        counts = export(staging, args)
        staging.rename(dest)
    print(f"Exported {sum(counts.values())} questions to {dest}")
    for software, count in sorted(counts.items()):
        print(f"  {software}: {count}")


if __name__ == "__main__":
    main()
