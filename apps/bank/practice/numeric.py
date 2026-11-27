"""Export the bank's numerical and offline programming exercises."""

from __future__ import annotations

import ast
import csv
import itertools
import math
import random
from dataclasses import dataclass
from pathlib import Path

import yaml

MATH = {name: getattr(math, name) for name in ("ceil", "floor", "exp", "log", "sqrt")}
MATH.update(min=min, max=max, abs=abs, pow=pow)
OPERATORS = {
    ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/",
    ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=",
    ast.Gt: ">", ast.GtE: ">=", ast.And: "&&", ast.Or: "||",
    ast.USub: "-", ast.Not: "!",
}
TASKS = (
    ("per-record", "Print the result for each record, in input order."),
    ("change", "Treat the records as consecutive readings. Print the current result minus the previous result for each step after the first record."),
    ("range", "Print the smallest and largest results, in that order."),
    ("first-maximum", "Print the one-based index of the first record tied with the maximum, then print the maximum. Treat results within the stated tolerance of the maximum as tied."),
    ("mean", "Print the arithmetic mean of the record results. Give each record equal weight."),
)
COVERAGE = ("Low and nominal", "Nominal and high", "Cross-range", "Endpoint")
GROUPS = {"sample": 20, "basic": 50, "edge": 20}


@dataclass(frozen=True)
class Exercise:
    topic: str
    result: str
    inputs: str
    assumptions: str
    expression: str
    source: str

    @property
    def fields(self):
        return [(name, label, int(low), int(high))
                for field in self.inputs.split(";")
                for name, label, low, high in [field.split(":")]]


def cpp(node: ast.AST) -> str:
    match node:
        case ast.Constant(value=value) if type(value) in (int, float):
            return repr(float(value))
        case ast.Name(id=name):
            return name
        case ast.BinOp(left=left, op=op, right=right):
            return f"({cpp(left)} {OPERATORS[type(op)]} {cpp(right)})"
        case ast.UnaryOp(op=op, operand=operand):
            return f"({OPERATORS[type(op)]}{cpp(operand)})"
        case ast.BoolOp(op=op, values=values):
            return "(" + f" {OPERATORS[type(op)]} ".join(map(cpp, values)) + ")"
        case ast.Compare(left=left, ops=ops, comparators=right):
            terms = [left, *right]
            return "(" + " && ".join(
                f"({cpp(a)} {OPERATORS[type(op)]} {cpp(b)})"
                for a, op, b in zip(terms, ops, right)
            ) + ")"
        case ast.IfExp(test=test, body=yes, orelse=no):
            return f"({cpp(test)} ? {cpp(yes)} : {cpp(no)})"
        case ast.Call(func=ast.Name(id=name), args=args, keywords=[]) if name in MATH:
            return "std::" + name + "(" + ", ".join(f"double({cpp(arg)})" for arg in args) + ")"
    raise ValueError(f"Unsupported expression {ast.dump(node)}")


def source_code(fields, expression: str, mode: int) -> str:
    names = ", ".join(f[0] for f in fields)
    reads = " >> ".join(f[0] for f in fields)
    outputs = (
        """    for (double value : results) std::cout << value << '\\n';""",
        """    for (int i = 1; i < count; ++i) {
        std::cout << results[i] - results[i - 1] << '\\n';
    }""",
        """    const auto [low, high] = std::minmax_element(results.begin(), results.end());
    std::cout << *low << ' ' << *high << '\\n';""",
        """    const double high = *std::max_element(results.begin(), results.end());
    const auto first = std::find_if(results.begin(), results.end(), [high](double value) {
        return std::abs(high - value) <= std::max(1e-7, std::abs(high) * 1e-9);
    });
    std::cout << first - results.begin() + 1 << ' ' << high << '\\n';""",
        """    std::cout << std::accumulate(results.begin(), results.end(), 0.0) / count << '\\n';""",
    )
    return f"""#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <vector>

int main() {{
    int count;
    if (!(std::cin >> count)) return 0;
    std::vector<double> results;
    results.reserve(count);
    for (int i = 0; i < count; ++i) {{
        double {names};
        std::cin >> {reads};
        results.push_back({expression});
    }}
    std::cout << std::setprecision(16);
{outputs[mode]}
    return 0;
}}
"""


def result_rows(records, evaluate, mode: int):
    results = [float(evaluate(record)) for record in records]
    if mode == 0:
        return [(result,) for result in results]
    if mode == 1:
        return [(current - previous,) for previous, current in itertools.pairwise(results)]
    if mode == 2:
        return [(min(results), max(results))]
    if mode == 3:
        highest = max(results)
        tolerance = max(1e-7, abs(highest) * 1e-9)
        first = next(i for i, value in enumerate(results, 1) if highest - value <= tolerance)
        return [(first, highest)]
    return [(sum(results) / len(results),)]


