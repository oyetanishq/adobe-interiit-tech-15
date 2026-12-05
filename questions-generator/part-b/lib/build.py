"""Loads a case, validates every chapter and writes the task folders append_practicals.py reads.

A case folder holds:

    case.yaml          id, title, topic, intro, the tables' descriptions
    world.py           build(variant) -> {table: world.Table} for variant "sample" and "hidden"
    chapters/NN.yaml   one SQL practical each (docs/assessment/sql-game/sql-story-questions.md, section 4)
    written.json       rung-2 written items for append_written.py (optional)

Task folders go to questions-generator/part-b/out/<id>/ in the question generator's bank layout.
"""

from __future__ import annotations

import csv
import importlib.util
import io
import shutil
from pathlib import Path
from typing import Any

import yaml

from api.stories import fingerprint

from . import validate

HERE = Path(__file__).resolve().parents[1]
CASES = HERE / "cases"
OUT = HERE / "out"
DIFFICULTY = {1: "beginner", 2: "beginner-intermediate", 3: "intermediate"}
# a chapter's concepts as the case room labels them (docs/assessment/sql-game/sql-case-room.md), e.g. "CTE + LAG"
CONCEPT_LABEL = {
    "where": "WHERE", "order_by": "ORDER BY", "limit": "LIMIT", "group_by": "GROUP BY", "having": "HAVING",
    "join": "JOIN", "join3": "3-table JOIN", "left_join": "LEFT JOIN", "anti_join": "Anti-join", "subquery": "Subquery",
    "count_distinct": "COUNT DISTINCT", "exists": "EXISTS", "cte": "CTE", "lag": "LAG", "rank": "RANK",
    "row_number": "ROW_NUMBER", "case": "CASE",
}
# the case block every chapter carries (server only: api/stories.room reads it and gates what it reveals)
CASE_KEYS = ("intro_md", "setting", "brief", "tables", "people", "board", "verdict")
VARIANTS = ("sample", "hidden")
FOOTER = (
    "Your query runs in DuckDB, which speaks standard SQL: `JOIN`, `GROUP BY`, `HAVING`, subqueries, `WITH` and "
    "window functions all work. Write one `SELECT` statement. It is also run on a hidden dataset: the same tables "
    "and the same story, with different background rows, so the query has to work on the data, not on the "
    "answer you saw."
)


