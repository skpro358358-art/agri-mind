"""Apply db/migrations/*.sql in order, once each, and remember which ran (app.schema_migrations).

  python -m app.core.migrate            # apply pending migrations
  python -m app.core.migrate --status   # list applied / pending

A database first created by Docker's initdb (which runs every .sql file it finds) has no record yet:
if the schema already exists, the files present at that time are recorded as applied without running them.
Each file runs in one transaction; a failure stops the run and leaves that file pending.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import psycopg

DIR = Path(__file__).resolve().parents[3] / "db" / "migrations"
TABLE = """CREATE TABLE IF NOT EXISTS app.schema_migrations (
               name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now(), baseline BOOLEAN NOT NULL DEFAULT FALSE)"""


def files(d: Path = DIR) -> list[Path]:
    return sorted(d.glob("*.sql"))


def status(conn: psycopg.Connection, d: Path = DIR) -> dict:
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('app.schema_migrations') IS NOT NULL")
        if not cur.fetchone()[0]:
            return {"applied": [], "pending": [f.name for f in files(d)]}
        cur.execute("SELECT name FROM app.schema_migrations")
        done = {r[0] for r in cur.fetchall()}
    return {"applied": sorted(done), "pending": [f.name for f in files(d) if f.name not in done]}


def migrate(conn: psycopg.Connection, d: Path = DIR, baseline: list[str] | None = None) -> dict:
    with conn.cursor() as cur:
        cur.execute("SELECT to_regnamespace('ref') IS NOT NULL, to_regclass('app.schema_migrations') IS NOT NULL")
        schema_exists, tracked = cur.fetchone()
        if schema_exists and not tracked:
            cur.execute(TABLE)
            names = baseline if baseline is not None else [f.name for f in files(d)]
            cur.executemany("INSERT INTO app.schema_migrations (name, baseline) VALUES (%s, TRUE)", [(n,) for n in names])
    conn.commit()
    ran = []
    for f in files(d):
        if f.name in status(conn, d)["applied"]:
            continue
        with conn.transaction():
            conn.execute(f.read_text())
            conn.execute(TABLE)
            conn.execute("INSERT INTO app.schema_migrations (name) VALUES (%s)", (f.name,))
        ran.append(f.name)
    return {"ran": ran, **status(conn, d)}


def main(argv=None):
    from app.core.config import get_settings
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args(argv)
    url = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url) as conn:
        print(json.dumps(status(conn) if a.status else migrate(conn), indent=2))


if __name__ == "__main__":
    main()
