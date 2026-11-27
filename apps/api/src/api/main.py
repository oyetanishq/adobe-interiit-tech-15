from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.config import get_settings
from api.db import redis_client
from api.migrate import run_migrations
from api.routes import admin, auth, health, profile, sessions


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Fail fast if Postgres or Redis is down (run `make up`): apply migrations (schema + seed), then check Redis
    run_migrations()
    redis_client.ping()
    yield
    redis_client.close()


def create_app() -> FastAPI:
    settings = get_settings()

    if "*" in settings.cors_origins:
        # With credentials on, Starlette would echo back any origin, letting every website use the session cookie
        raise RuntimeError("CORS_ORIGINS must list exact origins, not '*'")

    app = FastAPI(title="Learning Buddy API", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(sessions.router)
    app.include_router(admin.router)
    app.include_router(profile.router)

    return app


app = create_app()
