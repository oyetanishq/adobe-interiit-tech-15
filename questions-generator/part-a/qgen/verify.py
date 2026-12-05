"""Stage 2 and 3 for one slot: draft, static checks, execution and independent solving.

Each check is a generator. It yields Need("llm", [requests]) or Need("run", [jobs]) and receives the
replies, so the driver can batch the needs of thousands of slots into a few vLLM and sandbox calls.
A Defect is a concrete problem with the draft; the next attempt gets it as repair feedback.
"""

import csv
import io
import json
import math
import random
import re
from dataclasses import dataclass

import yaml
from pydantic import BaseModel, ValidationError

from . import prompts
from .config import SOLVER_EFFORTS, TEMPLATES
from .schemas import (DRAFTS, CodeSolution, Grading, McqAnswer, NotebookSolution, OptionAudit, ReviewVerdict,
                      SqlSolution)

NUMERIC_TOL = 1e-4
SQL_TOL = 0.01
OUTPUTS_FILE = "__outputs__.json"


@dataclass
class Need:
    kind: str  # "llm" or "run"
    items: list


class Defect(Exception):
    def __init__(self, message: str, draft: dict | None = None):
        super().__init__(message)
        self.draft = draft


def code_time_limit() -> float:
    engine = yaml.safe_load((TEMPLATES / "code" / "challenge.yaml").read_text(encoding="utf-8"))["engine"]
    return float(engine["time_limit_s"])


# ---------------------------------------------------------------- parsing helpers


def describe_errors(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors()[:6]:
        where = ".".join(str(x) for x in error["loc"]) or "reply"
        parts.append(f"{where}: {error['msg']}")
    return "; ".join(parts)


def parse(model: type[BaseModel], reply: dict) -> BaseModel:
    text = (reply.get("text") or "").strip()
    if not text:
        raise Defect(f"the reply was empty (finish={reply.get('finish_reason')})")
    try:
        return model.model_validate_json(text)
    except ValidationError as exc:
        if reply.get("finish_reason") == "length":
            raise Defect("the reply was cut off at the token limit; write a shorter item") from exc
        raise Defect(f"the reply did not match the schema: {describe_errors(exc)}") from exc


def try_parse(model, reply):
    try:
        return parse(model, reply)
    except Defect:
        return None


def norm_text(text: str) -> str:
    return " ".join(str(text).casefold().split())


def norm_output(text: str) -> str:
    return "\n".join(line.rstrip() for line in str(text).strip("\n").split("\n")).rstrip()


def as_number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip().rstrip("%").replace(",", ""))
    except ValueError:
        return None


def close(a, b, tol: float) -> bool:
    x, y = as_number(a), as_number(b)
    if x is not None and y is not None:
        if math.isnan(x) or math.isnan(y):
            return False
        return abs(x - y) <= tol + 1e-9 * max(abs(x), abs(y))
    return norm_text(a) == norm_text(b)


def read_csv(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text.strip() + "\n")))


def tables_match(a: str, b: str, tol: float, ordered: bool = True) -> bool:
    rows_a, rows_b = read_csv(a), read_csv(b)
    if not rows_a or not rows_b or [norm_text(c) for c in rows_a[0]] != [norm_text(c) for c in rows_b[0]]:
        return False
    return rows_match(rows_a[1:], rows_b[1:], tol, ordered)


def rows_match(a: list, b: list, tol: float, ordered: bool) -> bool:
    if len(a) != len(b):
        return False
    if not ordered:
        key = lambda row: [str(c) for c in row]  # noqa: E731
        a, b = sorted(a, key=key), sorted(b, key=key)
    return all(len(x) == len(y) and all(close(p, q, tol) for p, q in zip(x, y)) for x, y in zip(a, b))


def short(text: str, limit: int = 240) -> str:
    text = str(text)
    return text if len(text) <= limit else text[:limit] + " …"


# ---------------------------------------------------------------- sandbox jobs


