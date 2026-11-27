"""JSON response envelope: {"success": bool, "data"?: any, "error"?: str, "code"?: str}."""

from typing import Any

from flask import jsonify


def ok(data: Any = None, status: int = 200):
	body: dict[str, Any] = {"success": True}
	if data is not None:
		body["data"] = data
	return jsonify(body), status


def fail(error: str, status: int = 400, code: str | None = None):
	body: dict[str, Any] = {"success": False, "error": error}
	if code:
		body["code"] = code
	return jsonify(body), status
