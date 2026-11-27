import mimetypes

from flask import Blueprint, send_file

from app.response import fail, ok
from app.state import state

challenges_bp = Blueprint("challenges", __name__)


@challenges_bp.get("")
def list_challenges():
	return ok([c.summary() for c in state().challenges.values()])


@challenges_bp.get("/<challenge_id>")
def get_challenge(challenge_id: str):
	ch = state().challenges.get(challenge_id)
	if ch is None:
		return fail("Challenge not found.", 404, "not_found")
	return ok(ch.detail(files_url=f"/api/v1/challenges/{ch.id}/files"))


@challenges_bp.get("/<challenge_id>/files")
def list_files(challenge_id: str):
	ch = state().challenges.get(challenge_id)
	if ch is None:
		return fail("Challenge not found.", 404, "not_found")
	files = ([ch.drawing] if ch.drawing else []) + ch.files
	return ok([{"name": f.name, "size": f.size, "url": f"/api/v1/challenges/{ch.id}/files/{f.name}"} for f in files])


@challenges_bp.get("/<challenge_id>/files/<name>")
def download_file(challenge_id: str, name: str):
	ch = state().challenges.get(challenge_id)
	f = ch.downloadable(name) if ch else None  # exact-name lookup in an allowlist: no path traversal
	if f is None:
		return fail("File not found.", 404, "not_found")
	is_drawing = ch.drawing is not None and f.name == ch.drawing.name  # type: ignore[union-attr]
	mime = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
	resp = send_file(f.path, mimetype=mime, as_attachment=not is_drawing, download_name=f.name, max_age=300)
	resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
	return resp
