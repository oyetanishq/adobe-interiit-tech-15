"""Playground runs: POST code, poll /api/v1/submissions/<token>/status, then read .../result.

The result is ``{"token", "playground": {...}}``: the program's output, the query's table or the
notebook's cells (see grader_core.playground). Nothing is graded.
"""

import logging

from flask import Blueprint, current_app, request

from app.response import fail, ok
from app.state import state
from grader_core import playground
from grader_core.store import Submission, new_token, now_iso
from grader_core.validation import UploadRejected, _check_notebook

log = logging.getLogger(__name__)
runs_bp = Blueprint("runs", __name__)


@runs_bp.post("")
def create_run():
	s = state()
	body = request.get_json(silent=True) or {}
	tool = str(body.get("tool") or "")
	code = body.get("code")
	stdin = body.get("stdin") or ""
	dataset = str(body.get("dataset") or "empty")
	if tool not in playground.TOOLS:
		return fail(f"Unknown tool; use one of {', '.join(playground.TOOLS)}.", 400, "unknown_tool")
	if not isinstance(code, str) or not code.strip():
		return fail("There is no code to run.", 400, "missing_code")
	if not isinstance(stdin, str):
		return fail("The input must be text.", 400, "invalid_input")
	if len(code.encode()) > playground.MAX_SOURCE_BYTES or len(stdin.encode()) > playground.MAX_STDIN_BYTES:
		return fail("The code or the input is too large.", 413, "too_large")
	if dataset not in playground.datasets():
		return fail("Unknown sample database.", 400, "unknown_dataset")

	t = playground.TOOLS[tool]
	# Playground runs get a small share of the queue, so they never hold up graded submissions.
	if s.jobs.depth(t.engine) >= current_app.config["PLAYGROUND_MAX_QUEUE"]:
		return fail("The runners are busy. Please try again in a moment.", 503, "busy")

	token = new_token()
	folder = s.jobs.staging_dir(t.engine, token)
	path = folder / f"input{t.ext}"
	try:
		path.write_text(code, encoding="utf-8")
		if t.runner == "notebook":
			_check_notebook(path)
	except UploadRejected as e:
		s.jobs.discard_staged(t.engine, token)
		return fail(e.message, e.http_status, e.code)

	ts = now_iso()
	s.store.create(Submission(token=token, challenge_id=f"{playground.PREFIX}{tool}", challenge_version=1, software=t.engine, ext=t.ext, created_at=ts, updated_at=ts))
	try:
		s.jobs.submit(t.engine, token, {"token": token, "engine": t.engine, "ext": t.ext, "timeout_s": 120, "params": playground.job_params(tool, stdin, dataset)})
	except Exception:
		log.exception("playground enqueue failed")
		s.store.fail(token, "internal_error", "The run could not be queued.")
		s.jobs.discard_staged(t.engine, token)
		return fail("The run could not be queued. Please try again.", 503, "queue_error")
	return ok({"token": token, "status": "queued"}, 201)


@runs_bp.get("/datasets")
def list_datasets():
	return ok({"datasets": playground.datasets()})
