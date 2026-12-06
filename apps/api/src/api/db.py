import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import Annotated

import anyio
import psycopg
import redis
from fastapi import Depends
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from api.config import get_settings

# One client for the whole app; it is thread-safe and keeps its own connection pool.
redis_client = redis.Redis.from_url(get_settings().redis_url, decode_responses=True)

# Postgres connections come from one pool per api process, opened on first use (each uvicorn worker gets its own).
# Opening a connection per request cost tens of milliseconds, and with many requests at once Postgres ran out of
# connections ("too many clients"): docs/stress-testing/README.md. DB_POOL_SIZE per process, times the processes,
# must stay below Postgres's max_connections (100 by default). A request that waits DB_POOL_TIMEOUT_S for a free
# connection gets a 503 (api/main.py).
_pool: ConnectionPool[psycopg.Connection[DictRow]] | None = None
_pool_lock = threading.Lock()


def _configure(conn: psycopg.Connection[DictRow]) -> None:
    # autocommit: every statement commits on its own (wrap several in `with conn.transaction():`)
    conn.autocommit = True


def _reset(conn: psycopg.Connection[DictRow]) -> None:
    """Before a connection goes back to the pool: undo whatever the last user set for its session, so nothing leaks
    to the next request (admin routes set kibo.source and kibo.actor_id; the data-change listener LISTENs; the bell
    takes a session advisory lock)."""
    conn.execute("RESET ALL")
    conn.execute("UNLISTEN *")
    conn.execute("SELECT pg_advisory_unlock_all()")


def pool() -> ConnectionPool[psycopg.Connection[DictRow]]:
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                s = get_settings()
                _pool = ConnectionPool(
                    s.database_url,
                    min_size=1,
                    max_size=s.db_pool_size,
                    timeout=s.db_pool_timeout_s,
                    # kibo.source: the app's own writes (a student answering, the buddy's loop) are not admin edits, so
                    # the data_change trigger skips them. An admin's request sets 'admin_api' (routes/admin.py); a
                    # connection without it (Adminer, psql) is recorded as 'adminer' (docs/data-control/README.md).
                    # RESET ALL in _reset returns to this value, since it is the session's default.
                    kwargs={"row_factory": dict_row, "options": "-c kibo.source=app"},
                    configure=_configure,
                    reset=_reset,
                    check=ConnectionPool.check_connection,
                    name="api",
                    open=True,
                )
    return _pool


@contextmanager
def connect() -> Iterator[psycopg.Connection[DictRow]]:
    """A connection from the pool for the `with` block, returned to the pool after it."""
    with pool().connection() as conn:
        yield conn


def close_pool() -> None:
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None


_limiters: dict[str, anyio.CapacityLimiter] = {}


async def get_db() -> AsyncIterator[psycopg.Connection[DictRow]]:
    """A request's connection, taken and given back on threads of their own. FastAPI runs sync routes and sync
    dependencies on one shared pool of 40 threads. Taking a connection there let 40 requests sit waiting for one while
    the requests that held the connections waited for a thread to run their route (and the same for giving one
    back): the api stalled until the pool timed out (docs/stress-testing/README.md). Here a request waiting for a
    connection waits without a thread."""
    if not _limiters:
        _limiters["take"] = anyio.CapacityLimiter(get_settings().db_pool_size)
        _limiters["give"] = anyio.CapacityLimiter(8)
    p = pool()
    conn = await anyio.to_thread.run_sync(p.getconn, limiter=_limiters["take"])
    try:
        yield conn
    finally:
        await anyio.to_thread.run_sync(p.putconn, conn, limiter=_limiters["give"])


# scope="function": the connection goes back when the route function returns, not after the response is sent. For a
# streamed chat turn that is the difference between holding it for the model's whole reply and not at all (the turn
# takes its own connection); with "request" scope 100 students chatting ran the pool dry (docs/stress-testing).
Db = Annotated[psycopg.Connection[DictRow], Depends(get_db, scope="function")]
