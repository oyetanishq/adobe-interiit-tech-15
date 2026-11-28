from flask import Flask

from app.routes.challenges import challenges_bp
from app.routes.health import health_bp
from app.routes.runs import runs_bp
from app.routes.submissions import submissions_bp


def register_routes(app: Flask) -> None:
	app.register_blueprint(health_bp)
	app.register_blueprint(challenges_bp, url_prefix="/api/v1/challenges")
	app.register_blueprint(submissions_bp, url_prefix="/api/v1/submissions")
	app.register_blueprint(runs_bp, url_prefix="/api/v1/runs")
