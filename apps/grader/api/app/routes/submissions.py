import logging
import re
from datetime import UTC, datetime

from flask import Blueprint, current_app, request, send_file

from app.extensions import limiter
from app.response import fail, ok
from app.state import state
from grader_core.store import Submission, new_token, now_iso
from grader_core.validation import UploadRejected, extension_of, validate_upload

log = logging.getLogger(__name__)
submissions_bp = Blueprint("submissions", __name__)

TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,64}$")
ACTIVE = {"processing", "evaluating", "feedback"}
QUEUED_STALE_S = 3600


def _rate_limit() -> str:
	return current_app.config["SUBMISSION_RATE_LIMIT"]


def _limits_disabled() -> bool:
	return not current_app.config.get("RATELIMIT_ENABLED", True)


@submissions_bp.post("")
@limiter.limit(_rate_limit, exempt_when=_limits_disabled)
def create_submission():
	s = state()
	challenge_id = (request.form.get("challenge_id") or "").strip()
	ch = s.challenges.get(challenge_id)
	if ch is None:
		return fail("Unknown challenge.", 400, "unknown_challenge")
	upload = request.files.get("file")
	if upload is None or not upload.filename:
		return fail("Attach a project file to submit.", 400, "missing_file")

	ext = extension_of(upload.filename)
	formats = ch.definition.submission.formats
	if ext not in formats:
		return fail(f"Unsupported file type '{ext or 'none'}'. This challenge accepts: {', '.join(formats)}.", 400, "unsupported_format")

	language = None
	if ch.definition.software == "code":
		language = ch.language_for(ext, (request.form.get("language") or "").strip() or None)
		if language is None:
			langs = ", ".join(ch.definition.languages)
			return fail(f"This file doesn't match an allowed language ({langs}).", 400, "unsupported_language")
		engine = language
	else:
		engine = ch.engines()[0]
	if s.jobs.depth(engine) >= current_app.config["MAX_QUEUE_DEPTH"]:
		return fail("The evaluation queue is full. Please try again in a few minutes.", 503, "busy")

	token = new_token()
	folder = s.jobs.staging_dir(engine, token)
	path = folder / f"input{ext}"  # fixed server-side name; the user's filename is never used on disk
	try:
		upload.save(path)
		validate_upload(path, ext, ch.definition)
	except UploadRejected as e:
		s.jobs.discard_staged(engine, token)
		return fail(e.message, e.http_status, e.code)
	except Exception:
		s.jobs.discard_staged(engine, token)
		log.exception("failed to store upload")
		return fail("The upload could not be stored. Please try again.", 500, "storage_error")

	ts = now_iso()
	s.store.create(
		Submission(
			token=token,
			challenge_id=ch.id,
			challenge_version=ch.definition.version,
			software=engine,
			ext=ext,
			status="queued",
			created_at=ts,
			updated_at=ts,
		)
	)
	try:
		s.jobs.submit(engine, token, {"token": token, "engine": engine, "ext": ext, "timeout_s": current_app.config["JOB_TIMEOUT_S"], "params": ch.job_params(language)})
	except Exception:
		log.exception("enqueue failed")
		s.store.fail(token, "internal_error", "The submission could not be queued.")
		s.jobs.discard_staged(engine, token)
		return fail("The submission could not be queued. Please try again.", 503, "queue_error")
	log.info("submission %s… queued for %s", token[:6], ch.id)
	return ok({"token": token, "status": "queued"}, 201)


def _load(token: str):
	if not TOKEN_RE.match(token):
		return None
	return state().store.get(token)


def _age_s(iso: str) -> float:
	return (datetime.now(UTC) - datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)).total_seconds()


@submissions_bp.get("/<token>/status")
def get_status(token: str):
	sub = _load(token)
	if sub is None:
		return fail("Submission not found or expired.", 404, "not_found")
	# A worker that died mid-job leaves the status hanging; surface it as a timeout.
	limit = current_app.config["JOB_TIMEOUT_S"] + 120
	if sub.status in ACTIVE and _age_s(sub.updated_at) > limit:
		state().store.fail(token, "timeout", "Evaluation did not finish in time. Please submit again.")
		sub = _load(token) or sub
	elif sub.status == "queued" and _age_s(sub.created_at) > QUEUED_STALE_S:
		state().store.fail(token, "timeout", "The submission waited too long in the queue. Please submit again.")
		sub = _load(token) or sub
	return ok(sub.public())


@submissions_bp.get("/<token>/result")
def get_result(token: str):
	sub = _load(token)
	if sub is None:
		return fail("Submission not found or expired.", 404, "not_found")
	if sub.status != "completed":
		return fail("The evaluation is not complete yet.", 409, "not_ready")
	result = state().store.get_result(token)
	if result is None:
		return fail("Submission not found or expired.", 404, "not_found")
	return ok(result)


@submissions_bp.get("/<token>/preview")
def get_preview(token: str):
	sub = _load(token)
	path = state().artifacts / token / "preview.stl"
	if sub is None or not path.is_file():
		return fail("Preview not available.", 404, "not_found")
	return send_file(path, mimetype="model/stl", download_name="preview.stl", max_age=3600)
