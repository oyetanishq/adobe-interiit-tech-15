import logging

from flask import Flask
from redis import Redis
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import Config
from app.extensions import limiter
from app.response import fail
from app.routes import register_routes
from app.state import State
from grader_core.challenges import load_challenges
from grader_core.jobqueue import JobQueue
from grader_core.store import SubmissionStore


def create_app(config: type[Config] = Config, redis: Redis | None = None) -> Flask:
	logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
	app = Flask(__name__)
	app.config.from_object(config)

	challenges = load_challenges(config.CHALLENGES_DIR)  # invalid challenge config fails fast
	max_mb = max((c.definition.submission.max_size_mb for c in challenges.values()), default=20)  # an empty bank: the per-challenge default
	app.config["MAX_CONTENT_LENGTH"] = (max_mb + 1) * 1024 * 1024

	if config.TRUSTED_PROXIES:
		app.wsgi_app = ProxyFix(app.wsgi_app, x_for=config.TRUSTED_PROXIES, x_proto=config.TRUSTED_PROXIES)  # type: ignore[method-assign]

	redis = redis or Redis.from_url(config.REDIS_URL)
	# cpp and python also take playground runs
	jobs = JobQueue(config.JOBS_DIR, sorted({"cpp", "python"} | {e for c in challenges.values() for e in c.engines()}))
	jobs.ensure()
	app.extensions["grader"] = State(
		redis=redis,
		store=SubmissionStore(redis, config.RETENTION_HOURS * 3600),
		jobs=jobs,
		challenges=challenges,
		data_dir=config.DATA_DIR,
	)

	app.config.setdefault("RATELIMIT_STORAGE_URI", config.REDIS_URL)
	limiter.init_app(app)

	register_routes(app)

	@app.errorhandler(RequestEntityTooLarge)
	def too_large(_):
		return fail(f"The file exceeds the {max_mb} MB limit.", 413, "file_too_large")

	@app.errorhandler(429)
	def rate_limited(_):
		return fail("Too many submissions. Please wait a minute and try again.", 429, "rate_limited")

	@app.errorhandler(HTTPException)
	def http_error(e: HTTPException):
		return fail(e.description or e.name, e.code or 500, (e.name or "error").lower().replace(" ", "_"))

	@app.errorhandler(Exception)
	def internal_error(e: Exception):
		app.logger.exception("unhandled error")
		return fail("Internal server error.", 500, "internal_error")

	@app.after_request
	def security_headers(resp):
		resp.headers.setdefault("X-Content-Type-Options", "nosniff")
		return resp

	return app
