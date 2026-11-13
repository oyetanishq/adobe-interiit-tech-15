# api

Learning Buddy backend (FastAPI, managed with uv) — :8080

```bash
cp .env.example .env
uv sync
uv run fastapi dev src/api/main.py --port 8080   # dev server with reload
uv run api                                       # or: run via the project script (reads .env)
```

Interactive docs at <http://localhost:8080/docs>.
