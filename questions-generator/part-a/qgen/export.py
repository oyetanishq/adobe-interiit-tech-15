"""Stage 4: write approved items in the template format and as JSON with solutions, plus reports."""

import copy
import csv
import hashlib
import io
import json
import re
import shutil
import tempfile
from pathlib import Path

import yaml

from .config import DIFFICULTY, LEVELS, MCQS_PER_LEVEL, TASKS_PER_LEVEL, TEMPLATES
from .prompts import VERSION
from .schemas import DRAFTS
from .state import State
from .verify import CELL_SEPARATOR, mcq_options

EXPORTED = ("approved", "needs_review")
NOTEBOOK_TOL = 0.0001


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_yaml(path: Path, value):
    write(path, yaml.safe_dump(value, sort_keys=False, allow_unicode=True, width=110))


def write_json(path: Path, value):
    write(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def template(kind: str, name: str) -> dict:
    return copy.deepcopy(yaml.safe_load((TEMPLATES / kind / name).read_text(encoding="utf-8")))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.casefold()).strip("_")


def text_block(text: str) -> str:
    return "```text\n" + text.rstrip("\n") + "\n```"


def result_table(columns: list, rows: list) -> str:
    cells = [[str(c) for c in columns]] + [["" if v is None else str(v) for v in row] for row in rows]
    widths = [max(len(row[i]) for row in cells) for i in range(len(columns))]
    return "\n".join("  ".join(v.ljust(w) for v, w in zip(row, widths)).rstrip() for row in cells)


def rows_csv(columns: list, rows: list) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)
    return buffer.getvalue()


# ---------------------------------------------------------------- per format


def export_mcq(folder: Path, slot, draft, meta, statement) -> str:
    options, key = mcq_options(slot["id"], draft)
    meta["options"] = options
    write_yaml(folder / "answer.yaml", {"correct_option_id": key, "explanation": draft.explanation})
    return statement + "\n" + "\n".join(f"- **{o['id']}** — {o['text']}" for o in options) + "\n"


def export_code(folder: Path, slot, draft, meta, challenge, statement) -> str:
    cases = slot["result"]["cases"]
    challenge["languages"] = ["python"]
    challenge["submission"]["formats"] = [".py"]
    meta["files"].pop("solution_python", None)
    meta["files"]["solution"] = "reference/solution.py"
    write(folder / "reference/solution.py", draft.solution.rstrip() + "\n")
    for group, key in (("sample", "sample"), ("basic", "hidden")):
        for number, case in enumerate(cases[key], 1):
            write(folder / "cases" / group / f"{number}.in", case["stdin"])
            write(folder / "cases" / group / f"{number}.out", case["stdout"])
    examples = []
    for number, case in enumerate(cases["sample"], 1):
        heading = "## Example" if len(cases["sample"]) == 1 else f"### Example {number}"
        examples.append(f"{heading}\n\nInput:\n\n{text_block(case['stdin'])}\n\nOutput:\n\n{text_block(case['stdout'])}\n")
    if len(cases["sample"]) > 1:
        examples.insert(0, "## Examples\n")
    return statement + "\n" + "\n".join(examples)


def export_notebook(folder: Path, slot, draft, meta, challenge, statement) -> str:
    expected = slot["result"]["expected"]
    meta["files"]["editorial"] = "editorial.md"
    write(folder / "reference/solution.py", CELL_SEPARATOR.join(c.rstrip() for c in draft.cells).lstrip() + "\n")
    write_json(folder / "reference/solution.ipynb", {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}},
        "cells": [{"cell_type": "code", "id": f"cell-{i}", "metadata": {}, "execution_count": None, "outputs": [],
                   "source": cell.rstrip().splitlines(keepends=True)} for i, cell in enumerate(draft.cells, 1)],
    })
    for dataset in draft.datasets:
        write(folder / "data" / dataset.name, dataset.visible_csv.strip() + "\n")
        write(folder / "starter" / dataset.name, dataset.visible_csv.strip() + "\n")
    names = [o.name for o in draft.outputs]
    challenge["engine"]["extract"] = names
    challenge["grading"]["abs_tol"] = NOTEBOOK_TOL
    rules = [rule for rule in challenge["rubric"] if rule["id"] == "runs"][:1]
    marks, extra = divmod(100 - sum(r["marks"] for r in rules), len(names))
    for index, output in enumerate(draft.outputs):
        rule = {"id": output.name, "label": output.name, "marks": marks + (index < extra), "depends_on": ["runs"]}
        value = expected[output.name]
        if output.kind == "table":
            write(folder / "expected" / f"{output.name}.csv", value["csv"])
            rule.update(check="is_true", fact=f"nb.{output.name}.matches")
        elif isinstance(value["value"], float):
            rule.update(check="tolerance", fact=f"nb.{output.name}", expected=value["value"], tolerance=NOTEBOOK_TOL)
        else:
            rule.update(check="exact", fact=f"nb.{output.name}", expected=value["value"])
        rules.append(rule)
    challenge["rubric"] = rules
    return statement


