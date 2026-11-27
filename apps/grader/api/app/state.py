"""Process-wide services, created once by create_app()."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from flask import current_app
from redis import Redis

from grader_core.challenges import LoadedChallenge
from grader_core.jobqueue import JobQueue
from grader_core.store import SubmissionStore


@dataclass
class State:
	redis: Redis
	store: SubmissionStore
	jobs: JobQueue
	challenges: dict[str, LoadedChallenge]
	data_dir: Path

	@property
	def artifacts(self) -> Path:
		return self.data_dir / "artifacts"


def state() -> State:
	return current_app.extensions["grader"]
