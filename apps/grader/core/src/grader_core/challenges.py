"""Challenge definitions: schema, loading and validation.

The grader is given the question seed (a folder of ``*.jsonl``, docs/assessment/question-bank.md); ``load_challenges``
unpacks its practicals into the folder layout below first (seed.py). A folder of challenge folders also works.

Each challenge lives in ``challenges/<id>/``:

- ``challenge.yaml``   metadata, spec tables, rubric + grading rules (validated here)
- ``statement.md``     problem statement (markdown)
- ``drawing.svg``      optional reference drawing
- ``starter/``         optional downloadable starter files
- ``reference/``       reference solution + build script (never served)
- ``cases/<group>/``   stdin/stdout tests for coding tasks (``N.in`` + ``N.out``)
- ``datasets/<group>/`` CSV tables for SQL tasks; ``expected/<group>.csv`` is the expected result
- ``data/``            CSV files a notebook task reads; ``expected/<variable>.csv`` an expected table
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Discipline = Literal["chemical", "mechanical", "computational"]
Software = Literal["dwsim", "freecad", "openfoam", "code", "sql", "notebook"]
Language = Literal["cpp", "python"]
CASE_GROUPS = ("sample", "basic", "edge", "performance")  # coding-task test groups, in display order
DATASET_GROUPS = ("sample", "hidden")  # SQL datasets: the sample one is shown to students
LANGUAGE_EXTS: dict[str, tuple[str, ...]] = {"cpp": (".cpp", ".cc", ".cxx"), "python": (".py",)}
# Python is far slower than C++ on the same algorithm. Unless a challenge sets engine.python,
# a Python run gets the C++ limits scaled by these.
PYTHON_TIME_FACTOR = 3.0
PYTHON_EXTRA_MEMORY_MB = 128
MAX_DATA_BYTES = 4 * 1024 * 1024  # datasets travel to the executor inside job.json
Difficulty = Literal["beginner", "beginner-intermediate", "intermediate"]

DRAWING_NAMES = ("drawing.svg", "drawing.png")


class ChallengeError(ValueError):
	"""Raised when a challenge definition is invalid."""


class _Strict(BaseModel):
	model_config = ConfigDict(extra="forbid")


class Table(_Strict):
	columns: list[str]
	rows: list[list[str]]

	@model_validator(mode="after")
	def _rows_match_columns(self) -> "Table":
		for row in self.rows:
			if len(row) != len(self.columns):
				raise ValueError(f"table row {row!r} does not match columns {self.columns!r}")
		return self

	@field_validator("rows", mode="before")
	@classmethod
	def _stringify(cls, rows: Any) -> Any:
		if isinstance(rows, list):
			return [[str(cell) for cell in row] if isinstance(row, list) else row for row in rows]
		return rows


class SubmissionSpec(_Strict):
	formats: list[str]
	max_size_mb: int = Field(default=20, gt=0, le=200)

	@field_validator("formats")
	@classmethod
	def _normalise_formats(cls, formats: list[str]) -> list[str]:
		out = []
		for f in formats:
			f = f.strip().lower()
			if not f.startswith("."):
				f = "." + f
			out.append(f)
		if not out:
			raise ValueError("at least one submission format is required")
		return out


class Criterion(_Strict):
	"""One rubric line. ``check`` names a function in :mod:`grader_core.checks`."""

	id: str
	label: str
	marks: int = Field(default=0, ge=0)
	check: str
	description: str | None = None
	fact: str | None = None
	expected: Any = None
	expected_fact: str | None = None
	unit: str | None = None
	tolerance: float | None = None
	tolerance_pct: float | None = None
	params: dict[str, Any] = Field(default_factory=dict)
	items: list["Criterion"] = Field(default_factory=list)  # sub-checks for check: all
	depends_on: list[str] = Field(default_factory=list)


class Challenge(_Strict):
	id: str
	version: int = Field(ge=1)
	title: str
	discipline: Discipline
	software: Software
	languages: list[Language] = Field(default_factory=list)  # coding tasks: which languages a student may use
	difficulty: Difficulty
	featured: bool = False
	summary: str
	submission: SubmissionSpec
	facts: str
	given: Table | None = None
	expected_outputs: Table | None = None
	constraints: list[str] = Field(default_factory=list)
	engine: dict[str, Any] = Field(default_factory=dict)  # parameters passed to the executor in job.json
	grading: dict[str, Any] = Field(default_factory=dict)  # grading-only settings (e.g. numeric tolerances); never sent to executors
	rubric: list[Criterion]

	@property
	def max_marks(self) -> int:
		return sum(c.marks for c in self.rubric)


@dataclass(frozen=True)
class ChallengeFile:
	name: str
	path: Path
	size: int


@dataclass(frozen=True)
class TestCase:
	"""One coding-task test: input fed on stdin, expected stdout. Only ``sample`` cases are shown to students."""

	id: str
	group: str
	input_path: Path
	output_path: Path

	@property
	def visible(self) -> bool:
		return self.group == "sample"


@dataclass
class LoadedChallenge:
	definition: Challenge
	root: Path
	statement_md: str
	drawing: ChallengeFile | None
	files: list[ChallengeFile] = field(default_factory=list)
	cases: list[TestCase] = field(default_factory=list)
	datasets: dict[str, list[Path]] = field(default_factory=dict)  # SQL: group -> CSV tables
	data_files: list[Path] = field(default_factory=list)  # notebook: CSV files in its working folder

	@property
	def id(self) -> str:
		return self.definition.id

	def engines(self) -> list[str]:
		"""Executor queues this challenge can use: one per language for coding tasks; SQL and
		notebooks run in the Python executor."""
		d = self.definition
		if d.software == "code":
			return list(d.languages)
		if d.software in ("sql", "notebook"):
			return ["python"]
		return [d.software]

	def language_for(self, ext: str, requested: str | None = None) -> str | None:
		"""The language of a coding-task upload: the requested one if allowed and matching the file,
		else the one the file extension belongs to."""
		for lang in ([requested] if requested else []) + list(self.definition.languages):
			if lang in self.definition.languages and ext in LANGUAGE_EXTS.get(lang, ()):
				return lang
		return None

	def job_params(self, language: str | None = None) -> dict[str, Any]:
		"""Parameters for the executor (job.json ``params``). Never contains expected answers."""
		d = self.definition
		params = {k: v for k, v in d.engine.items() if k not in LANGUAGE_EXTS}
		if d.software == "code":
			params["runner"] = "code"
			if language == "python":
				override = d.engine.get("python") or {}
				params.pop("std", None)
				params["time_limit_s"] = override.get("time_limit_s", round(float(params.get("time_limit_s", 1)) * PYTHON_TIME_FACTOR, 2))
				params["memory_mb"] = override.get("memory_mb", int(params.get("memory_mb", 256)) + PYTHON_EXTRA_MEMORY_MB)
		if self.cases:
			params["tests"] = [{"id": c.id, "group": c.group, "input": c.input_path.read_text()} for c in self.cases]
		if d.software == "sql":
			params["runner"] = "sql"
			params["datasets"] = {g: {p.name: p.read_text() for p in files} for g, files in self.datasets.items()}
		if d.software == "notebook":
			params["runner"] = "notebook"
			params["files"] = {p.name: p.read_text() for p in self.data_files}
		return params

	def expected_table(self, name: str) -> Path | None:
		"""``expected/<name>.csv``: an expected SQL result (per dataset group) or notebook table."""
		p = self.root / "expected" / f"{name}.csv"
		return p if p.is_file() else None

	def downloadable(self, name: str) -> ChallengeFile | None:
		"""Return a served file by exact name (starter files and drawing only)."""
		for f in self.files:
			if f.name == name:
				return f
		if self.drawing and self.drawing.name == name:
			return self.drawing
		return None

	# ── API views ────────────────────────────────────────────────────────────

	def summary(self) -> dict[str, Any]:
		d = self.definition
		return {
			"id": d.id,
			"version": d.version,
			"title": d.title,
			"discipline": d.discipline,
			"software": d.software,
			"languages": d.languages,
			"difficulty": d.difficulty,
			"featured": d.featured,
			"summary": d.summary,
			"max_marks": d.max_marks,
			"formats": d.submission.formats,
		}

	def detail(self, files_url: str) -> dict[str, Any]:
		d = self.definition
		return {
			**self.summary(),
			"statement_md": self.statement_md,
			"given": d.given.model_dump() if d.given else None,
			"expected_outputs": d.expected_outputs.model_dump() if d.expected_outputs else None,
			"constraints": d.constraints,
			"rubric": [{"id": c.id, "label": c.label, "marks": c.marks, "description": c.description} for c in d.rubric],
			"submission": d.submission.model_dump(),
			"drawing": {"name": self.drawing.name, "url": f"{files_url}/{self.drawing.name}"} if self.drawing else None,
			"files": [{"name": f.name, "size": f.size, "url": f"{files_url}/{f.name}"} for f in self.files],
		}


# ── Loading ──────────────────────────────────────────────────────────────────


def load_challenge(root: Path) -> LoadedChallenge:
	root = Path(root)
	yaml_path = root / "challenge.yaml"
	try:
		raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
		definition = Challenge.model_validate(raw)
	except FileNotFoundError as e:
		raise ChallengeError(f"{root.name}: missing challenge.yaml") from e
	except Exception as e:  # pydantic / yaml errors
		raise ChallengeError(f"{root.name}: invalid challenge.yaml: {e}") from e

	if definition.id != root.name:
		raise ChallengeError(f"{root.name}: id {definition.id!r} must match its folder name")

	statement_path = root / "statement.md"
	if not statement_path.is_file():
		raise ChallengeError(f"{root.name}: missing statement.md")

	drawing = None
	for name in DRAWING_NAMES:
		p = root / name
		if p.is_file():
			drawing = ChallengeFile(name=name, path=p, size=p.stat().st_size)
			break

	files: list[ChallengeFile] = []
	starter = root / "starter"
	if starter.is_dir():
		for p in sorted(starter.iterdir()):
			if p.is_file() and not p.name.startswith("."):
				files.append(ChallengeFile(name=p.name, path=p, size=p.stat().st_size))

	cases: list[TestCase] = []
	cases_dir = root / "cases"
	if cases_dir.is_dir():
		for group in CASE_GROUPS:
			for inp in sorted((cases_dir / group).glob("*.in")) if (cases_dir / group).is_dir() else []:
				out = inp.with_suffix(".out")
				if not out.is_file():
					raise ChallengeError(f"{root.name}: test case {inp.name} has no expected output")
				cases.append(TestCase(id=f"{group}-{inp.stem}", group=group, input_path=inp, output_path=out))
		unknown = [d.name for d in cases_dir.iterdir() if d.is_dir() and d.name not in CASE_GROUPS]
		if unknown:
			raise ChallengeError(f"{root.name}: unknown test groups {unknown}; use {list(CASE_GROUPS)}")
	if definition.software == "code" and not cases:
		raise ChallengeError(f"{root.name}: coding challenges need test cases in cases/<group>/*.in|.out")
	if definition.software == "code" and not definition.languages:
		raise ChallengeError(f"{root.name}: coding challenges need languages, e.g. [cpp, python]")

	datasets: dict[str, list[Path]] = {}
	if definition.software == "sql":
		for group in DATASET_GROUPS:
			tables = sorted((root / "datasets" / group).glob("*.csv"))
			if tables:
				datasets[group] = tables
				if not (root / "expected" / f"{group}.csv").is_file():
					raise ChallengeError(f"{root.name}: dataset group {group!r} has no expected/{group}.csv")
		if "sample" not in datasets:
			raise ChallengeError(f"{root.name}: SQL challenges need datasets/sample/*.csv")
	data_files = sorted((root / "data").glob("*.csv")) if definition.software == "notebook" else []
	if definition.software == "notebook" and not definition.engine.get("extract"):
		raise ChallengeError(f"{root.name}: notebook challenges need engine.extract (the variables to grade)")
	size = sum(p.stat().st_size for group_files in datasets.values() for p in group_files) + sum(p.stat().st_size for p in data_files)
	if size > MAX_DATA_BYTES:
		raise ChallengeError(f"{root.name}: datasets are {size} bytes; keep them under {MAX_DATA_BYTES}")

	loaded = LoadedChallenge(
		definition=definition,
		root=root,
		statement_md=statement_path.read_text(encoding="utf-8"),
		drawing=drawing,
		files=files,
		cases=cases,
		datasets=datasets,
		data_files=data_files,
	)
	validate_challenge(definition)
	return loaded


def load_challenges(root: Path) -> dict[str, LoadedChallenge]:
	"""Load and validate every challenge under ``root``: the question seed, or a folder of challenge folders.
	Raises on the first invalid one."""
	from grader_core import seed

	root = Path(root)
	if not root.is_dir():
		raise ChallengeError(f"challenges directory not found: {root}")
	if seed.is_seed(root):
		try:
			root = seed.unpack(root)
		except (ValueError, KeyError, TypeError) as e:
			raise ChallengeError(f"unreadable question seed: {e}") from e
	out: dict[str, LoadedChallenge] = {}
	for d in sorted(root.iterdir()):
		if d.is_dir() and (d / "challenge.yaml").exists():
			ch = load_challenge(d)
			out[ch.id] = ch
	if not out:
		# An empty bank is allowed (questions are hidden while the domain roadmaps have none): the grader starts
		# and every submission is refused as an unknown challenge
		warnings.warn(f"no challenges found in {root}", stacklevel=2)
	return out


# ── Validation ───────────────────────────────────────────────────────────────


def validate_challenge(ch: Challenge) -> None:
	# Imported lazily to avoid import cycles (checks/facts import this module's types).
	from grader_core.checks import CHECKS
	from grader_core.facts import FACTS

	errors: list[str] = []
	if ch.facts not in FACTS:
		errors.append(f"unknown facts module {ch.facts!r}")
		provided: set[str] = set()
	else:
		module = FACTS[ch.facts]
		provided = set(module.provides)
		if module.software != ch.software:
			errors.append(f"facts module {ch.facts!r} is for {module.software}, challenge is {ch.software}")
	if ch.software == "notebook":  # one fact per graded variable: nb.<name>, plus nb.<name>.matches for tables
		for name in ch.engine.get("extract") or []:
			provided |= {f"nb.{name}", f"nb.{name}.matches", f"nb.{name}.defined"}

	if ch.max_marks != 100:
		errors.append(f"rubric marks sum to {ch.max_marks}, expected 100")

	seen: set[str] = set()

	def check_criterion(c: Criterion, top_level: bool) -> None:
		where = f"criterion {c.id!r}"
		if c.check not in CHECKS:
			errors.append(f"{where}: unknown check {c.check!r}")
		for name in (c.fact, c.expected_fact):
			if name and provided and name not in provided:
				errors.append(f"{where}: fact {name!r} is not provided by {ch.facts}")
		if c.check == "all":
			if not c.items:
				errors.append(f"{where}: check 'all' needs items")
			for item in c.items:
				check_criterion(item, top_level=False)
		elif c.check != "all" and c.fact is None:
			errors.append(f"{where}: missing fact")
		if top_level:
			if c.marks <= 0:
				errors.append(f"{where}: marks must be > 0")
			for dep in c.depends_on:
				if dep not in seen:
					errors.append(f"{where}: depends_on {dep!r} must refer to an earlier criterion")

	for c in ch.rubric:
		if c.id in seen:
			errors.append(f"duplicate criterion id {c.id!r}")
		check_criterion(c, top_level=True)
		seen.add(c.id)

	if errors:
		raise ChallengeError(f"{ch.id}: " + "; ".join(errors))
