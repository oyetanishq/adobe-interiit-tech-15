"""Submission state in Redis (no database).

Keys expire after the retention period, which is the automatic cleanup the PRD asks for.

- ``grader:sub:{token}``         submission record (JSON)
- ``grader:sub:{token}:result``  final result (JSON)
- ``grader:sub:{token}:lock``    worker claim, prevents duplicate processing
"""

from __future__ import annotations

import json
import secrets
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel
from redis import Redis

Status = Literal["queued", "processing", "evaluating", "feedback", "completed", "failed"]
TERMINAL: set[str] = {"completed", "failed"}


def now_iso() -> str:
	return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_token() -> str:
	return secrets.token_urlsafe(24)


class SubmissionError(BaseModel):
	code: str
	message: str


class Submission(BaseModel):
	token: str
	challenge_id: str
	challenge_version: int
	software: str
	ext: str
	status: Status = "queued"
	error: SubmissionError | None = None
	created_at: str
	updated_at: str

	def public(self) -> dict[str, Any]:
		return {
			"token": self.token,
			"challenge_id": self.challenge_id,
			"status": self.status,
			"error": self.error.model_dump() if self.error else None,
			"created_at": self.created_at,
			"updated_at": self.updated_at,
		}


class SubmissionStore:
	def __init__(self, redis: Redis, retention_seconds: int):
		self.r = redis
		self.retention = retention_seconds

	@staticmethod
	def _key(token: str, suffix: str = "") -> str:
		return f"grader:sub:{token}{suffix}"

	def create(self, sub: Submission) -> None:
		if not self.r.set(self._key(sub.token), sub.model_dump_json(), ex=self.retention, nx=True):
			raise RuntimeError("token collision")

	def get(self, token: str) -> Submission | None:
		raw = self.r.get(self._key(token))
		return Submission.model_validate_json(raw) if raw else None

	def set_status(self, token: str, status: Status, error: SubmissionError | None = None) -> Submission | None:
		sub = self.get(token)
		if sub is None:
			return None
		sub.status = status
		sub.error = error
		sub.updated_at = now_iso()
		self.r.set(self._key(token), sub.model_dump_json(), keepttl=True)
		return sub

	def fail(self, token: str, code: str, message: str) -> None:
		self.set_status(token, "failed", SubmissionError(code=code, message=message))

	def claim(self, token: str, ttl_seconds: int) -> bool:
		return bool(self.r.set(self._key(token, ":lock"), "1", ex=ttl_seconds, nx=True))

	def release(self, token: str) -> None:
		self.r.delete(self._key(token, ":lock"))

	def save_result(self, token: str, result: dict[str, Any]) -> None:
		ttl = self.r.ttl(self._key(token))
		self.r.set(self._key(token, ":result"), json.dumps(result), ex=ttl if ttl and ttl > 0 else self.retention)

	def get_result(self, token: str) -> dict[str, Any] | None:
		raw = self.r.get(self._key(token, ":result"))
		return json.loads(raw) if raw else None

	def has_result(self, token: str) -> bool:
		return bool(self.r.exists(self._key(token, ":result")))