def export_sql(folder: Path, slot, draft, meta, challenge, statement) -> str:
    result = slot["result"]
    challenge["grading"]["ordered_rows"] = draft.ordered
    write(folder / "reference/solution.sql", draft.solution.strip() + "\n")
    for table in draft.tables:
        write(folder / "starter" / f"{table.name}.csv", table.sample_csv.strip() + "\n")
        write(folder / "datasets/sample" / f"{table.name}.csv", table.sample_csv.strip() + "\n")
        write(folder / "datasets/hidden" / f"{table.name}.csv", table.hidden_csv.strip() + "\n")
    for name, key in (("sample", "expected_sample"), ("hidden", "expected_hidden")):
        write(folder / "expected" / f"{name}.csv", rows_csv(result[key]["columns"], result[key]["rows"]))
    sample = result["expected_sample"]
    shown = "first rows" if len(sample["rows"]) > 3 else "rows"
    return (statement + f"\n## Example\n\nOn the sample data, the {shown} of the result are:\n\n"
            + text_block(result_table(sample["columns"], sample["rows"][:3])) + "\n\n"
            "Your query is also run on a larger hidden dataset with the same tables. It runs in DuckDB, so "
            "standard SQL works: `JOIN`, `GROUP BY`, `HAVING`, `ORDER BY`, window functions and `WITH`.\n")


def export_manual(folder: Path, slot, draft, statement) -> str:
    criteria = [{
        "id": c.id, "rubric": c.rubric,
        "checks": [{"id": f"{c.id}.{k.id}", "earns": k.earns, "not_enough": k.not_enough} for k in c.checks],
    } for c in draft.criteria]
    write_yaml(folder / "marking.yaml", {
        "version": 1, "status": "draft",
        "note": f"Generated by {(slot['result'] or {}).get('model', 'gpt-oss')}. The checks and example scores "
                "are not yet reviewed by a person.",
        "criteria": criteria,
        "examples": [{"label": e.label, "answer": e.answer, "found": e.found} for e in draft.examples],
    })
    return statement + "\n## Reviewer rubric\n\n" + "".join(f"- {c['rubric']}\n" for c in criteria)


# ---------------------------------------------------------------- items


def references(slot, pack) -> list[dict]:
    used = set(slot["spec"].get("passages") or [])
    seen, refs = set(), []
    for passage in pack["passages"]:
        if passage["id"] in used and passage["url"] and passage["url"] not in seen:
            seen.add(passage["url"])
            refs.append({"name": passage["title"] or passage["unit"], "url": passage["url"]})
    return refs


def sources(slot, pack) -> list[dict]:
    used = set(slot["spec"].get("passages") or [])
    return [{"unit": p["unit"], "file": p["file"], "lines": [p["start"], p["end"]], "title": p["title"],
             "url": p["url"], "licence": p["licence"], "sha256": hashlib.sha256(p["text"].encode()).hexdigest()}
            for p in pack["passages"] if p["id"] in used]


