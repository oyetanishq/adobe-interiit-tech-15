"""Measure the written-answer grader against the scored example answers in each task's marking guide.

Run from apps/api:  uv run python scripts/measure_written.py
It needs LLM_MODEL and LLM_API_KEY (the repo's .env). It makes one grading call per example answer.

Each example is graded with that example left out of the prompt, so the grader never sees the answer it is
being tested on. The target (docs/personalisation, "How we will know it works"): within 1 point on 90%.
"""

from api import bank, llm


def main() -> None:
    guided = sorted((q for q in bank.bank().questions.values() if q.marking), key=lambda q: q.id)
    rows, same, total = [], 0, 0
    for q in guided:
        for example in q.marking["examples"]:
            if example.get("from_task"):
                continue  # borrowed from the type's first task: it is measured there
            guide = {**q.marking, "examples": [e for e in q.marking["examples"] if e is not example]}
            out = llm._grade_guided_once(bank.statement(q), guide, example["answer"])
            got = {c["id"] for c in out["checks"] if c["found"]}
            want = set(example["found"])
            ids = [c["id"] for c in out["checks"]]
            same += sum(1 for i in ids if (i in got) == (i in want))
            total += len(ids)
            rows.append((q.id, example["label"], len(want), len(got), sorted(got - want), sorted(want - got)))
            print(f"{q.id:34} {example['label']:7} people {len(want)}  grader {len(got)}  extra {sorted(got - want)}  missed {sorted(want - got)}")
    within = sum(1 for r in rows if abs(r[2] - r[3]) <= 1)
    exact = sum(1 for r in rows if r[2] == r[3] and not r[4])
    print(f"\n{len(rows)} answers: same points on {exact}, within 1 point on {within} ({within / len(rows):.0%}). Checks agreed: {same} of {total} ({same / total:.0%}).")


if __name__ == "__main__":
    main()
