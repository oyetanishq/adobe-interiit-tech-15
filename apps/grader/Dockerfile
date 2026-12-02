# Grader API (Flask + gunicorn) and coordinator (python -m coordinator.main). Build context: apps/grader.
# Challenges are not baked in: compose mounts the question seed at /questions (CHALLENGES_DIR); on Cloud Run
# deploy/cloudrun/Dockerfile.bank copies it in.
FROM python:3.12-slim-bookworm

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

WORKDIR /app
# Dependencies first (cached layer)
COPY pyproject.toml uv.lock .python-version ./
COPY api/pyproject.toml api/
COPY core/pyproject.toml core/
RUN --mount=from=ghcr.io/astral-sh/uv:0.11.21,source=/uv,target=/bin/uv \
	uv sync --frozen --no-dev --package grader-api --no-install-workspace

COPY core core
COPY api api
RUN --mount=from=ghcr.io/astral-sh/uv:0.11.21,source=/uv,target=/bin/uv \
	uv sync --frozen --no-dev --package grader-api

# /jobs is shared with the executors: owned by this user, closed to everyone else (the
# executors' sandbox user must not read other jobs). /data holds preview artifacts.
RUN useradd -u 10001 -M -s /usr/sbin/nologin grader \
	&& mkdir -p /jobs /data/artifacts \
	&& chown -R grader:grader /jobs /data && chmod 0700 /jobs
USER grader

ENV PATH=/app/.venv/bin:$PATH DATA_DIR=/data JOBS_DIR=/jobs APP_ENV=production
WORKDIR /app/api
EXPOSE 8080
CMD ["sh", "-c", "exec gunicorn -w 2 --threads 4 -b 0.0.0.0:${PORT:-8080} --access-logfile - main:app"]