def input_domain(low: int, high: int, profile: int):
    span = high - low
    if profile == 0:
        return range(low, low + min(span, max(1, 2 * span // 3)) + 1)
    if profile == 1:
        return range(low + min(span, (span + 1) // 3), high + 1)
    if profile == 2:
        return range(low, high + 1)
    return tuple(sorted({low, (low + high) // 2, high}))


def records(domains, rng, count: int):
    return [{key: rng.choice(domain) for key, domain in domains.items()} for _ in range(count)]


def record_evaluator(exercise: Exercise):
    tree = ast.parse(exercise.expression, mode="eval")
    cpp(tree.body)  # Validate the expression grammar before running the authored formula.
    code = compile(tree, exercise.topic, "eval")

    def evaluate(row):
        return eval(code, {"__builtins__": {}, **MATH}, row)

    return evaluate


def cases(exercise: Exercise, mode: int, profile: int):
    fields = exercise.fields
    domains = {key: input_domain(low, high, profile) for key, _, low, high in fields}
    rng = random.Random(f"{exercise.topic}/{mode}/{profile}")
    evaluate = record_evaluator(exercise)
    minimum_count = 2 if mode == 1 else 1
    rows_by_case = {
        "sample/1": records(domains, rng, 3),
        "basic/1": records(domains, rng, 9),
        "basic/2": records(domains, rng, 120),
        "basic/3": records(domains, rng, 17),
        "edge/1": [{key: domain[0] for key, domain in domains.items()}] * minimum_count,
        "edge/2": [{key: domain[-1] for key, domain in domains.items()}] * minimum_count,
        "edge/3": [
            {key: domain[0 if (mask >> i) & 1 else -1] for i, (key, domain) in enumerate(domains.items())}
            for mask in range(1 << len(fields))
        ],
    }
    for case, inputs in rows_by_case.items():
        given = "\n".join(" ".join(map(str, record.values())) for record in inputs)
        expected = "\n".join(" ".join(f"{v:.16g}" for v in row) for row in result_rows(inputs, evaluate, mode))
        yield case, f"{len(inputs)}\n{given}\n", expected + "\n"


def export(exercise: Exercise, variant: int, dest: Path):
    mode, profile = divmod(variant - 1, len(COVERAGE))
    task, instruction = TASKS[mode]
    skill, topic = exercise.topic.split(".")
    cid = f"cpp-{skill.replace('_', '-')}-{topic.replace('_', '-')}-{variant:02d}"
    title = f"{exercise.result} · {task.replace('-', ' ')} · {COVERAGE[profile]}"
    root = dest / cid
    (root / "reference").mkdir(parents=True)
    fields = exercise.fields
    fixture = list(cases(exercise, mode, profile))
    spec = {
        "id": cid, "version": 1, "title": title,
        "discipline": "chemical" if exercise.source == "chemical" else "computational",
        "software": "cpp", "difficulty": "beginner" if mode == 0 else "beginner-intermediate",
        "summary": f"Calculate {exercise.result[0].lower() + exercise.result[1:]} from {COVERAGE[profile].lower()} input records.",
        "submission": {"formats": [".cpp"], "max_size_mb": 1}, "facts": "cpp.tests",
        "engine": {"std": "c++20", "time_limit_s": 2, "memory_mb": 256, "output_kb": 64},
        "grading": {"abs_tol": 1e-7, "rel_tol": 1e-9},
        "rubric": [
            {"id": "compiles", "label": "Compiles", "marks": 10, "check": "is_true", "fact": "cpp.compiled"},
            *({"id": group, "label": f"{group.capitalize()} tests", "marks": marks,
               "check": "fraction", "fact": f"tests.{group}", "depends_on": ["compiles"]}
              for group, marks in GROUPS.items()),
        ],
    }
    (root / "challenge.yaml").write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True))
    _, sample_in, sample_out = fixture[0]
    rows = []
    for key, label, lo, hi in fields:
        domain = input_domain(lo, hi, profile)
        allowed = ", ".join(map(str, domain)) if len(domain) <= 3 else f"{domain[0]} to {domain[-1]}"
        rows.append(f"| `{key}` | {label} | {allowed} |")
    input_table = "\n".join(rows)
    low = 2 if mode == 1 else 1
    (root / "statement.md").write_text(f"""# {title}

Write a single C++ program to compute **{exercise.result}**.

{exercise.assumptions}

{instruction} Use the {COVERAGE[profile].lower()} input contract in the table below.

## Input

The first line is the number of records, between {low} and 120 inclusive.
Each following line contains these integers in order.

| Field | Meaning | Range |
|---|---|---|
{input_table}

## Output

Print only the requested outputs to standard output. Use enough digits to satisfy an absolute tolerance of 10⁻⁷ or relative tolerance of 10⁻⁹, whichever is larger.

## Sample input

```text
{sample_in.rstrip()}
```

## Sample output

```text
{sample_out.rstrip()}
```
""")
    (root / "reference" / "solution.cpp").write_text(
        source_code(fields, cpp(ast.parse(exercise.expression, mode="eval").body), mode)
    )
    (root / "editorial.md").write_text(f"""# Reference approach

Evaluate one record using the input fields defined in the statement.

```text
{exercise.expression}
```

The expression uses Python arithmetic and conditional syntax. After evaluating the records, apply the requested reporting rule. {instruction}
""")
    for case, given, expected in fixture:
        path = root / "cases" / case
        path.parent.mkdir(exist_ok=True, parents=True)
        path.with_suffix(".in").write_text(given)
        path.with_suffix(".out").write_text(expected)
    return cid


def load_exercises(root: Path):
    exercises = []
    for source in ("computing", "chemical"):
        with (root / f"{source}.psv").open() as handle:
            exercises.extend(Exercise(*row, source) for row in csv.reader(
                (line for line in handle if line.strip() and not line.startswith("#")), delimiter="|"
            ))
    return exercises
