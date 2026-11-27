"""Author deterministic single-answer multiple-choice question packs."""

from __future__ import annotations

import csv
import random
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import yaml

from numeric import Exercise, record_evaluator, records


@dataclass(frozen=True)
class Question:
    prompt: str
    choices: tuple[str, str, str, str]  # The authored correct choice comes first.
    explanation: str


def load_concepts(root: Path):
    concepts = defaultdict(list)
    with (root / "mcq_concepts.psv").open() as handle:
        rows = csv.reader(
            (line for line in handle if line.strip() and not line.startswith("#")), delimiter="|"
        )
        for topic, prompt, answer, wrong1, wrong2, wrong3, explanation in rows:
            concepts[topic].append(Question(prompt, (answer, wrong1, wrong2, wrong3), explanation))
    return concepts


def format_result(result: float) -> str:
    return f"{result:.8g}"


def scenario(exercise: Exercise, rng: random.Random, mode: int, evaluate) -> Question:
    fields = exercise.fields
    domains = {key: range(low, high + 1) for key, _, low, high in fields}
    data = records(domains, rng, 60)
    values = {}
    for row in data:
        result = float(evaluate(row))
        values.setdefault(format_result(result), (row, result))

    if len(values) >= 4 and mode in (0, 1, 2):
        cases = rng.sample(list(values.values()), 4)
        labels = list("PQRS")
        results = [value for _, value in cases]
        if mode == 2:
            position = rng.randrange(4)
            prompt = f"Which record yields {format_result(results[position])}?"
        else:
            position = (max if mode == 0 else min)(range(4), key=results.__getitem__)
            prompt = f"Which record produces the {'highest' if mode == 0 else 'lowest'} result?"
        correct = labels[position]
        alternatives = tuple(label for label in labels if label != correct)
        choices = (correct, *alternatives)
        reasoning = f"Record {correct} meets the requested criterion."
    else:
        # Sequence prediction still offers four distinct choices for Boolean or categorical outputs.
        cases = [(row, float(evaluate(row))) for row in rng.sample(data, 3)]
        labels = list("PQR")
        observed = list(values)
        if len(observed) < 2:
            raise ValueError(f"{exercise.topic}: scenario did not produce multiple results")
        correct = [format_result(value) for _, value in cases]
        distractors = []
        for i, value in enumerate(correct):
            alternate = correct.copy()
            alternate[i] = rng.choice([candidate for candidate in observed if candidate != value])
            distractors.append(", ".join(alternate))
        choices = (", ".join(correct), *distractors)
        prompt = "Which sequence gives the computed results for P, Q and R in order?"
        reasoning = "Calculate each result separately, then read the results in record order."

    rows = "\n".join(
        f"| {label} | " + " | ".join(map(str, row.values())) + " |"
        for label, (row, _) in zip(labels, cases)
    )
    key = "\n".join(f"- **{symbol}** — {description}" for symbol, description, *_ in fields)
    columns = ["Record", *(f[0] for f in fields)]
    heading = "| " + " | ".join(columns) + " |"
    separator = "| " + " | ".join(["---"] * len(columns)) + " |"
    body = (
        f"**Result to evaluate:** {exercise.result}.\n\n{exercise.assumptions}\n\n"
        f"{key}\n\n{heading}\n{separator}\n{rows}\n\n{prompt}"
    )
    findings = ", ".join(f"{label} = {format_result(value)}" for label, (_, value) in zip(labels, cases))
    explanation = f"{reasoning} The results are {findings}. The calculation is `{exercise.expression}`."
    return Question(body, choices, explanation)


def questions_for(exercise: Exercise, concepts: list[Question]):
    yield from concepts
    if len(concepts) == 20:
        return
    rng = random.Random(f"mcq/{exercise.topic}")
    evaluate = record_evaluator(exercise)
    prompts = {q.prompt for q in concepts}
    for variant in range(len(concepts), 20):
        for _ in range(300):
            question = scenario(exercise, rng, variant % 4, evaluate)
            if question.prompt not in prompts:
                prompts.add(question.prompt)
                yield question
                break
        else:
            raise ValueError(f"{exercise.topic}: could not generate a distinct MCQ")


def export(topic: str, topic_name: str, question: Question, variant: int, dest: Path):
    skill, name = topic.split(".")
    cid = f"mcq-{skill.replace('_', '-')}-{name.replace('_', '-')}-{variant:02d}"
    root = dest / "mcq" / cid
    root.mkdir(parents=True)
    if len(set(question.choices)) != 4 or not all(question.choices):
        raise ValueError(f"{cid}: expected four distinct, nonempty choices")
    positions = list(range(4))
    random.Random(cid).shuffle(positions)
    ids = "ABCD"
    options = [{"id": option_id, "text": question.choices[i]} for option_id, i in zip(ids, positions)]
    answer = {"correct_option_id": ids[positions.index(0)], "explanation": question.explanation}
    (root / "answer.yaml").write_text(yaml.safe_dump(answer, sort_keys=False, allow_unicode=True))
    choices = "\n".join(f"- **{option['id']}** — {option['text']}" for option in options)
    statement = f"# {topic_name} · Question {variant:02d}\n\n{question.prompt}\n\n{choices}\n"
    (root / "statement.md").write_text(statement)
    return f"mcq/{cid}", options
