from flask import Blueprint, jsonify

from app.state import state

health_bp = Blueprint("health", __name__)


@health_bp.get("/health")
def health():
	"""Always 200 so orchestrators keep the API alive; callers read the fields."""
	s = state()
	try:
		s.redis.ping()
		redis_status = "ok"
		queued = {engine: s.jobs.depth(engine) for engine in s.jobs.engines}
	except Exception:
		redis_status, queued = "down", None
	return jsonify({"status": "ok" if redis_status == "ok" else "degraded", "redis": redis_status, "queued": queued, "challenges": len(s.challenges)})
