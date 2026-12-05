"""Pydantic models for every model reply. Their JSON schemas drive vLLM's structured output."""

import copy
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, WithJsonSchema

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300, pattern=r"^[^\n]+$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
PassageId = Annotated[str, StringConstraints(pattern=r"^P([1-9]|1[0-2])$")]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,30}$")]
Variable = Annotated[str, StringConstraints(pattern=r"^[a-z_][a-z0-9_]{0,40}$")]
CsvName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,40}\.csv$")]


def lines(description: str, min_lines: int = 1, newline_at_end: bool = False, strip: bool = True):
    """A text field the model writes as a JSON array of lines, stored as one string.

    Writing code or CSV inside a single JSON string makes gpt-oss drop line breaks or loop on escapes, so the
    schema asks for one string per line instead. Plain strings are still accepted (stored drafts, other models).
    """

    def join(value):
        if isinstance(value, list):
            value = "\n".join(str(item).rstrip("\r\n") for item in value)
        if newline_at_end and isinstance(value, str) and value and not value.endswith("\n"):
            value += "\n"
        return value

    schema = {"type": "array", "items": {"type": "string"}, "minItems": min_lines,
              "description": description + " Write it as a JSON array with one string per line, without newline "
                                           "characters."}
    constraints = StringConstraints(strip_whitespace=strip, min_length=1 if min_lines else 0)
    return Annotated[str, constraints, BeforeValidator(join), WithJsonSchema(schema)]


PythonCode = lines("Python source code.")
CsvText = lines("CSV text: a header row, then data rows.", min_lines=2)
Stdin = lines("The exact stdin text, line by line.", newline_at_end=True, strip=False)
OptionalCode = lines("A short Python snippet, or an empty array.", min_lines=0)
SqlQuery = lines("One DuckDB SQL query.")
CODE_FIELDS = {  # fields written as lines, per draft format
    "mcq": ("check_code",), "code": ("solution", "wrong_solution", "sample_inputs", "hidden_inputs"),
    "notebook": ("cells", "datasets"), "sql": ("solution", "tables"), "manual": (),
}