def py_job(script: str, stdin: str = "", files: dict | None = None, timeout: float = 10, collect=(),
           memory_mb: int = 1536) -> dict:
    return {"script": script, "stdin": stdin, "files": files or {}, "timeout": timeout,
            "collect": list(collect), "memory_mb": memory_mb}


NOTEBOOK_EXTRACT = '''

# ---- qgen: collect graded variables
def __qgen_collect(names):
    import json
    out = {}
    try:
        import pandas
    except ImportError:
        pandas = None
    for name in names:
        if name not in globals():
            out[name] = {"kind": "missing"}
            continue
        value = globals()[name]
        if pandas is not None and isinstance(value, pandas.DataFrame):
            out[name] = {"kind": "table", "csv": value.to_csv(index=False)}
            continue
        if getattr(value, "shape", None) == () and hasattr(value, "item"):
            value = value.item()
        if isinstance(value, (bool, int, float, str)):
            out[name] = {"kind": "value", "value": value}
        else:
            out[name] = {"kind": "other", "type": type(value).__name__}
    with open("__outputs__.json", "w") as handle:
        json.dump(out, handle)

__qgen_collect(%s)
'''

SQL_SCRIPT = '''
import datetime, decimal, json
import duckdb

con = duckdb.connect()
for name in %s:
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_csv_auto('{name}.csv', header=true)")
cursor = con.execute(open("query.sql").read())
columns = [d[0] for d in cursor.description]

def convert(value):
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (datetime.date, datetime.datetime, datetime.time)):
        return value.isoformat()
    if isinstance(value, (bool, int, float, str)) or value is None:
        return value
    return str(value)

rows = [[convert(v) for v in row] for row in cursor.fetchall()]
json.dump({"columns": columns, "rows": rows}, open("__outputs__.json", "w"))
'''

CELL_SEPARATOR = "\n\n# ── cell ──\n"


def notebook_job(cells: list[str], files: dict, names: list[str]) -> dict:
    script = CELL_SEPARATOR.join(cells) + NOTEBOOK_EXTRACT % repr(names)
    return py_job(script, files=files, timeout=60, collect=[OUTPUTS_FILE], memory_mb=3072)


def sql_job(query: str, tables: dict[str, str]) -> dict:
    files = {f"{name}.csv": text.strip() + "\n" for name, text in tables.items()}
    files["query.sql"] = query
    return py_job(SQL_SCRIPT % repr(list(tables)), files=files, timeout=30, collect=[OUTPUTS_FILE], memory_mb=3072)


def collected(result: dict) -> dict | None:
    if not result.get("ok") or OUTPUTS_FILE not in result.get("files", {}):
        return None
    try:
        return json.loads(result["files"][OUTPUTS_FILE])
    except ValueError:
        return None


def failure(result: dict) -> str:
    if result.get("timed_out"):
        return "time limit exceeded"
    return short(result.get("stderr") or result.get("error") or "no output", 400)


# ---------------------------------------------------------------- static checks

OPTION_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?\(?[A-D][).:]|^\s*-\s*\*\*[A-D]\*\*", re.MULTILINE)


def compiles(source: str, name: str):
    try:
        compile(source, name, "exec")
    except SyntaxError as exc:
        raise Defect(f"{name} has a syntax error on line {exc.lineno}: {exc.msg}") from exc


def check_csv_pair(name: str, first: str, second: str, max_rows: int):
    a, b = read_csv(first), read_csv(second)
    if len(a) < 2 or len(b) < 2:
        raise Defect(f"{name}: each CSV needs a header and at least one row")
    if a[0] != b[0]:
        raise Defect(f"{name}: the visible and hidden CSVs must have the same header")
    if any(len(row) != len(a[0]) for row in a + b):
        raise Defect(f"{name}: every CSV row must have as many fields as the header")
    if len(a) - 1 > max_rows or len(b) - 1 > max_rows * 2:
        raise Defect(f"{name}: keep the visible CSV within {max_rows} rows and the hidden one within {max_rows * 2}")