def load_case(case: str) -> dict[str, Any]:
    root = CASES / case
    meta = yaml.safe_load((root / "case.yaml").read_text(encoding="utf-8"))
    spec = importlib.util.spec_from_file_location(f"case_{case}", root / "world.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    chapters = [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted((root / "chapters").glob("*.yaml"))]
    worlds = {v: mod.build(v) for v in VARIANTS}
    return {"root": root, "meta": meta, "chapters": chapters, "worlds": worlds}


def check(case: str, only: set[int] | None = None) -> tuple[dict[str, Any], list[validate.Checked], bool]:
    c = load_case(case)
    out = []
    for ch in c["chapters"]:
        if only and ch["chapter"] not in only:
            continue
        tables = ch["tables"]
        missing = [t for t in tables if t not in c["worlds"]["sample"]]
        if missing:
            chk = validate.Checked(ch, [f"unknown tables {missing}"])
        else:
            worlds = {v: {t: c["worlds"][v][t] for t in tables} for v in VARIANTS}
            cons = {v: validate.connect(worlds[v]) for v in VARIANTS}
            chk = validate.check_chapter(ch, cons, worlds)
        out.append(chk)
    ids = [ch["id"] for ch in c["chapters"]]
    dup = {i for i in ids if ids.count(i) > 1}
    ok = validate.report(out)
    size = {v: sum(len(t.csv()) for t in c["worlds"][v].values()) for v in VARIANTS}
    print(f"   data: sample {size['sample'] // 1024} KB, hidden {size['hidden'] // 1024} KB")
    if dup:
        print(f"FAIL duplicate chapter ids {sorted(dup)}")
        ok = False
    for err in validate.case_errors(c["meta"], c["chapters"], c["worlds"]["sample"]):
        print(f"FAIL case: {err}")
        ok = False
    if sum(size.values()) > 1_500_000:
        print("FAIL the case's data is over 1.5 MB (the grader allows 4 MB a job; keep plenty of room)")
        ok = False
    return c, out, ok


# ----------------------------------------------------------------------------------------- folders

def _md_table(columns: list[str], rows: list[list[Any]]) -> str:
    def esc(v: Any) -> str:
        return "*NULL*" if v is None or v == "" else str(v).replace("|", "\\|")
    head = "| " + " | ".join(columns) + " |\n|" + "---|" * len(columns) + "\n"
    return head + "".join("| " + " | ".join(esc(v) for v in r) + " |\n" for r in rows)


def _schema(meta: dict[str, Any], table: str, world_table: Any, types: dict[str, str]) -> str:
    info = meta["tables"][table]
    lines = [f"**`{table}`**: {info['about'].strip()} ({len(world_table.rows)} rows in the sample)\n"]
    lines.append("| Column | Type | Meaning |\n|---|---|---|")
    for col in world_table.columns:
        lines.append(f"| `{col}` | {types.get(col, '')} | {info['columns'].get(col, '')} |")
    lines.append("\nFirst rows:\n")
    lines.append(_md_table(world_table.columns, world_table.rows[:3]))
    return "\n".join(lines)


def statement(c: dict[str, Any], ch: dict[str, Any]) -> str:
    meta = c["meta"]
    total = len(c["chapters"])
    con = validate.connect({t: c["worlds"]["sample"][t] for t in ch["tables"]})
    parts = [
        f"# {ch['title']}\n",
        f"> **{meta['title']}**, chapter {ch['chapter']} of {total}\n",
        "## The case so far\n",
        (ch.get("recap_md") or meta["intro_md"]).strip() + "\n",
        "## What's happening\n",
        ch["story_md"].strip() + "\n",
        "## Your task\n",
        ch["task_md"].strip() + "\n",
        "**Return exactly these columns:** " + ", ".join(f"`{x}`" for x in ch["columns"]) + ".  ",
        ("**Row order matters:** sort as the task says." if ch.get("ordered_rows") else "**Row order:** any order is fine."),
        "\n## Tables\n",
    ]
    for t in ch["tables"]:
        types = {r[0]: r[1] for r in con.execute(f'DESCRIBE "{t}"').fetchall()}
        parts.append(_schema(meta, t, c["worlds"]["sample"][t], types))
    parts.append(FOOTER + "\n")
    return "\n".join(parts)


def editorial(ch: dict[str, Any]) -> str:
    traps = "\n".join(f"- **{t['why']}**" + (f": {t['explain'].strip()}" if t.get("explain") else "") for t in ch["traps"])
    return (
        f"# {ch['title']}: how it's solved\n\n{ch.get('editorial_md', '').strip()}\n\n"
        f"```sql\n{ch['reference'].strip()}\n```\n\n## Common mistakes this chapter catches\n\n{traps}\n\n"
        f"## What it reveals\n\n{ch['clue'].strip()}\n"
    )


def _csv(r: validate.Result) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(r.columns)
    for row in r.rows:
        w.writerow(["" if v is None else v for v in row])
    return buf.getvalue()


def concept_label(ch: dict[str, Any]) -> str:
    return ch.get("concept_label") or " + ".join(CONCEPT_LABEL.get(x, x.replace("_", " ").upper()) for x in ch.get("concepts") or [])


def story(c: dict[str, Any], ch: dict[str, Any]) -> dict[str, Any]:
    """The question's `story`: its place in the case and its text for the case room (public, bank.STORY_PUBLIC);
    the clue, hints, traps and the case block stay on the server."""
    meta = c["meta"]
    con = validate.connect({t: c["worlds"]["sample"][t] for t in ch["tables"]})
    traps = []
    for t in ch.get("traps") or []:  # recognised by its sample result, when the grader shows all of it
        r = validate.run(con, t["sql"])
        if not r.error:
            traps.append({"why": t["why"].strip(), **fingerprint(r.columns, r.rows)})
    return {
        "case_id": meta["id"],
        "case_title": meta["title"],
        "chapter": ch["chapter"],
        "chapters": len(c["chapters"]),
        "story_md": ch["story_md"].strip(),
        "task_md": ch["task_md"].strip(),
        "columns": list(ch["columns"]),
        "ordered_rows": bool(ch.get("ordered_rows")),
        "tables": list(ch["tables"]),
        "concepts": list(ch.get("concepts") or []),
        "concept_label": concept_label(ch),
        "clue": ch["clue"].strip(),
        "clue_title": (ch.get("clue_title") or "").strip(),
        "clue_note": (ch.get("clue_note") or "").strip(),
        "hints": [h.strip() for h in ch["hints"]],
        "traps": traps,
        "case": {k: meta[k] for k in CASE_KEYS if k in meta},
    }


def write_folder(c: dict[str, Any], chk: validate.Checked) -> Path:
    ch = chk.chapter
    meta = c["meta"]
    skill, topic = meta["topic_id"].split(".", 1)
    folder = OUT / ch["id"]
    if folder.exists():
        shutil.rmtree(folder)
    for sub in ("datasets/sample", "datasets/hidden", "expected", "reference", "starter"):
        (folder / sub).mkdir(parents=True)
    for v in VARIANTS:
        for t in ch["tables"]:
            (folder / "datasets" / v / f"{t}.csv").write_text(c["worlds"][v][t].csv(), encoding="utf-8")
        (folder / "expected" / f"{v}.csv").write_text(_csv(chk.results[v]), encoding="utf-8")
    for t in ch["tables"]:
        (folder / "starter" / f"{t}.csv").write_text(c["worlds"]["sample"][t].csv(), encoding="utf-8")
    (folder / "reference" / "solution.sql").write_text(ch["reference"].strip() + "\n", encoding="utf-8")
    (folder / "statement.md").write_text(statement(c, ch), encoding="utf-8")
    (folder / "editorial.md").write_text(editorial(ch), encoding="utf-8")
    question = {
        "id": ch["id"],
        "type": "sql",
        "version": 1,
        "title": ch["title"],
        "skill": skill,
        "topic": topic,
        "software": "sql",
        "module_id": ch["module_id"],
        "objective": ch["objective"],
        "cognitive_action": ch["cognitive_action"],
        "references": [],
        "story": story(c, ch),
        "files": {"statement": "statement.md", "challenge": "challenge.yaml", "solution": "reference/solution.sql"},
    }
    challenge = {
        "id": ch["id"],
        "version": 1,
        "title": ch["title"],
        "discipline": "computational",
        "software": "sql",
        "difficulty": DIFFICULTY[ch["level"]],
        "summary": f"{meta['title']}, chapter {ch['chapter']}: {ch['objective']}",
        "submission": {"formats": [".sql"], "max_size_mb": 1},
        "facts": "sql.result",
        "engine": {"time_limit_s": 5, "memory_mb": 1024, "max_rows": 1000},
        "grading": validate.grading_opts(ch),
        "rubric": [
            {"id": "runs", "label": "Query runs", "marks": 10, "check": "is_true", "fact": "sql.runs"},
            {"id": "columns", "label": "Right columns", "marks": 20, "check": "is_true", "fact": "sql.columns", "depends_on": ["runs"]},
            {"id": "rows", "label": "Right rows (sample and hidden data)", "marks": 70, "check": "fraction", "fact": "sql.rows", "depends_on": ["runs"]},
        ],
    }
    (folder / "question.yaml").write_text(yaml.safe_dump(question, sort_keys=False, allow_unicode=True), encoding="utf-8")
    (folder / "challenge.yaml").write_text(yaml.safe_dump(challenge, sort_keys=False, allow_unicode=True), encoding="utf-8")
    # the level is read from the id's "-l<level>-" part by questions_to_seed; make sure they agree
    assert f"-l{ch['level']}-" in ch["id"], ch["id"]
    return folder


def build(case: str) -> list[Path]:
    c, checked, ok = check(case)
    if not ok:
        raise SystemExit(f"{case}: validation failed; no folders written")
    return [write_folder(c, chk) for chk in checked]
