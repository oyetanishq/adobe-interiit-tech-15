from collections.abc import Iterator
from typing import Annotated

import psycopg
import redis
from fastapi import Depends
from psycopg.rows import DictRow, dict_row

from api.config import get_settings

# One client for the whole app; it is thread-safe and keeps its own connection pool.
redis_client = redis.Redis.from_url(get_settings().redis_url, decode_responses=True)


def connect() -> psycopg.Connection[DictRow]:
    # autocommit: every statement commits on its own (wrap several in `with conn.transaction():`)
    return psycopg.connect(get_settings().database_url, autocommit=True, row_factory=dict_row)


def get_db() -> Iterator[psycopg.Connection[DictRow]]:
    with connect() as conn:
        yield conn


Db = Annotated[psycopg.Connection[DictRow], Depends(get_db)]
