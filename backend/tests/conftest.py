import os
from contextlib import contextmanager
from pathlib import Path

import psycopg

ADMIN = os.getenv("TEST_DATABASE_ADMIN_URL")
ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def fresh_db(name: str):
    """Create a throwaway database with all migrations applied, yield a connection, then drop it."""
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {name}")
        admin.execute(f"CREATE DATABASE {name}")
    c = psycopg.connect(ADMIN.rsplit("/", 1)[0] + f"/{name}")
    for m in sorted((ROOT / "db" / "migrations").glob("*.sql")):
        c.execute(m.read_text())
    c.commit()
    try:
        yield c
    finally:
        c.close()
        with psycopg.connect(ADMIN, autocommit=True) as admin:
            admin.execute(f"DROP DATABASE IF EXISTS {name}")
