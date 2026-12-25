"""Connection pool for the API (psycopg 3). Tests override `get_conn` with their own connection."""
from __future__ import annotations

from collections.abc import Iterator

import psycopg
from psycopg_pool import ConnectionPool

from app.core.config import get_settings

_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        url = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")
        _pool = ConnectionPool(url, min_size=1, max_size=10, open=True)
    return _pool


def get_conn() -> Iterator[psycopg.Connection]:
    with pool().connection() as conn:
        yield conn
