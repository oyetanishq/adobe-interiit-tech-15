"""A scripted stand-in for gpt-oss-20b that returns valid, checkable replies for every stage.

Planted problems, per skill, so the tests cover every recovery path:
- the first MCQ and the first L2 code task are broken on their first draft (repair);
- the L3 written task is rejected by the reviewer on its first draft (review);
- the last L3 MCQ is always wrong until the slot is redesigned (replacement);
- the first independent code solver always replies with garbage (solver failure is not the item's fault).
"""

import hashlib
import json
import re


def number(text: str, low=2, high=60) -> int:
    return low + int(hashlib.sha256(text.encode()).hexdigest()[:6], 16) % (high - low)


class FakeLLM:
    tag = "fake-llm"

    def __init__(self):
        self.calls = []

    def __call__(self, requests):
        self.calls += [r.tag for r in requests]
        return [{"text": self.reply(r), "finish_reason": "stop", "reasoning_tokens": 1,
                 "output_tokens": 1} for r in requests]

    def reply(self, request):
        data = json.loads(request.user)
        name = "review" if request.tag.startswith("review:") else request.tag.replace(":", "_")
        value = getattr(self, name)(request, data)
        return value if isinstance(value, str) else json.dumps(value)

    # ---- plan
    def plan(self, request, data):
        formats = request.schema["$defs"]["TaskPlan"]["properties"]["format"]["enum"]
        picks = {"L1": [formats[0]], "L2": [formats[1 % len(formats)], formats[0]], "L3": [formats[-1]]}
        passages = [p["id"] for p in data["passages"]][:2]
        plan = {}
        for level, tasks in picks.items():
            plan[level] = {
                "objectives": [f"{level} objective one", f"{level} objective two"],
                "mcqs": [{"objective": f"{level} objective {'one' if i < 2 else 'two'}", "cognitive_action": "apply",
                          "scenario": f"{data['skill']['skill_id']} {level} scenario {i}", "passages": passages,
                          "misconceptions": ["off by one", "doubles", "multiplies"]} for i in range(4)],
                "tasks": [{"format": f, "objective": f"{level} task {j}", "cognitive_action": "apply",
                           "scenario": f"{data['skill']['skill_id']} {level} task scenario {j}", "passages": passages,
                           "evidence": "correct output"} for j, f in enumerate(tasks)],
            }
        return plan

    # ---- drafts
    def draft_mcq(self, request, data):
        scenario = data["slot"]["scenario"]
        a, b = number(scenario), number(scenario + "b")
        planted = (request.nonce.endswith("-0") and scenario.endswith("L1 scenario 0")) or \
            scenario.endswith("L3 scenario 3")
        return {
            "title": f"Adding counts ({scenario})", "statement": f"{scenario}: what is {a} + {b}?",
            "correct": str(a + b),
            "distractors": [{"text": str(a + b + 1), "misconception": "off by one"},
                            {"text": str(2 * (a + b)), "misconception": "doubles"},
                            {"text": str(a * b + 1000), "misconception": "multiplies"}],
            "explanation": f"{a} + {b} = {a + b}.",
            "check_code": f"print({a} + {b} + {1 if planted else 0})",
        }

    def draft_code(self, request, data):
        scenario = data["slot"]["scenario"]
        planted = request.nonce.endswith("-0") and "L2 task scenario 0" in scenario
        k = number(scenario, 2, 9)
        solution = f"import sys\nnums = list(map(int, sys.stdin.read().split()))[1:]\nprint(sum(nums) * {k})\n"
        return {
            "title": f"Scaled sum ({scenario})",
            "statement": f"Print the sum of the numbers times {k}.\n\n## Input\n\nn, then n integers.\n\n"
                         "## Output\n\nOne integer.\n\n## Constraints\n\n1 <= n <= 100",
            # Code and inputs come back as arrays of lines, like the real schema asks for.
            "solution": (solution.replace("print(", "print(((") if planted else solution).splitlines(),
            "sample_inputs": [["3", "1 2 3"]],
            "hidden_inputs": ["1\n5\n", "2\n0 0\n", "4\n-1 1 -1 1\n", "5\n1 2 3 4 5\n", "3\n10 20 30\n",
                              "2\n7 8\n"],
            "wrong_solution": f"import sys\nnums = list(map(int, sys.stdin.read().split()))[1:]\n"
                              f"print(sum(nums[:-1]) * {k})\n",
            "explanation": "Add the numbers, then multiply.",
        }

    def draft_notebook(self, request, data):
        scenario = data["slot"]["scenario"]
        return {
            "title": f"Totals by group ({scenario})",
            "statement": f"{scenario}: from `sales.csv` define `total` and `by_group`.",
            "datasets": [{"name": "sales.csv", "visible_csv": "group,amount\na,1.5\nb,2.25\na,3",
                          "hidden_csv": "group,amount\nb,4\nc,1\nb,0.5"}],
            "cells": ["import pandas as pd\nsales = pd.read_csv('sales.csv')",
                      "total = round(float(sales['amount'].sum()), 4)\n"
                      "by_group = sales.groupby('group', as_index=False)['amount'].sum().sort_values('group')"],
            "outputs": [{"name": "total", "kind": "value", "description": "sum, 4 decimals"},
                        {"name": "by_group", "kind": "table", "description": "group, amount; sorted by group"}],
            "explanation": "Group and sum.",
        }

    def draft_sql(self, request, data):
        return {
            "title": f"Order totals ({data['slot']['scenario']})",
            "statement": f"{data['slot']['scenario']}: count and total the `orders` table.",
            "tables": [{"name": "orders", "sample_csv": "id,amount\n1,2.5\n2,3.25",
                        "hidden_csv": "id,amount\n1,10\n2,20\n3,0.125"}],
            "solution": "SELECT COUNT(*) AS n, ROUND(SUM(amount), 2) AS total FROM orders",
            "ordered": False, "explanation": "Aggregate the table.",
        }

    def draft_manual(self, request, data):
        return {
            "title": f"Explain the trade-off ({data['slot']['scenario']})",
            "statement": f"In the situation '{data['slot']['scenario']}', explain which approach you would pick.",
            "criteria": [
                {"id": "choice", "rubric": "Makes a clear choice.",
                 "checks": [{"id": "named", "earns": "[choice.named]", "not_enough": "vague"},
                            {"id": "reason", "earns": "[choice.reason]", "not_enough": "no reason"}]},
                {"id": "risk", "rubric": "Names a risk.",
                 "checks": [{"id": "named", "earns": "[risk.named]", "not_enough": "vague"},
                            {"id": "check", "earns": "[risk.check]", "not_enough": "no check"}]},
            ],
            "examples": [
                {"label": "strong", "answer": "[choice.named] [choice.reason] [risk.named] [risk.check]",
                 "found": ["choice.named", "choice.reason", "risk.named", "risk.check"]},
                {"label": "middle", "answer": "[choice.named] [risk.named]", "found": ["choice.named", "risk.named"]},
                {"label": "weak", "answer": "It depends.", "found": []},
            ],
        }

    # ---- verification
    def solve_mcq(self, request, data):
        a, b = map(int, re.findall(r"what is (\d+) \+ (\d+)", data["question"])[0])
        return {"answer": next(o["id"] for o in data["options"] if o["text"] == str(a + b))}

    def audit_mcq(self, request, data):
        return {"verdicts": [{"option": o["id"], "correct": False, "reason": "x"} for o in data["options"]]}

    def review(self, request, data):
        first_manual_draft = request.tag == "review:manual" and "-1-" in request.nonce
        return {"aligned": True, "level_appropriate": True, "unambiguous": not first_manual_draft,
                "answer_correct": True, "learner_ready": True,
                "issues": ["say which approach to compare against"] if first_manual_draft else []}

    def replan(self, request, data):
        failed = data["failed_slot"]
        return {"objective": failed["objective"], "cognitive_action": "apply",
                "scenario": failed["scenario"].replace("scenario 3", "replacement scenario"),
                "passages": failed["passages"], "misconceptions": ["off by one", "doubles", "multiplies"]}

    def solve_code(self, request, data):
        if request.nonce.endswith("solve1"):
            return "not json at all"
        k = int(re.search(r"times (\d+)", data["task"])[1])
        return {"solution": f"import sys\nv = sys.stdin.read().split()\nprint(sum(map(int, v[1:])) * {k})\n"}

    def solve_notebook(self, request, data):
        return {"cells": ["import pandas as pd\ns = pd.read_csv('sales.csv')\ntotal = round(s.amount.sum(), 4)\n"
                          "by_group = s.groupby('group').amount.sum().reset_index().sort_values('group')"]}

    def solve_sql(self, request, data):
        return {"query": "select count(*) as n, round(sum(amount), 2) as total from orders;"}

    def grade_manual(self, request, data):
        return {"checks": [{"id": c["id"], "found": f"[{c['id']}]" in data["answer"], "quote": ""}
                           for c in data["checks"]]}
