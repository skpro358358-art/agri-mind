"""Load the curated seed tables (policy events incl. NAFED/NCCF onion buffer, weather points, catchments) on every run,
and when data/seed/policy_events.csv has changed since it was last applied, rebuild onion features back to
REBUILD_FROM so the models train on the new events (the daily features job only rebuilds the last 400 days).

  python -m app.pipeline.policy_seed
"""
from __future__ import annotations

import hashlib
import json
from datetime import date

from app.core.timeutil import today_ist

REBUILD_FROM = date(2019, 1, 1)       # first policy event in the seed is Sep 2019
NAME = "policy_events.csv"


def file_sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def needs_rebuild(conn, sha: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT sha256 FROM ext.seed_state WHERE name=%s", (NAME,))
        r = cur.fetchone()
    return r is None or r[0] != sha


def mark(conn, sha: str):
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO ext.seed_state (name, sha256) VALUES (%s,%s)
                       ON CONFLICT (name) DO UPDATE SET sha256=EXCLUDED.sha256, applied_at=now()""", (NAME, sha))
    conn.commit()


def main():
    from app.core.config import get_settings
    from app.features.store import build_and_store
    from app.pipeline import ext_load as X
    from app.pipeline.load import connect
    sha = file_sha(X.SEED_DIR / NAME)
    with connect(get_settings().database_url) as conn:
        out = {"seed": X.seed_phase2(conn)}
        if needs_rebuild(conn, sha):
            out["features_rebuilt"] = build_and_store(conn, "onion", REBUILD_FROM, today_ist())
            mark(conn, sha)
        else:
            out["features_rebuilt"] = "not needed (policy events unchanged)"
    print(json.dumps(out, default=str))


if __name__ == "__main__":
    main()