def export_item(root: Path, slot: dict, pack: dict) -> tuple[dict, dict]:
    fmt = slot["format"]
    draft = DRAFTS[fmt].model_validate(slot["draft"])
    relative = Path(fmt, slot["id"]) if fmt in ("mcq", "manual") else Path(slot["id"])
    folder = root / relative
    refs = references(slot, pack)
    skill = f"{pack['track']}_{slug(pack['domain'])}"
    meta = template(fmt, "question.yaml")
    meta.update(id=slot["id"], title=draft.title, skill=skill, topic=pack["skill_id"], references=refs)
    statement = f"# {draft.title}\n\n{draft.statement.strip()}\n"
    spec_path = None
    if fmt == "mcq":
        statement = export_mcq(folder, slot, draft, meta, statement)
    elif fmt == "manual":
        statement = export_manual(folder, slot, draft, statement)
    else:
        challenge = template(fmt, "challenge.yaml")
        challenge.update(id=slot["id"], title=draft.title, difficulty=DIFFICULTY[slot["level"]],
                         summary=f"{pack['label']}: {slot['spec']['objective']}")
        exporter = {"code": export_code, "notebook": export_notebook, "sql": export_sql}[fmt]
        statement = exporter(folder, slot, draft, meta, challenge, statement)
        if fmt in ("code", "notebook"):
            write(folder / "editorial.md", draft.explanation.strip() + "\n")
        write_yaml(folder / "challenge.yaml", challenge)
        spec_path = (relative / "challenge.yaml").as_posix()
    write_yaml(folder / "question.yaml", meta)
    write(folder / "statement.md", statement)
    index_entry = {
        "id": slot["id"], "skill": skill, "topic": pack["skill_id"], "topic_name": pack["label"],
        "software": fmt, "spec": spec_path, "references": refs,
        "statement": (relative / "statement.md").as_posix(), "metadata": (relative / "question.yaml").as_posix(),
    }
    return index_entry, item_record(slot, pack, draft, statement, relative)


def solution_block(slot, draft) -> dict:
    fmt, result = slot["format"], slot["result"] or {}
    if fmt == "mcq":
        options, key = mcq_options(slot["id"], draft)
        why = {draft.correct: None, **{d.text: d.misconception for d in draft.distractors}}
        return {"options": [{**o, "misconception": why[o["text"]]} for o in options],
                "solution": {"correct_option_id": key, "explanation": draft.explanation,
                             "check_code": draft.check_code or None}}
    if fmt == "code":
        return {"solution": {"language": "python", "reference": draft.solution, "explanation": draft.explanation,
                             "cases": result.get("cases"), "wrong_solution": draft.wrong_solution}}
    if fmt == "notebook":
        return {"solution": {"cells": draft.cells, "explanation": draft.explanation,
                             "datasets": [d.model_dump() for d in draft.datasets],
                             "outputs": [o.model_dump() for o in draft.outputs],
                             "expected": result.get("expected")}}
    if fmt == "sql":
        return {"solution": {"query": draft.solution, "ordered": draft.ordered, "explanation": draft.explanation,
                             "tables": [t.model_dump() for t in draft.tables],
                             "expected_sample": result.get("expected_sample"),
                             "expected_hidden": result.get("expected_hidden")}}
    return {"solution": {"criteria": [c.model_dump() for c in draft.criteria],
                         "examples": [e.model_dump() for e in draft.examples]}}


VERIFICATION_KEYS = {"check_code_output", "blind_solves", "audit_correct", "wrong_solution_failed_cases",
                     "max_seconds", "grader_found", "review"}


def item_record(slot, pack, draft, statement_md, relative) -> dict:
    spec = slot["spec"]
    return {
        "id": slot["id"], "format": slot["format"], "level": slot["level"], "objective": spec["objective"],
        "cognitive_action": spec["cognitive_action"], "scenario": spec["scenario"],
        "status": slot["status"], "flags": slot["flags"] or [], "grounding": spec.get("grounding"),
        "title": draft.title, "statement": draft.statement, "statement_md": statement_md,
        **solution_block(slot, draft),
        "verification": {k: v for k, v in (slot["result"] or {}).items() if k in VERIFICATION_KEYS},
        "sources": sources(slot, pack), "bank_path": relative.as_posix(),
        "generation": {"model": (slot["result"] or {}).get("model"), "prompt_version": VERSION,
                       "attempts": slot["attempts"], "redesigns": slot.get("replacements") or 0},
    }


# ---------------------------------------------------------------- reports


