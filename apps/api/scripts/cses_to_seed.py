"""CSES Problem Set → graded coding practicals in the question seed (data/seed/questions/cses.jsonl).

Reads the CSES export in the question generator's bank layout (questions-for-kb/bank/dsa/<topic>/<id>-<slug>/ with
question.yaml, statement.md, editorial.md, solution.cpp, assets/ and tests/{sample,basic}/N.in|N.out) and writes one
seed record per problem, in the same shape as scripts/questions_to_seed.py, so the API and the grader load it like
any other practical (docs/question-bank.md).

- Only problems the grader can check: output compared exactly, or numbers within a tolerance (`checker: exact` or
  `float`). Problems that need their own checker program or are interactive are left out.
- Each CSES category goes to one of the SDE "Data structures and algorithms" topics (CATEGORY below); graph problems
  about shortest paths and spanning trees go to that topic instead (SHORTEST_PATHS).
- Every sample test, and the 10 smallest hidden tests (by input size), so grading stays quick and the seed small.
- C++ and Python. The time limits are CSES's own, set for C++; the statement says Python may be too slow.
- Numbers rounded to p decimals are accepted within 2·10^-p (one step in the last place either way).
- Images in a statement are embedded in it (data: URLs), as the app has no other way to serve them.
- A problem keeps its version while its content is unchanged; a changed one gets version + 1.

    uv run python scripts/cses_to_seed.py                     # ../adobe-final-boss/questions-for-kb/bank
    uv run python scripts/cses_to_seed.py --bank DIR --out DIR
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from questions_to_seed import content_hash  # noqa: E402 - the same hash, so versions mean the same thing

ROOT = Path(__file__).resolve().parents[3]
BANK = ROOT.parent / "adobe-final-boss" / "questions-for-kb" / "bank"
OUT = ROOT / "data" / "seed" / "questions"
FILE = "cses.jsonl"

SKILL = "sde_data_structures_and_algorithms"
TOPIC_NAMES = {
    "sorting_and_searching": "Sorting and searching",
    "dynamic_programming": "Memoization and dynamic programming",
    "trees_and_traversals": "Trees, traversals and binary search trees",
    "graph_traversal": "Graphs, DFS and BFS",
    "shortest_paths_and_mst": "Shortest paths and minimum spanning trees",
    "tries_and_string_search": "Tries, pattern search and compression",
    "number_theory_and_puzzles": "Number theory and math puzzles",
    "competitive_programming_practice": "Problem solving: competitive programming and interview practice",
}
CATEGORY = {
    "Sorting and Searching": "sorting_and_searching",
    "Sliding Window Problems": "sorting_and_searching",
    "Dynamic Programming": "dynamic_programming",
    "Tree Algorithms": "trees_and_traversals",
    "Graph Algorithms": "graph_traversal",
    "Advanced Graph Problems": "graph_traversal",
    "String Algorithms": "tries_and_string_search",
    "Mathematics": "number_theory_and_puzzles",
    "Counting Problems": "number_theory_and_puzzles",
    "Introductory Problems": "competitive_programming_practice",
    "Range Queries": "competitive_programming_practice",
    "Geometry": "competitive_programming_practice",
    "Bitwise Operations": "competitive_programming_practice",
    "Construction Problems": "competitive_programming_practice",
    "Advanced Techniques": "competitive_programming_practice",
    "Additional Problems I": "competitive_programming_practice",
    "Additional Problems II": "competitive_programming_practice",
}
# graph problems that are about shortest paths or spanning trees (by CSES task title)
SHORTEST_PATHS = {
    "Shortest Routes I", "Shortest Routes II", "High Score", "Flight Discount", "Cycle Finding", "Flight Routes",
    "Investigation", "Road Reparation", "Road Construction",
}
SHORTEST_PATHS_TOPIC = "shortest_paths_and_mst"
LEVEL = {"easy": 1, "medium": 2, "hard": 3}
DIFFICULTY = {"easy": "beginner", "medium": "beginner-intermediate", "hard": "intermediate"}  # the grader's three
GRADABLE = {"exact", "float"}
HIDDEN_TESTS = 10
IMAGE = re.compile(r"!\[([^\]]*)\]\((assets/[^)\s]+)\)")
MIME = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif"}
PYTHON_NOTE = (
    "\n\n> You can answer in C++ or Python. The time limit is set for C++, so a Python answer may be too slow on the "
    "largest tests.\n"
)


def _embed_images(md: str, folder: Path) -> str:
    def one(m: re.Match[str]) -> str:
        p = folder / m.group(2)
        if not p.is_file() or p.suffix.lower() not in MIME:
            return m.group(0)
        return f"![{m.group(1)}](data:{MIME[p.suffix.lower()]};base64,{base64.b64encode(p.read_bytes()).decode('ascii')})"

    return IMAGE.sub(one, md)


def _tests(folder: Path, kind: str, limit: int | None) -> list[tuple[str, str]]:
    """(input, output) pairs; with a limit, the smallest inputs first, then kept in their own order."""
    d = folder / "tests" / kind
    pairs = [(p, p.with_suffix(".out")) for p in d.glob("*.in") if p.with_suffix(".out").is_file()]
    pairs.sort(key=lambda io: int(io[0].stem) if io[0].stem.isdigit() else 0)
    if limit is not None:
        keep = sorted(pairs, key=lambda io: io[0].stat().st_size)[:limit]
        pairs = [io for io in pairs if io in keep]
    return [(i.read_text(encoding="utf-8"), o.read_text(encoding="utf-8")) for i, o in pairs]


def _challenge(qid: str, title: str, q: dict[str, Any], topic_name: str) -> dict[str, Any]:
    spec = q["spec"]
    # answers rounded to p decimals can differ by one in the last place, so allow two
    tol = 2 * 10.0 ** -int(spec.get("float_precision", 6)) if spec["checker"] == "float" else 0.0
    return {
        "id": qid,
        "version": 1,
        "title": title,
        "discipline": "computational",
        "software": "code",
        "languages": ["cpp", "python"],
        "difficulty": DIFFICULTY[q["difficulty"]],
        "summary": f"{topic_name}: {title}",
        "submission": {"formats": [".cpp", ".py"], "max_size_mb": 1},
        "facts": "code.tests",
        "engine": {"std": "c++20", "time_limit_s": spec["time_limit_ms"] / 1000, "memory_mb": int(spec["memory_mb"]), "output_kb": 1024},
        "grading": {"abs_tol": tol, "rel_tol": tol},
        "rubric": [
            {"id": "compiles", "label": "Compiles", "marks": 10, "check": "is_true", "fact": "code.compiled"},
            {"id": "sample", "label": "Sample tests", "marks": 20, "check": "fraction", "fact": "tests.sample", "depends_on": ["compiles"]},
            {"id": "basic", "label": "Hidden tests", "marks": 70, "check": "fraction", "fact": "tests.basic", "depends_on": ["compiles"]},
        ],
    }


def record(folder: Path) -> dict[str, Any] | None:
    q = yaml.safe_load((folder / "question.yaml").read_text(encoding="utf-8"))
    if q.get("type") != "coding" or q["spec"].get("checker") not in GRADABLE:
        return None
    src = q["source"]
    title = str(q["title"])
    topic = SHORTEST_PATHS_TOPIC if title in SHORTEST_PATHS and src["category"] in ("Graph Algorithms", "Advanced Graph Problems") else CATEGORY[src["category"]]
    topic_name = TOPIC_NAMES[topic]
    qid = f"code-sde-cses-{src['id']}"
    reference = {"name": f"CSES Problem Set: {title}", "url": src["url"]}

    files: dict[str, str] = {}
    for kind, limit in (("sample", None), ("basic", HIDDEN_TESTS)):
        for n, (i, o) in enumerate(_tests(folder, kind, limit), start=1):
            files[f"cases/{kind}/{n}.in"] = i
            files[f"cases/{kind}/{n}.out"] = o
    if not any(k.startswith("cases/basic/") for k in files) or not any(k.startswith("cases/sample/") for k in files):
        return None  # nothing to grade against
    solution = (folder / "solution.cpp").read_text(encoding="utf-8") if (folder / "solution.cpp").is_file() else ""
    if "main(" in solution:  # a whole program (some editorials give only a fragment); never served to students
        files["reference/solution.cpp"] = solution
    editorial = (folder / "editorial.md").read_text(encoding="utf-8") if (folder / "editorial.md").is_file() else None
    if editorial:
        editorial = _embed_images(editorial, folder)
        files["editorial.md"] = editorial
    files["question.yaml"] = yaml.safe_dump(
        {
            "id": qid, "type": "coding", "version": 1, "title": title, "skill": SKILL, "topic": topic, "software": "code",
            "references": [reference],
            "files": {"statement": "statement.md", "editorial": "editorial.md", "challenge": "challenge.yaml", "solution": "reference/solution.cpp"},
        },
        sort_keys=False, allow_unicode=True,
    )

    out: dict[str, Any] = {
        "id": qid,
        "version": 1,
        "hash": "",
        "domain": "sde",
        "skill_id": SKILL,
        "topic_id": f"{SKILL}.{topic}",
        "topic_name": topic_name,
        "kind": "practical",
        "software": "code",
        "level": LEVEL[q["difficulty"]],
        "title": title,
        "statement_md": _embed_images((folder / "statement.md").read_text(encoding="utf-8"), folder).rstrip() + PYTHON_NOTE,
        "options": [],
        "difficulty": DIFFICULTY[q["difficulty"]],
        "languages": ["cpp", "python"],
        "answer": None,
        "marking": None,
        "editorial_md": editorial,
        "objective": f"Solve {title} within the time and memory limits",
        "cognitive_action": "apply",
        "references": [reference],
        "sources": [{"title": f"CSES Problem Set, task {src['id']}", "url": src["url"], "licence": src.get("licence", "CC BY-SA 4.0")}],
        "grading": {"challenge": _challenge(qid, title, q, topic_name), "files": files, "binary_files": {}},
    }
    return out



def convert(bank: Path, out: Path) -> dict[str, Any]:
    target = out / FILE
    before: dict[str, tuple[str, int]] = {}
    if target.is_file():
        for line in target.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                before[r["id"]] = (r["hash"], r["version"])
    rows: list[dict[str, Any]] = []
    skipped = Counter()
    for qy in sorted((bank / "dsa").rglob("question.yaml")):
        r = record(qy.parent)
        if r is None:
            skipped[yaml.safe_load(qy.read_text(encoding="utf-8"))["spec"].get("checker", "?")] += 1
            continue
        r["hash"] = content_hash(r)
        old = before.get(r["id"])
        r["version"] = 1 if old is None else old[1] if old[0] == r["hash"] else old[1] + 1
        r["grading"]["challenge"]["version"] = r["version"]
        rows.append(r)
    rows.sort(key=lambda r: int(r["id"].rsplit("-", 1)[1]))
    out.mkdir(parents=True, exist_ok=True)
    target.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows), encoding="utf-8")
    return {"written": len(rows), "skipped": dict(skipped), "by_topic": dict(Counter(r["topic_id"].split(".")[1] for r in rows)), "bytes": target.stat().st_size}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bank", type=Path, default=BANK)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    print(json.dumps(convert(args.bank, args.out), indent=1))


if __name__ == "__main__":
    main()