def static_check(fmt: str, draft) -> None:
    if fmt == "mcq":
        options = [draft.correct, *(d.text for d in draft.distractors)]
        if len({norm_text(o) for o in options}) != 4:
            raise Defect("the four options must be distinct")
        if OPTION_LINE.search(draft.statement):
            raise Defect("the statement lists options; put only the stem in statement")
        if len(draft.correct) > 15 and norm_text(draft.correct) in norm_text(draft.statement):
            raise Defect("the statement contains the text of the correct option")
        if draft.check_code.strip():
            compiles(draft.check_code, "check_code")
    elif fmt == "code":
        compiles(draft.solution, "solution")
        compiles(draft.wrong_solution, "wrong_solution")
        lowered = draft.statement.casefold()
        if "## input" not in lowered or "## output" not in lowered:
            raise Defect("the statement needs '## Input' and '## Output' sections")
        if any(not case.strip() or len(case) > 50_000 for case in draft.sample_inputs + draft.hidden_inputs):
            raise Defect("every input must be nonempty and under 50 KB")
    elif fmt == "notebook":
        for index, cell in enumerate(draft.cells, 1):
            compiles(cell, f"cell {index}")
        names = [o.name for o in draft.outputs]
        files = [d.name for d in draft.datasets]
        if len(set(names)) != len(names) or len(set(files)) != len(files):
            raise Defect("output names and dataset names must be unique")
        for dataset in draft.datasets:
            check_csv_pair(dataset.name, dataset.visible_csv, dataset.hidden_csv, 40)
        missing = [n for n in names + files if n not in draft.statement]
        if missing:
            raise Defect(f"the statement must name {', '.join(missing)}")
    elif fmt == "sql":
        names = [t.name for t in draft.tables]
        if len(set(names)) != len(names):
            raise Defect("table names must be unique")
        for table in draft.tables:
            check_csv_pair(table.name, table.sample_csv, table.hidden_csv, 30)
        if ";" in draft.solution.strip().rstrip(";"):
            raise Defect("the solution must be a single query")
        missing = [n for n in names if n not in draft.statement]
        if missing:
            raise Defect(f"the statement must describe the tables {', '.join(missing)}")
    elif fmt == "manual":
        ids = []
        for criterion in draft.criteria:
            checks = [c.id for c in criterion.checks]
            if len(set(checks)) != len(checks):
                raise Defect(f"criterion {criterion.id} repeats a check id")
            ids += [f"{criterion.id}.{c}" for c in checks]
        if len(set(c.id for c in draft.criteria)) != len(draft.criteria):
            raise Defect("criterion ids must be unique")
        labels = {e.label: e for e in draft.examples}
        if set(labels) != {"strong", "middle", "weak"}:
            raise Defect("give exactly one strong, one middle and one weak example")
        for example in draft.examples:
            unknown = set(example.found) - set(ids)
            if unknown or len(set(example.found)) != len(example.found):
                raise Defect(f"the {example.label} example lists unknown or repeated checks: {sorted(unknown)}")
        scores = {label: len(e.found) for label, e in labels.items()}
        if not scores["strong"] > scores["middle"] > scores["weak"]:
            raise Defect("example scores must fall strictly from strong to middle to weak")


# ---------------------------------------------------------------- independent confirmation


