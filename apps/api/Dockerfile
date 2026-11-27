FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

# Dependencies first, so code changes don't reinstall them
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
# Seed files: an extra build context (`seed` = data/seed), set in docker-compose.yml
COPY --from=seed . ./data/seed
COPY README.md alembic.ini ./
RUN uv sync --frozen --no-dev

# data/seed/roadmap is the engine's knowledge base and also the course catalogue (one copy). The question bank is mounted at /bank.
ENV SEED_DIR=/app/data/seed CATALOGUE_DIR=/app/data/seed/roadmap ENGINE_SEED_DIR=/app/data/seed/roadmap \
    BANK_DIR=/bank MEMORY_DIR=/data/memory LITELLM_LOCAL_MODEL_COST_MAP=True
RUN mkdir -p /data/memory

EXPOSE 8080
CMD ["/app/.venv/bin/uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8080"]