Action = Literal["remember", "understand", "apply", "analyze", "evaluate", "create"]
OptionId = Literal["A", "B", "C", "D"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


# ---------------------------------------------------------------- Stage 1: plan


class McqPlan(Model):
    objective: Text = Field(description="One measurable objective, starting with a verb.")
    cognitive_action: Action
    scenario: Text = Field(description="A short, concrete scenario that makes this question different from its siblings.")
    passages: Annotated[list[PassageId], Field(max_length=4, description="IDs of the passages this question relies on; empty only when the pack has none.")]
    misconceptions: Annotated[list[Text], Field(min_length=3, max_length=3, description="Three likely learner mistakes, one per wrong option.")]


class TaskPlan(Model):
    format: str = Field(description="Task format; one of the allowed formats.")
    objective: Text = Field(description="One measurable objective, starting with a verb.")
    cognitive_action: Action
    scenario: Text = Field(description="A short, concrete scenario for the task.")
    passages: Annotated[list[PassageId], Field(max_length=4)]
    evidence: Text = Field(description="What a correct submission demonstrates.")


class Level1(Model):
    objectives: Annotated[list[Text], Field(min_length=2, max_length=4)]
    mcqs: Annotated[list[McqPlan], Field(min_length=4, max_length=4)]
    tasks: Annotated[list[TaskPlan], Field(min_length=1, max_length=1)]


class Level2(Level1):
    tasks: Annotated[list[TaskPlan], Field(min_length=2, max_length=2)]


class SkillPlan(Model):
    L1: Level1
    L2: Level2
    L3: Level1


def plan_schema(formats: tuple[str, ...]) -> dict:
    schema = copy.deepcopy(SkillPlan.model_json_schema())
    schema["$defs"]["TaskPlan"]["properties"]["format"] = {"type": "string", "enum": list(formats)}
    return schema


# ---------------------------------------------------------------- Stage 2: drafts


class Distractor(Model):
    text: Line
    misconception: Text = Field(description="The mistake that leads a learner to this option.")


class McqDraft(Model):
    title: Title
    statement: Text = Field(description="The question stem only. No options, no answer.")
    correct: Line = Field(description="The one correct option.")
    distractors: Annotated[list[Distractor], Field(min_length=3, max_length=3)]
    explanation: Text = Field(description="One to three sentences on why the correct option is right.")
    check_code: OptionalCode = Field(description="If the answer is computed, a Python snippet that prints exactly the correct option text; otherwise an empty array.")


class CodeDraft(Model):
    title: Title
    statement: Text = Field(description="Task, then '## Input', '## Output' and '## Constraints' sections. No examples, no solution.")
    solution: PythonCode = Field(description="Python 3 standard-library reference solution reading stdin and writing stdout.")
    sample_inputs: Annotated[list[Stdin], Field(min_length=1, max_length=3, description="Public stdin examples, each an array of lines.")]
    hidden_inputs: Annotated[list[Stdin], Field(min_length=6, max_length=12, description="Hidden stdin cases, including edge cases, each an array of lines.")]
    wrong_solution: PythonCode = Field(description="A plausible but wrong Python solution with a typical learner mistake.")
    explanation: Text = Field(description="Editorial: the approach and its complexity.")


class Dataset(Model):
    name: CsvName
    visible_csv: CsvText = Field(description="CSV the learner sees, with a header row, at most 40 rows.")
    hidden_csv: CsvText = Field(description="A different CSV with the same header, used to check the solution generalises.")


class NotebookOutput(Model):
    name: Variable
    kind: Literal["table", "value"]
    description: Text = Field(description="What the variable holds; for tables the exact columns and row order, for numbers the rounding.")


class NotebookDraft(Model):
    title: Title
    statement: Text = Field(description="Task that names the CSV files and each graded variable with its exact columns or rounding.")
    datasets: Annotated[list[Dataset], Field(min_length=1, max_length=3)]
    cells: Annotated[list[PythonCode], Field(min_length=1, max_length=10, description="Reference notebook code cells, in order; each cell is an array of lines.")]
    outputs: Annotated[list[NotebookOutput], Field(min_length=1, max_length=5)]
    explanation: Text


class SqlTable(Model):
    name: Variable
    sample_csv: CsvText = Field(description="Sample rows with a header, at most 30 rows.")
    hidden_csv: CsvText = Field(description="Different rows with the same header, at most 60 rows.")


class SqlDraft(Model):
    title: Title
    statement: Text = Field(description="Describe each table and its columns, then the exact result columns, filters and ordering.")
    tables: Annotated[list[SqlTable], Field(min_length=1, max_length=3)]
    solution: SqlQuery
    ordered: bool = Field(description="True when the statement fixes the row order.")
    explanation: Text


class RubricCheck(Model):
    id: Slug
    earns: Text = Field(description="What the answer must contain to earn the point. Concrete and observable.")
    not_enough: Text = Field(description="A common answer that looks close but must not earn the point.")


class Criterion(Model):
    id: Slug
    rubric: Text = Field(description="One line of the reviewer rubric.")
    checks: Annotated[list[RubricCheck], Field(min_length=2, max_length=2)]


class WrittenExample(Model):
    label: Literal["strong", "middle", "weak"]
    answer: Text
    found: list[str] = Field(description="Full IDs ('<criterion id>.<check id>') of the checks this answer earns.")


class ManualDraft(Model):
    title: Title
    statement: Text = Field(description="The written task. No rubric, no model answer.")
    criteria: Annotated[list[Criterion], Field(min_length=2, max_length=4)]
    examples: Annotated[list[WrittenExample], Field(min_length=3, max_length=3)]


DRAFTS = {"mcq": McqDraft, "code": CodeDraft, "notebook": NotebookDraft, "sql": SqlDraft, "manual": ManualDraft}


# ---------------------------------------------------------------- Stage 3: verification replies


class McqAnswer(Model):
    answer: OptionId


class OptionVerdict(Model):
    option: OptionId
    correct: bool
    reason: Text


class OptionAudit(Model):
    verdicts: Annotated[list[OptionVerdict], Field(min_length=4, max_length=4)]


class CodeSolution(Model):
    solution: PythonCode


class NotebookSolution(Model):
    cells: Annotated[list[PythonCode], Field(min_length=1, max_length=10)]


class SqlSolution(Model):
    query: SqlQuery


class ReviewVerdict(Model):
    aligned: bool
    level_appropriate: bool
    unambiguous: bool
    answer_correct: bool
    learner_ready: bool
    issues: list[str] = Field(description="Concrete problems, each written as an instruction to the author.")

    @property
    def passed(self) -> bool:
        return self.aligned and self.level_appropriate and self.unambiguous and self.answer_correct \
            and self.learner_ready


class CheckGrade(Model):
    id: str
    found: bool
    quote: str = Field(description="The sentence of the answer that proves the check, or an empty string.")


class Grading(Model):
    checks: list[CheckGrade]


def grading_schema(check_ids: list[str]) -> dict:
    schema = copy.deepcopy(Grading.model_json_schema())
    schema["$defs"]["CheckGrade"]["properties"]["id"] = {"type": "string", "enum": check_ids}
    schema["properties"]["checks"]["minItems"] = schema["properties"]["checks"]["maxItems"] = len(check_ids)
    return schema


def to_wire(value):
    """Split stored multi-line strings back into arrays of lines, to show the model its own previous draft."""
    if isinstance(value, dict):
        return {k: to_wire(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_wire(v) for v in value]
    if isinstance(value, str) and "\n" in value:
        return value.rstrip("\n").split("\n")
    return value