def confirm(solve, compare, what: str):
    """Ask independent solvers until one agrees with the reference.

    solve(index, effort) is a generator returning the solver's outputs, or None when the solver produced nothing
    usable (no reply, unparsable, or code that crashes). A solver failure never counts against the item.
    compare(outputs) returns a description of the first disagreement, or "" when the outputs agree.
    Returns flags: [] (first usable solver agreed), ["adjudicated"] (a later one agreed), ["unconfirmed"]
    (no solver produced anything usable; the reviewer decides). Raises a Defect when usable solvers disagree.
    """
    disagreements = []
    for index, effort in enumerate(SOLVER_EFFORTS, 1):
        outputs = yield from solve(index, effort)
        if outputs is None:
            continue
        problem = compare(outputs)
        if not problem:
            return ["adjudicated"] if disagreements else []
        disagreements.append(problem)
        if len(disagreements) == 2:
            break
    if not disagreements:
        return ["unconfirmed"]
    raise Defect(f"{len(disagreements)} independent {what} written from the statement disagree with the reference "
                 f"({disagreements[0]}). Either the reference is wrong or the statement is ambiguous: fix the "
                 "reference, or state the input format, output format, rounding and edge cases exactly.")


# ---------------------------------------------------------------- MCQ


def mcq_options(slot_id: str, draft) -> tuple[list[dict], str]:
    """Options in their exported order, and the key. The order is seeded by the slot id."""
    texts = [draft.correct, *(d.text for d in draft.distractors)]
    random.Random(slot_id).shuffle(texts)
    options = [{"id": letter, "text": text} for letter, text in zip("ABCD", texts)]
    return options, "ABCD"[texts.index(draft.correct)]


def verify_mcq(slot, draft):
    options, key = mcq_options(slot["id"], draft)
    result, flags = {"key": key}, []
    if draft.check_code.strip():
        [run] = yield Need("run", [py_job(draft.check_code, timeout=10)])
        if not run["ok"]:
            raise Defect(f"check_code failed: {failure(run)}")
        printed = run["stdout"].strip()
        result["check_code_output"] = printed
        if not close(printed, draft.correct, 1e-6):
            raise Defect(f"check_code prints {short(printed, 80)!r} but the correct option is "
                         f"{draft.correct!r}. Fix the computation or the key.")
    nonce = f"{slot['id']}-{slot['attempts']}"
    picks = []
    for round_number, effort in enumerate(SOLVER_EFFORTS[:2], 1):  # up to two rounds of two blind solves
        replies = yield Need("llm", [prompts.mcq_solve_request(draft.statement, options,
                                                               f"{nonce}-r{round_number}-solve{i}", effort)
                                     for i in (1, 2)])
        picks += [p.answer for p in (try_parse(McqAnswer, r) for r in replies) if p is not None]
        if len(picks) >= 2:
            break
    result["blind_solves"] = picks
    if picks and all(pick == key for pick in picks):
        return result, flags
    audit = None
    for attempt in (1, 2):
        [reply] = yield Need("llm", [prompts.mcq_audit_request(draft.statement, options, f"audit-{nonce}-{attempt}")])
        audit = try_parse(OptionAudit, reply)
        if audit is not None:
            break
    if audit is None:
        return result, ["unconfirmed"]
    correct = sorted({v.option for v in audit.verdicts if v.correct})
    result["audit_correct"] = correct
    if correct != [key]:
        raise Defect(f"blind solvers chose {picks}; an independent audit judged {correct or 'no option'} correct, "
                     f"but the key is {key}. Make the stem unambiguous so that only the correct option is right.")
    return result, ["audited"]


# ---------------------------------------------------------------- code


def mismatch_report(names, expected, actual) -> str:
    for name, want, got in zip(names, expected, actual):
        if norm_output(want) != norm_output(got):
            return f"on {name} the reference printed {short(want, 120)!r} but a solver printed {short(got, 120)!r}"
    return ""


