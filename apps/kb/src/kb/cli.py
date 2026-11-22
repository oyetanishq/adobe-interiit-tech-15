"""Command line: check the input files, propose the tiers, show what would be read, run a batch."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from .batch import run_batch
from .datasets import count_dataset, fetch, load_rules, rules_problems, write_evidence
from .evidence import load_evidence
from .files import DATA, SKILLS_FILE, TAXONOMY, load_inputs, problems
from .normalise import Matcher, alias_problems, load_aliases, load_skills
from .proficiency import load_crosswalks
from .select import evidence_plan, reading, tiers, write_tiers
from .texts import claims_to_evidence, documents_problems, fetch_documents, load_documents, read_claims


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kb", description="Competency inference: a skill list for every goal variant in goals.json.")
    parser.add_argument("--taxonomy", type=Path, default=TAXONOMY, help="folder that holds goals.json and source-registry.json")
    parser.add_argument("--data", type=Path, default=DATA, help="folder for downloads, the manifest, evidence, reports and the output")
    parser.add_argument("--skills", type=Path, default=SKILLS_FILE, help="the skill list: a csv with skill_id and name")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="check goals.json and source-registry.json before a batch")
    p = sub.add_parser("tiers", help="show the tier of every source: core, specific or parked")
    p.add_argument("--write", action="store_true", help="write the tiers into source-registry.json, after a person has reviewed them")
    p = sub.add_parser("plan", help="show which sources would be read for each variant, and what is missing")
    p.add_argument("--goal", help="only this goal")
    p.add_argument("--variant", help="one variant, in detail")
    sub.add_parser("fetch", help="download the dataset files that are not on disk yet, and write the manifest")
    sub.add_parser("datasets", help="count skills in the job datasets and write the counts as evidence")
    sub.add_parser("claims", help="check the quoted claims against the saved documents and write the ones that hold as evidence")
    p = sub.add_parser("run", help="run a batch over every variant")
    p.add_argument("--evidence", type=Path, help="one evidence file; the default is every file in the data folder's evidence/")
    p.add_argument("--out", type=Path, help="where the output document goes; the default is out/profiles.json in the data folder")
    p.add_argument("--date", default=date.today().isoformat(), help="the generated_at date of the output")
    args = parser.parse_args(argv)

    inputs = load_inputs(args.taxonomy)
    wrong = problems(inputs)
    if wrong:
        print("\n".join(wrong), file=sys.stderr)
        return 1
    return {"check": _check, "tiers": _tiers, "plan": _plan, "fetch": _fetch, "datasets": _datasets, "claims": _claims, "run": _run}[args.command](inputs, args)


def _dataset_inputs(inputs, args):
    """The dataset rules, the skill list and the alias table, with what is wrong with them."""
    rules = load_rules(args.taxonomy)
    skills = load_skills(args.skills)
    aliases = load_aliases(args.taxonomy / "aliases.csv")
    wrong = rules_problems(rules, inputs) + alias_problems(skills, aliases, inputs.goal_ids) + documents_problems(load_documents(args.taxonomy), inputs)
    return rules, skills, aliases, wrong


def _check(inputs, args) -> int:
    if (args.taxonomy / "dataset-rules.json").exists():
        rules, skills, aliases, wrong = _dataset_inputs(inputs, args)
        if wrong:
            print("\n".join(wrong), file=sys.stderr)
            return 1
        print(f"datasets {len(rules['datasets'])}, documents {len(load_documents(args.taxonomy))}, skills {len(skills)}, aliases {len(aliases)}")
    kinds = Counter(v.kind for v in inputs.variants)
    _, basis = tiers(inputs)
    print(f"goals {len(inputs.goal_ids)}, variants {len(inputs.variants)} ({', '.join(f'{k} {n}' for k, n in kinds.items())})")
    print(f"sources {len(inputs.sources)}, tiers {basis}")
    print("no problems")
    return 0


def _tiers(inputs, args) -> int:
    tier_of, basis = tiers(inputs)
    counts = Counter(tier_of.values())
    print(f"tiers: {basis}. core {counts['core']}, specific {counts['specific']}, parked {counts['parked']}")
    for tier in ("core", "specific"):
        print(f"\n{tier}")
        for s in inputs.sources.values():
            if tier_of[s.source_id] == tier:
                print(f"  {s.source_id:32} {s.cls:24} {reading(s)}")
    if args.write:
        write_tiers(args.taxonomy / "source-registry.json", tier_of)
        print(f"\nwritten to {args.taxonomy / 'source-registry.json'}")
    elif basis == "proposed":
        print("\nproposed by the coverage rule and not written. Review the core, then run: kb tiers --write")
    return 0


def _plan(inputs, args) -> int:
    tier_of, basis = tiers(inputs)
    variants = [v for v in inputs.variants if (not args.goal or v.goal_id == args.goal) and (not args.variant or v.variant_id == args.variant)]
    if not variants:
        print("no such goal or variant", file=sys.stderr)
        return 1
    print(f"tiers: {basis}")
    read: dict[str, str] = {}
    for v in variants:
        plan = evidence_plan(inputs, tier_of, v)
        for s in plan["sources"]:
            read[s["source_id"]] = s["read"]
        missing = ", ".join(m["class"] for m in plan["missing_classes"]) or "none"
        print(f"{v.variant_id:44} {v.kind:15} sources {len(plan['sources']):2}  classes {len(plan['classes'])}  missing: {missing}")
        if args.variant:
            for s in plan["sources"]:
                print(f"    {s['source_id']:32} {s['class']:24} {s['tier']:9} {s['read']:6}{' indirect' if s['indirect'] else ''}")
            for m in plan["missing_classes"]:
                for left in m["left_out"]:
                    print(f"    missing {m['class']}: {left['source_id']} ({left['why']})")
    by = Counter(read.values())
    print(f"\n{len(read)} sources would be read: {by['table']} as tables by code, {by['text']} as text by the model")
    return 0


def _fetch(inputs, args) -> int:
    manifest_path = args.data / "manifest.json"
    earlier = json.loads(manifest_path.read_text()) if manifest_path.exists() else []
    known = {m["document_id"]: m for m in earlier if "document_id" in m}  # read before the datasets rewrite the file
    for m in fetch(load_rules(args.taxonomy), args.data / "raw", manifest_path):
        print(f"{m['file']:70} {m['bytes']:>12,} bytes  {m['fetched_at']}  sha256 {m['sha256'][:12]}")
    manifest = json.loads(manifest_path.read_text())
    for m in fetch_documents(load_documents(args.taxonomy), args.data / "raw", known):
        manifest = [x for x in manifest if x.get("document_id") != m["document_id"]] + [m]
        state = f"not fetched ({m['missing']})" if "missing" in m else f"{m['characters']:>9,} characters  {m['how']}  {m['fetched_at']}"
        print(f"{m['document_id']:44} {state}")
    manifest_path.write_text(json.dumps(manifest, indent="\t") + "\n")
    print(f"manifest written to {manifest_path}")
    return 0


def _claims(inputs, args) -> int:
    rules, skills, aliases, wrong = _dataset_inputs(inputs, args)
    if wrong:
        print("\n".join(wrong), file=sys.stderr)
        return 1
    matcher, documents, reports = Matcher(skills, aliases), load_documents(args.taxonomy), []
    for path in sorted((args.data / "claims").glob("*.jsonl")):
        source_id = path.stem
        records, report = claims_to_evidence(source_id, read_claims(path), documents, args.data / "raw", matcher)
        write_evidence(args.data / "evidence" / f"{source_id}.jsonl", records)
        reports.append(report)
        print(f"{source_id}: {report['claims']} claims, {report['evidence_records']} evidence records from {len(report['documents'])} documents, "
              f"{len(report['rejected'])} rejected, {len(report['unmatched_phrases'])} phrases unmatched")
        for line in report["rejected"]:
            print(f"  rejected {line}")
        if report["unmatched_phrases"]:
            print(f"  unmatched: {', '.join(report['unmatched_phrases'])}")
    target = args.data / "reports" / "claims.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(reports, indent="\t", ensure_ascii=False) + "\n")
    print(f"report written to {target}")
    return 0


def _datasets(inputs, args) -> int:
    rules, skills, aliases, wrong = _dataset_inputs(inputs, args)
    if wrong:
        print("\n".join(wrong), file=sys.stderr)
        return 1
    matcher, reports = Matcher(skills, aliases), []
    for source_id, config in rules["datasets"].items():
        path = args.data / "raw" / source_id / config["file"]
        if not path.exists():
            print(f"{source_id}: {path} is not there; run kb fetch first", file=sys.stderr)
            return 1
        records, report = count_dataset(source_id, config, path, matcher, rules["min_postings"])
        write_evidence(args.data / "evidence" / f"{source_id}.jsonl", records)
        reports.append(report)
        share = report["tag_mentions"]
        print(f"{source_id}: {report['postings_in_pool']:,} of {report['postings_read']:,} postings used, {len(records)} evidence records")
        print(f"  tag mentions: mapped {share['mapped']['share']}%, ignored {share['ignored']['share']}%, unmatched {share['unmatched']['share']}%")
        for variant_id, v in report["variants"].items():
            print(f"  {variant_id:36} postings {v['postings']:>6,}  {'skills ' + str(v['skills']) if v['used'] else 'too few, not used'}")
    target = args.data / "reports" / "datasets.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(reports, indent="\t", ensure_ascii=False) + "\n")
    print(f"report written to {target}")
    return 0


def _run(inputs, args) -> int:
    files = [args.evidence] if args.evidence else sorted((args.data / "evidence").glob("*.jsonl"))
    evidence = []
    for path in files:
        records, wrong = load_evidence(path, inputs)
        if wrong:
            print("\n".join(wrong), file=sys.stderr)
            return 1
        evidence += records
    names = load_skills(args.skills) if args.skills.exists() else {}
    doc = run_batch(inputs, evidence, load_crosswalks(args.taxonomy), generated_at=args.date, skill_names=names)
    counts = doc["variants"]
    print(f"evidence records {len(evidence)}. variants done {counts['done']}, skipped {counts['skipped']}, failed {counts['failed']}")
    notes = Counter(v["run_note"] for g in doc["goals"] for v in g["variants"] if v["run_status"] != "done")
    for note, n in notes.most_common():
        print(f"  {n:3} {note}")
    out = args.out or args.data / "out" / "profiles.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent="\t", ensure_ascii=False) + "\n")
    print(f"written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
