FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

# Dependencies first, so code changes don't reinstall them
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY seed ./seed
# The course catalogue and grade scale are the roadmap engine's seed files: one copy, shared with it.
# `catalogue` is an extra build context, set in docker-compose.yml.
COPY --from=catalogue courses.csv rules.json ./catalogue/
ENV CATALOGUE_DIR=catalogue
COPY README.md alembic.ini ./
RUN uv sync --frozen --no-dev

EXPOSE 8080
CMD ["/app/.venv/bin/uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8080"]