def verify_code(slot, draft):
    seen, inputs, names = set(), [], []
    for group, cases in (("sample", draft.sample_inputs), ("hidden", draft.hidden_inputs)):
        for case in cases:
            text = case if case.endswith("\n") else case + "\n"
            if text in seen:
                continue
            seen.add(text)
            inputs.append(text)
            names.append(f"{group} input {sum(n.startswith(group) for n in names) + 1}")
    n_samples = sum(n.startswith("sample") for n in names)
    if n_samples == 0 or len(inputs) - n_samples < 5:
        raise Defect("give at least one sample input and five distinct hidden inputs")

    runs = yield Need("run", [py_job(draft.solution, stdin=i, timeout=10) for i in inputs])
    limit = code_time_limit()
    for name, run in zip(names, runs):
        if not run["ok"]:
            raise Defect(f"the reference solution fails on {name}: {failure(run)}")
        if not run["stdout"].strip():
            raise Defect(f"the reference solution prints nothing on {name}")
        if run["seconds"] > limit:
            raise Defect(f"the reference takes {run['seconds']:.2f}s on {name}; the limit is {limit}s. Use smaller inputs.")
    expected = [run["stdout"] for run in runs]
    samples = [{"input": i, "output": o} for i, o in zip(inputs[:n_samples], expected[:n_samples])]

    def solve(index, effort):
        [reply] = yield Need("llm", [prompts.code_solve_request(
            draft.statement, samples, f"{slot['id']}-{slot['attempts']}-solve{index}", effort)])
        solution = try_parse(CodeSolution, reply)
        if solution is None:
            return None
        try:
            compile(solution.solution, "solver", "exec")
        except SyntaxError:
            return None
        outs = yield Need("run", [py_job(solution.solution, stdin=i, timeout=10) for i in inputs])
        if not all(o["ok"] for o in outs[:n_samples]):
            return None  # crashes on the public examples: a broken solver, not evidence about the item
        return [o["stdout"] if o["ok"] else f"<error: {failure(o)}>" for o in outs]

    flags = yield from confirm(solve, lambda outs: mismatch_report(names, expected, outs), "solutions")

    hidden = list(zip(names, inputs, expected))[n_samples:]
    wrong = yield Need("run", [py_job(draft.wrong_solution, stdin=i, timeout=10) for _, i, _ in hidden])
    caught = sum(not run["ok"] or norm_output(run["stdout"]) != norm_output(want)
                 for run, (_, _, want) in zip(wrong, hidden))
    if caught == 0:
        raise Defect("the hidden inputs do not catch wrong_solution; add hidden inputs that expose its mistake")
    cases = {
        "sample": [{"stdin": i, "stdout": o} for i, o in zip(inputs[:n_samples], expected[:n_samples])],
        "hidden": [{"stdin": i, "stdout": o} for _, i, o in hidden],
    }
    return {"cases": cases, "wrong_solution_failed_cases": caught,
            "max_seconds": max(r["seconds"] for r in runs)}, flags


# ---------------------------------------------------------------- notebook


def notebook_outputs(result: dict, declared: dict[str, str], where: str) -> dict:
    data = collected(result)
    if data is None:
        raise Defect(f"the reference notebook fails on the {where} data: {failure(result)}")
    for name, kind in declared.items():
        got = data.get(name, {"kind": "missing"})
        if got["kind"] == "missing":
            raise Defect(f"the reference notebook does not define {name}")
        if got["kind"] != kind:
            raise Defect(f"{name} should be a {'pandas DataFrame' if kind == 'table' else 'number, string or bool'} "
                         f"but is {got.get('type', got['kind'])}")
        if kind == "table" and len(read_csv(got["csv"])) < 2:
            raise Defect(f"the table {name} is empty on the {where} data")
        if kind == "value" and isinstance(got["value"], float) and not math.isfinite(got["value"]):
            raise Defect(f"{name} is not a finite number on the {where} data")
    return data


def notebook_mismatches(expected: dict, actual: dict) -> list[str]:
    wrong = []
    for name, want in expected.items():
        got = actual.get(name, {})
        if got.get("kind") != want["kind"]:
            wrong.append(name)
        elif want["kind"] == "table" and not tables_match(want["csv"], got["csv"], NUMERIC_TOL):
            wrong.append(name)
        elif want["kind"] == "value" and not close(want["value"], got["value"], NUMERIC_TOL):
            wrong.append(name)
    return wrong


