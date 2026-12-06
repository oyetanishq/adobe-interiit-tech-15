from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from psycopg_pool import PoolTimeout
from starlette.routing import Route

from api.config import get_settings

log = logging.getLogger("api")
from api.db import close_pool, connect, redis_client
from api.migrate import run_migrations
from api.bank import bank, reload as reload_bank
from api.engine import kb
from api import engine, mcp_server, proactive, questions, reprocess, seed, shared_topics
from api.interview import items as interview_items
from api.routes import acads, admin, admin_courses, admin_data, auth, calendar, chat, checks, circle_calls, circles, dashboard, guidance, health, interview, learner_model, mastery, mcp_tokens, notifications, onboarding, opportunities, plan, playground, practice, profile, reviews, rewards, sessions, sets, studio, tracks


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Fail fast if Postgres or Redis is down (run `make up`): apply migrations, load the seed into a new database
    # (data/seed, api.seed), then check Redis
    run_migrations()
    with connect() as db:
        if (added := seed.load_if_empty(db)) is not None:
            log.info("loaded the seed: %d rows", sum(added.values()))
        questions.sync(db)  # the question seed into its table (only what changed)
        interview_items.sync(db)  # Interview Studio's own seed (docs/assessment/ai-interviewer.md), the same way
        shared_topics.apply(db)  # rows saved before a topic merge get the current ids (docs/roadmap/shared-skills.md)
        # the course catalogue is served from its tables, which an admin can edit (docs/data-control/README.md)
        engine.want_generation(reprocess.current_generation(db))
    reload_bank()
    interview_items.reload()
    redis_client.ping()
    kb()  # load and validate the engine's seed once
    bank()  # and the question bank
    if get_settings().buddy_loop:
        proactive.start_loop()  # the proactive buddy's checks (docs/community/proactive-buddy.md)
    if get_settings().data_changes_loop:
        reprocess.start_listener()  # re-processing after edits made outside the admin routes (docs/data-control/README.md)
    async with mcp_server.running():  # Kibo as an MCP server (docs/mcp/README.md)
        yield
    proactive.stop_loop()
    reprocess.stop_listener()
    redis_client.close()
    close_pool()


def create_app() -> FastAPI:
    settings = get_settings()

    if "*" in settings.cors_origins:
        # With credentials on, Starlette would echo back any origin, letting every website use the session cookie
        raise RuntimeError("CORS_ORIGINS must list exact origins, not '*'")

    app = FastAPI(title="Kibo API", lifespan=lifespan)

    # Registered before CORS, so it sits inside it: an unexpected error still gets CORS headers and the
    # browser shows "something went wrong" instead of "can't reach the server".
    @app.middleware("http")
    async def unexpected_errors(request: Request, call_next):  # type: ignore[no-untyped-def]
        try:
            return await call_next(request)
        except PoolTimeout:
            # every database connection busy for DB_POOL_TIMEOUT_S (api/db.py): overloaded, not broken
            log.warning("no free database connection for %s %s", request.method, request.url.path)
            return JSONResponse({"detail": "Kibo is busy right now. Try again in a moment."}, status_code=503, headers={"Retry-After": "5"})
        except Exception:
            log.exception("unhandled error on %s %s", request.method, request.url.path)
            return JSONResponse({"detail": "Something went wrong on the server. Try again."}, status_code=500)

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
    app.include_router(admin_data.router)
    app.include_router(admin_courses.router)
    app.include_router(profile.router)
    app.include_router(profile.photos)
    app.include_router(onboarding.router)
    app.include_router(plan.router)
    app.include_router(dashboard.router)
    app.include_router(checks.router)
    app.include_router(practice.router)
    app.include_router(playground.router)
    app.include_router(mastery.router)
    app.include_router(sets.router)
    app.include_router(interview.router)
    app.include_router(chat.router)
    app.include_router(acads.router)
    app.include_router(calendar.router)
    app.include_router(notifications.router)
    app.include_router(studio.router)
    app.include_router(opportunities.router)
    app.include_router(circles.router)
    app.include_router(circle_calls.router)
    app.include_router(circle_calls.hooks)
    app.include_router(learner_model.router)
    app.include_router(tracks.router)
    app.include_router(guidance.router)
    app.include_router(reviews.router)
    app.include_router(rewards.router)
    app.include_router(mcp_tokens.router)
    # A plain route, not a mount: a mount would redirect /mcp to /mcp/, and MCP clients POST to the exact URL
    app.router.routes.append(Route("/mcp", endpoint=mcp_server.gate, methods=["GET", "POST", "DELETE"]))

    return app


app = create_app()
