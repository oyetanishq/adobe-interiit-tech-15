import os
from pathlib import Path

GRADER_ROOT = Path(__file__).resolve().parents[2]  # apps/grader (/app inside the image)
# Local default: the repo's question seed (docs/assessment/question-bank.md). Inside the image there is no repo above /app;
# compose mounts the seed at /questions and sets CHALLENGES_DIR=/questions.
BANK = GRADER_ROOT.parents[1] / "data" / "seed" / "questions" if len(GRADER_ROOT.parents) > 1 else Path("/questions")


def _int(name: str, default: int) -> int:
	return int(os.getenv(name, str(default)))


class Config:
	PORT = _int("PORT", 8080)
	APP_ENV = os.getenv("APP_ENV", "development")
	DEBUG = APP_ENV == "development"
	REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
	CHALLENGES_DIR = Path(os.getenv("CHALLENGES_DIR", str(BANK)))
	DATA_DIR = Path(os.getenv("DATA_DIR", str(GRADER_ROOT / ".data")))  # preview artifacts
	JOBS_DIR = Path(os.getenv("JOBS_DIR", str(GRADER_ROOT / ".data" / "jobs")))  # shared with executors
	COORDINATOR_THREADS = _int("COORDINATOR_THREADS", 4)
	RETENTION_HOURS = _int("RETENTION_HOURS", 24)
	JOB_TIMEOUT_S = _int("JOB_TIMEOUT_S", 180)
	MAX_QUEUE_DEPTH = _int("MAX_QUEUE_DEPTH", 50)
	PLAYGROUND_MAX_QUEUE = _int("PLAYGROUND_MAX_QUEUE", 10)  # playground runs waiting per executor
	SUBMISSION_RATE_LIMIT = os.getenv("SUBMISSION_RATE_LIMIT", "10 per minute;100 per day")
	TRUSTED_PROXIES = _int("TRUSTED_PROXIES", 0)  # number of reverse proxies in front of the API
	RATELIMIT_ENABLED = os.getenv("RATELIMIT_ENABLED", "true").lower() == "true"
	RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", REDIS_URL)