def verify_notebook(slot, draft):
    declared = {o.name: o.kind for o in draft.outputs}
    names = list(declared)
    visible = {d.name: d.visible_csv.strip() + "\n" for d in draft.datasets}
    hidden = {d.name: d.hidden_csv.strip() + "\n" for d in draft.datasets}
    runs = yield Need("run", [notebook_job(draft.cells, visible, names), notebook_job(draft.cells, hidden, names)])
    expected = notebook_outputs(runs[0], declared, "visible")
    expected_hidden = notebook_outputs(runs[1], declared, "hidden")

    def solve(index, effort):
        [reply] = yield Need("llm", [prompts.notebook_solve_request(
            draft.statement, visible, names, f"{slot['id']}-{slot['attempts']}-solve{index}", effort)])
        solution = try_parse(NotebookSolution, reply)
        if solution is None:
            return None
        outs = yield Need("run", [notebook_job(solution.cells, visible, names),
                                  notebook_job(solution.cells, hidden, names)])
        got = [collected(o) for o in outs]
        return None if None in got else got  # a notebook that crashes is a broken solver

    def compare(got):
        wrong = sorted(set(notebook_mismatches(expected, got[0]) + notebook_mismatches(expected_hidden, got[1])))
        return f"they compute different values for {', '.join(wrong)}" if wrong else ""

    flags = yield from confirm(solve, compare, "notebooks")
    return {"expected": expected, "expected_hidden_data": expected_hidden}, flags


# ---------------------------------------------------------------- SQL


def sql_rows(result: dict, where: str) -> dict:
    data = collected(result)
    if data is None:
        raise Defect(f"the reference query fails on the {where} data: {failure(result)}")
    if not data["rows"]:
        raise Defect(f"the reference query returns no rows on the {where} data")
    return data


def sql_matches(want: dict, got: dict | None, ordered: bool) -> bool:
    return (got is not None and [norm_text(c) for c in want["columns"]] == [norm_text(c) for c in got["columns"]]
            and rows_match(want["rows"], got["rows"], SQL_TOL, ordered))


def verify_sql(slot, draft):
    sample = {t.name: t.sample_csv for t in draft.tables}
    hidden = {t.name: t.hidden_csv for t in draft.tables}
    runs = yield Need("run", [sql_job(draft.solution, sample), sql_job(draft.solution, hidden)])
    expected = sql_rows(runs[0], "sample")
    expected_hidden = sql_rows(runs[1], "hidden")

    def solve(index, effort):
        [reply] = yield Need("llm", [prompts.sql_solve_request(
            draft.statement, sample, f"{slot['id']}-{slot['attempts']}-solve{index}", effort)])
        solution = try_parse(SqlSolution, reply)
        if solution is None:
            return None
        outs = yield Need("run", [sql_job(solution.query, sample), sql_job(solution.query, hidden)])
        got = [collected(o) for o in outs]
        return None if None in got else got

    def compare(got):
        same = sql_matches(expected, got[0], draft.ordered) and sql_matches(expected_hidden, got[1], draft.ordered)
        return "" if same else "they return different rows or columns"

    flags = yield from confirm(solve, compare, "queries")
    return {"expected_sample": expected, "expected_hidden": expected_hidden}, flags


# ---------------------------------------------------------------- written


