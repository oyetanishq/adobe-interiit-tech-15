"""Evaluation report shapes (PRD §8.3)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

CriterionStatus = Literal["passed", "partial", "failed", "not_evaluated"]


class CriterionResult(BaseModel):
	id: str
	label: str
	max_marks: int
	awarded_marks: int
	status: CriterionStatus
	expected: Any = None
	actual: Any = None
	unit: str | None = None
	tolerance: float | None = None
	explanation: str


class AppInfo(BaseModel):
	name: str
	version: str | None = None


class Report(BaseModel):
	challenge_id: str
	challenge_version: int
	total_marks: int
	obtained_marks: int
	percentage: float
	criteria: list[CriterionResult]
	app: AppInfo
	evaluator_version: str
	warnings: list[str] = Field(default_factory=list)

	@property
	def failed(self) -> list[CriterionResult]:
		return [c for c in self.criteria if c.status != "passed"]
