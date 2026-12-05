# Build stage: uv installs the dependencies into /app/.venv. uv's download cache lives in a BuildKit
# cache mount, so it speeds up rebuilds without ending up in the image.
FROM python:3.12-slim AS build

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

# Dependencies first, so code changes don't reinstall them
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY README.md alembic.ini ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# Runtime stage: only the venv, the code and the seed files; no uv. Same /app paths as the build stage,
# so the venv's scripts and its link to src keep working.
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PATH=/app/.venv/bin:$PATH

COPY --from=build /app/.venv ./.venv
COPY --from=build /app/src ./src
COPY --from=build /app/README.md /app/alembic.ini ./
# Data: extra build contexts (`seed` = data/seed, `knowledge_base` = data/knowledge_base), set in docker-compose.yml
COPY --from=seed . ./data/seed
COPY --from=knowledge_base . ./data/knowledge_base

# data/seed is what goes into the database, one CSV per table (api.seed loads it into an empty database). data/knowledge_base is
# the engine's knowledge base and also the course catalogue (one copy); data/knowledge_base/questions is the question bank,
# synced into the questions table at startup.
ENV SEED_DIR=/app/data/seed KB_DIR=/app/data/knowledge_base CATALOGUE_DIR=/app/data/knowledge_base ENGINE_SEED_DIR=/app/data/knowledge_base \
    QUESTIONS_DIR=/app/data/knowledge_base/questions LITELLM_LOCAL_MODEL_COST_MAP=True

EXPOSE 8080
CMD ["/app/.venv/bin/uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8080"]
