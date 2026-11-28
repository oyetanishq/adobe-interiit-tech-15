"""Grade one finished executor job: model.json → evaluator → LLM → Redis."""

from __future__ import annotations

import json
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from grader_core import playground
from grader_core.challenges import LoadedChallenge
from grader_core.evaluator import evaluate
from grader_core.feedback import FeedbackError, LLMConfig, generate_feedback
from grader_core.jobqueue import DoneJob, JobQueue
from grader_core.store import TERMINAL, SubmissionStore
from grader_core.visual import build_visual

log = logging.getLogger(__name__)

MAX_MODEL_BYTES = 50 * 1024 * 1024


@dataclass
class Context:
	store: SubmissionStore
	queue: JobQueue
	challenges: dict[str, LoadedChallenge]
	artifacts: Path
	job_timeout_s: int


def process_done(ctx: Context, engine: str, job: DoneJob) -> None:
	token = job.token
	st = ctx.store
	if not st.claim(token, ctx.job_timeout_s + 600):  # another coordinator replica has it
		return
	try:
		sub = st.get(token)
		if sub is None or sub.status in TERMINAL:
			return
		if playground.is_run(sub.challenge_id):
			_finish_run(ctx, token, job, sub.challenge_id[len(playground.PREFIX) :])
			return
		ch = ctx.challenges.get(sub.challenge_id)
		if ch is None:
			st.fail(token, "internal_error", "The challenge no longer exists.")
			return

		result = job.result()
		status = result.get("status")
		if status == "timeout":
			st.fail(token, "timeout", result.get("message") or "The engineering application took too long.")
			return
		model_path = job.output("model.json")
		if status != "ok" or model_path is None:
			st.fail(token, "processing_failed", result.get("message") or "The engineering application could not process this file.")
			return
		if model_path.stat().st_size > MAX_MODEL_BYTES:
			st.fail(token, "processing_failed", "The extracted model is too large.")
			return
		try:
			model = json.loads(model_path.read_text())  # untrusted data from the executor
		except (json.JSONDecodeError, UnicodeDecodeError):
			st.fail(token, "processing_failed", "The engineering application produced unreadable output.")
			return
		fatal = model.get("fatal") if isinstance(model, dict) else {"code": "processing_failed", "message": "Malformed output."}
		if fatal:
			code = {"corrupt_file": "invalid_file"}.get(fatal.get("code"), fatal.get("code") or "processing_failed")
			st.fail(token, str(code), str(fatal.get("message") or "The file could not be processed.")[:500])
			return

		st.set_status(token, "evaluating")
		report = evaluate(ch.definition, model, challenge_files=ch)
		preview_url = _keep_preview(ctx, token, job)
		visual = _visual(ch, model, preview_url)

		st.set_status(token, "feedback")
		feedback, feedback_error = _feedback(ch, report, model)
		st.save_result(
			token,
			{
				"token": token,
				"challenge": {"id": ch.id, "version": ch.definition.version, "title": ch.definition.title, "software": ch.definition.software},
				"report": report.model_dump(exclude={"challenge_id", "challenge_version"}),
				"feedback": feedback,
				"feedback_error": feedback_error,
				"visual": visual,
			},
		)
		st.set_status(token, "completed")
		log.info("submission %s… %s scored %s/%s", token[:6], ch.id, report.obtained_marks, report.total_marks)
	except Exception:
		log.exception("submission %s… failed in coordinator", token[:6])
		st.fail(token, "internal_error", "An internal error occurred while evaluating the submission.")
	finally:
		ctx.queue.remove(engine, "done", token)


def _finish_run(ctx: Context, token: str, job: DoneJob, tool: str) -> None:
	"""A playground run: no grading, just the output."""
	st = ctx.store
	result = job.result()
	if result.get("status") == "timeout":
		st.fail(token, "timeout", result.get("message") or "The run took too long.")
		return
	model_path = job.output("model.json")
	if result.get("status") != "ok" or model_path is None or model_path.stat().st_size > MAX_MODEL_BYTES:
		st.fail(token, "processing_failed", result.get("message") or "The run could not be finished.")
		return
	try:
		model = json.loads(model_path.read_text())  # untrusted data from the executor
	except (json.JSONDecodeError, UnicodeDecodeError):
		st.fail(token, "processing_failed", "The run produced unreadable output.")
		return
	if not isinstance(model, dict) or tool not in playground.TOOLS:
		st.fail(token, "processing_failed", "The run produced unreadable output.")
		return
	if model.get("fatal"):
		st.fail(token, "invalid_file", str(model["fatal"].get("message") or "The code could not be run.")[:500])
		return
	st.save_result(token, {"token": token, "playground": playground.output(tool, model)})
	st.set_status(token, "completed")


def _keep_preview(ctx: Context, token: str, job: DoneJob) -> str | None:
	preview = job.output("preview.stl")
	if preview is None:
		return None
	dest = ctx.artifacts / token
	dest.mkdir(parents=True, exist_ok=True)
	shutil.copyfile(preview, dest / "preview.stl")
	return f"/api/v1/submissions/{token}/preview"


def _visual(ch: LoadedChallenge, model: dict[str, Any], preview_url: str | None) -> dict[str, Any] | None:
	try:
		return build_visual(ch, model, preview_url)
	except Exception:
		log.exception("visual generation failed")
		return None


def _feedback(ch: LoadedChallenge, report, model: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
	llm = LLMConfig.from_env()
	if llm is None:
		return None, "AI feedback is not configured on this server. Your marks are not affected."
	try:
		return generate_feedback(llm, ch, report, model=model).model_dump(), None
	except FeedbackError as e:
		log.warning("LLM feedback failed: %s", e)
		return None, "AI feedback is unavailable right now. Your marks are not affected."