def coverage(state: State, packs: dict) -> list[dict]:
    rows = []
    for key, pack in sorted(packs.items()):
        slots = state.slots(track=key[0], skills=[key[1]])
        plan = state.plan(*key) or {}
        levels = {}
        for level in LEVELS:
            in_level = [s for s in slots if s["level"] == level]
            levels[level] = {
                kind: {"target": target,
                       **{status: sum(s["status"] == status for s in in_level if s["kind"] == kind)
                          for status in ("approved", "needs_review", "failed")}}
                for kind, target in (("mcq", MCQS_PER_LEVEL), ("task", TASKS_PER_LEVEL[level]))
            }
        count = lambda *statuses: sum(s["status"] in statuses for s in slots)  # noqa: E731
        rows.append({
            "track": key[0], "skill_id": key[1], "label": pack["label"], "domain": pack["domain"],
            "grounding": pack["grounding"], "plan": plan.get("status", "not planned"), "target": 16,
            "approved": count("approved"), "needs_review": count("needs_review"), "failed": count("failed"),
            "in_progress": count("pending", "repairing", "verified", "replan"),
            "formats": sorted({s["format"] for s in slots}), "levels": levels,
        })
    return rows


def coverage_markdown(rows: list[dict]) -> str:
    total = lambda field: sum(r[field] for r in rows)  # noqa: E731
    lines = [
        "# Question bank coverage", "",
        f"{len(rows)} skills · target {total('target')} items · approved {total('approved')} · "
        f"needs review {total('needs_review')} · failed {total('failed')} · in progress {total('in_progress')}", "",
        "| Track | Skill | Grounding | Plan | Approved | Review | Failed | In progress | Task formats |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for r in rows:
        formats = ", ".join(f for f in r["formats"] if f != "mcq")
        lines.append(f"| {r['track']} | {r['label']} (`{r['skill_id']}`) | {r['grounding']} | {r['plan']} | "
                     f"{r['approved']} | {r['needs_review']} | {r['failed']} | {r['in_progress']} | {formats} |")
    return "\n".join(lines) + "\n"


def export_all(state: State, packs: dict, out: Path, log=print) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".export-", dir=out) as scratch:
        stage = Path(scratch)
        index, everything, review, gaps = [], [], [], []
        for key, pack in sorted(packs.items()):
            items = []
            for slot in state.slots(track=key[0], skills=[key[1]]):
                if slot["status"] in EXPORTED:
                    entry, record = export_item(stage / "bank", slot, pack)
                    index.append(entry)
                    items.append(record)
                    if slot["status"] == "needs_review":
                        review.append([slot["id"], key[0], key[1], slot["level"], slot["format"],
                                       " ".join(slot["flags"] or []), entry["statement"]])
                elif slot["status"] == "failed":
                    gaps.append([slot["id"], key[0], key[1], slot["level"], slot["format"],
                                 " | ".join(slot["defects"] or [])])
            plan = state.plan(*key)
            write_json(stage / "json" / key[0] / f"{key[1]}.json", {
                "track": key[0], "skill_id": key[1], "label": pack["label"], "domain": pack["domain"],
                "description": pack["description"], "grounding": pack["grounding"],
                "objectives": {level: (json.loads(plan["plan"])[level]["objectives"] if plan and plan["plan"] else [])
                               for level in LEVELS},
                "items": items,
            })
            everything += items
        write_json(stage / "bank" / "index.json", index)
        write(stage / "json" / "all.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in everything))
        rows = coverage(state, packs)
        write_json(stage / "reports" / "coverage.json", rows)
        write(stage / "reports" / "coverage.md", coverage_markdown(rows))
        for name, header, data in (
            ("review-queue.csv", ["id", "track", "skill_id", "level", "format", "flags", "statement"], review),
            ("gaps.csv", ["id", "track", "skill_id", "level", "format", "defects"], gaps),
        ):
            buffer = io.StringIO()
            csv.writer(buffer, lineterminator="\n").writerows([header, *data])
            write(stage / "reports" / name, buffer.getvalue())
        for part in ("bank", "json", "reports"):
            if (out / part).exists():
                shutil.rmtree(out / part)
            (stage / part).rename(out / part)
    log(f"Exported {len(index)} items ({len(review)} need review, {len(gaps)} failed) to {out}")
    return {"items": len(index), "needs_review": len(review), "failed": len(gaps)}