def verify_manual(slot, draft):
    criteria = [c.model_dump() for c in draft.criteria]
    graded, problems = {}, []
    for example in draft.examples:
        grading = None
        for attempt, effort in enumerate(SOLVER_EFFORTS[:2], 1):
            request = prompts.grade_request(draft.statement, criteria, example.answer,
                                            f"{slot['id']}-{slot['attempts']}-{example.label}-{attempt}")
            request.reasoning = effort
            [reply] = yield Need("llm", [request])
            grading = try_parse(Grading, reply)
            if grading is not None:
                break
        if grading is None:
            return {}, ["unconfirmed"]
        found = {c.id for c in grading.checks if c.found}
        graded[example.label] = sorted(found)
        if len(found ^ set(example.found)) > 1:
            problems.append(f"for the {example.label} example a grader found {sorted(found)} but you listed "
                            f"{sorted(example.found)}")
    scores = {label: len(found) for label, found in graded.items()}
    if not scores["strong"] > scores["middle"] > scores["weak"]:
        problems.append(f"graded scores {scores} do not fall from strong to middle to weak")
    if problems:
        raise Defect("; ".join(problems) + ". Make the checks concrete and observable, and fix the found lists.")
    return {"grader_found": graded}, []


VERIFIERS = {"mcq": verify_mcq, "code": verify_code, "notebook": verify_notebook, "sql": verify_sql,
             "manual": verify_manual}


def process_slot(slot: dict, pack: dict):
    """Draft one slot (repairing the previous draft if there are defects) and verify it."""
    fmt = slot["format"]
    previous = slot["draft"] if slot["defects"] else None
    [reply] = yield Need("llm", [prompts.draft_request(slot, pack, previous, slot["defects"])])
    draft = parse(DRAFTS[fmt], reply)
    try:
        static_check(fmt, draft)
        result, flags = yield from VERIFIERS[fmt](slot, draft)
    except Defect as defect:
        defect.draft = draft.model_dump()
        raise
    return draft.model_dump(), result, flags


# ---------------------------------------------------------------- automatic review


def reviewer_view(slot: dict) -> dict:
    """What the reviewer sees: the item as the learner sees it, plus its key or solution."""
    draft, result, fmt = slot["draft"], slot["result"] or {}, slot["format"]
    view = {"title": draft["title"], "statement": draft["statement"]}
    if fmt == "mcq":
        model = DRAFTS["mcq"].model_validate(draft)
        options, key = mcq_options(slot["id"], model)
        view.update(options=options, key=key, explanation=draft["explanation"],
                    distractor_misconceptions=[d["misconception"] for d in draft["distractors"]])
    elif fmt == "code":
        cases = result.get("cases", {})
        view.update(reference_solution=draft["solution"], explanation=draft["explanation"],
                    examples=cases.get("sample", []), some_hidden_cases=cases.get("hidden", [])[:4])
    elif fmt == "notebook":
        view.update(datasets={d["name"]: d["visible_csv"] for d in draft["datasets"]},
                    reference_cells=draft["cells"], graded_outputs=draft["outputs"],
                    expected=result.get("expected"), explanation=draft["explanation"])
    elif fmt == "sql":
        view.update(tables={t["name"]: t["sample_csv"] for t in draft["tables"]}, reference_query=draft["solution"],
                    expected_sample_result=result.get("expected_sample"), explanation=draft["explanation"])
    else:
        view.update(criteria=draft["criteria"], example_answers=draft["examples"])
    return view


def review_slot(slot: dict, pack: dict):
    """The automatic reviewer: publishable as is, or a Defect listing what to fix."""
    verdict = None
    for attempt in (1, 2):
        [reply] = yield Need("llm", [prompts.review_request(slot, pack, reviewer_view(slot),
                                                            f"review-{slot['id']}-{slot['attempts']}-{attempt}")])
        verdict = try_parse(ReviewVerdict, reply)
        if verdict is not None:
            break
    if verdict is None:
        raise Defect("the automatic reviewer could not assess the item; make it clearer and more self-contained")
    if not verdict.passed or ("unconfirmed" in (slot["flags"] or []) and verdict.issues):
        failed = [name for name in ("aligned", "level_appropriate", "unambiguous", "answer_correct", "learner_ready")
                  if not getattr(verdict, name)]
        issues = "; ".join(verdict.issues) or "no details given"
        raise Defect(f"the reviewer rejected the item ({', '.join(failed) or 'issues found'}): {issues}")
    return verdict.model_dump()
