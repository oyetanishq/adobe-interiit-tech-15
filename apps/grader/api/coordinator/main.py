"""Coordinator loop: python -m coordinator.main

- marks submissions "processing" once an executor claims them,
- grades finished jobs (thread pool; executors do the heavy work),
- fails jobs whose executor died or that waited too long in the queue,
- sweeps old preview files.
"""

from __future__ import annotations

import logging
import shutil
import time
from concurrent.futures import ThreadPoolExecutor

from redis import Redis

from app.config import Config
from coordinator.process import Context, process_done
from grader_core.challenges import load_challenges
from grader_core.jobqueue import JobQueue
from grader_core.store import SubmissionStore

log = logging.getLogger("coordinator")

STALE_GRACE_S = 120
QUEUED_STALE_S = 3600
SWEEP_EVERY_S = 900


def build_context(config: type[Config] = Config, redis: Redis | None = None) -> Context:
	challenges = load_challenges(config.CHALLENGES_DIR)
	engines = sorted({"cpp", "python"} | {e for c in challenges.values() for e in c.engines()})  # cpp and python also take playground runs
	queue = JobQueue(config.JOBS_DIR, engines)
	queue.ensure()
	artifacts = config.DATA_DIR / "artifacts"
	artifacts.mkdir(parents=True, exist_ok=True)
	return Context(
		store=SubmissionStore(redis or Redis.from_url(config.REDIS_URL), config.RETENTION_HOURS * 3600),
		queue=queue,
		challenges=challenges,
		artifacts=artifacts,
		job_timeout_s=config.JOB_TIMEOUT_S,
	)


def tick(ctx: Context, pool: ThreadPoolExecutor | None, in_flight: set[str]) -> None:
	q, st = ctx.queue, ctx.store
	for engine in q.engines:
		for token in q.tokens(engine, "running"):
			if q.age_s(engine, "running", token) > ctx.job_timeout_s + STALE_GRACE_S:
				st.fail(token, "timeout", "Evaluation did not finish in time. Please submit again.")
				q.remove(engine, "running", token)
				continue
			sub = st.get(token)
			if sub is not None and sub.status == "queued":
				st.set_status(token, "processing")
		for token in q.tokens(engine, "inbox"):
			if q.age_s(engine, "inbox", token) > QUEUED_STALE_S:
				st.fail(token, "timeout", "The submission waited too long in the queue. Please submit again.")
				q.remove(engine, "inbox", token)
		for token in q.tokens(engine, "staging"):
			if q.age_s(engine, "staging", token) > 600:  # API died mid-upload
				q.remove(engine, "staging", token)
		for job in q.done(engine):
			if job.token in in_flight:
				continue
			in_flight.add(job.token)
			if pool is None:
				try:
					process_done(ctx, engine, job)
				finally:
					in_flight.discard(job.token)
			else:
				pool.submit(_run, ctx, engine, job, in_flight)


def _run(ctx: Context, engine: str, job, in_flight: set[str]) -> None:
	try:
		process_done(ctx, engine, job)
	finally:
		in_flight.discard(job.token)


def sweep(ctx: Context, retention_s: int) -> None:
	cutoff = time.time() - retention_s - 3600
	for d in ctx.artifacts.iterdir():
		try:
			if d.stat().st_mtime < cutoff:
				shutil.rmtree(d, ignore_errors=True)
		except FileNotFoundError:
			pass


def main() -> None:
	logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
	ctx = build_context()
	log.info("coordinator watching engines %s in %s", list(ctx.queue.engines), Config.JOBS_DIR)
	in_flight: set[str] = set()
	last_sweep = 0.0
	with ThreadPoolExecutor(max_workers=Config.COORDINATOR_THREADS) as pool:
		while True:
			try:
				tick(ctx, pool, in_flight)
				if time.time() - last_sweep > SWEEP_EVERY_S:
					sweep(ctx, Config.RETENTION_HOURS * 3600)
					last_sweep = time.time()
			except Exception:
				log.exception("coordinator tick failed")
			time.sleep(0.25)


if __name__ == "__main__":
	main()
