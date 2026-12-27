"""Load the curated seed tables (policy events, NAFED/NCCF onion buffer procurement and stock movements, source
reliability, weather points, catchments) on every run, and when policy_events.csv or gov_buffer.csv has changed
since it was last applied, rebuild onion features back to REBUILD_FROM so the models train on the new events (the
daily features job only rebuilds the last 400 days).

  python -m app.pipeline.policy_seed
"""
from __future__ import annotations

import hashlib
import json
from datetime import date

from app.core.timeutil import today_ist

REBUILD_FROM = date(2019, 1, 1)       # first policy event in the seed is Sep 2019
NAME = "policy_events.csv"


FILES = ("policy_events.csv", "gov_buffer.csv", "hort_estimates.csv")


def file_sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seeds_sha(seed_dir) -> str:
    h = hashlib.sha256()
    for f in FILES:
        p = seed_dir / f
        h.update(f.encode() + (p.read_bytes() if p.exists() else b""))
    return h.hexdigest()


def load_buffer(conn, seed_dir) -> dict:
    """source_reliability.csv and gov_buffer.csv -> ext.source_reliability, ext.gov_procurement, ext.gov_stock_movements
    (upsert on a key from table, season, agency, event, as_of and status)."""
    import csv
    n = {"sources": 0, "procurement": 0, "stock": 0}
    with conn.cursor() as cur:
        with open(seed_dir / "source_reliability.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                cur.execute("""INSERT INTO ext.source_reliability (source_key, name, kind, confidence, typical_delay, notes,
                                   last_checked) VALUES (%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (source_key) DO UPDATE SET name=EXCLUDED.name, kind=EXCLUDED.kind,
                                   confidence=EXCLUDED.confidence, typical_delay=EXCLUDED.typical_delay,
                                   notes=EXCLUDED.notes, last_checked=EXCLUDED.last_checked""",
                            (r["source_key"], r["name"], r["kind"], r["confidence"], r["typical_delay"] or None,
                             r["notes"] or None, r["last_checked"] or None))
                n["sources"] += 1
        with open(seed_dir / "gov_buffer.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                key = ":".join((r["table"], r["season"], r["agency"], r["event"], r["as_of"], r["status"]))
                def num(k, r=r):
                    return float(r[k]) if r[k] else None
                if r["table"] == "procurement":
                    cur.execute("""INSERT INTO ext.gov_procurement (season, agency, event, status, quantity_t, price,
                                       price_unit, date_from, as_of, state_code, description, source_url, source_key, seed_key)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                                   ON CONFLICT (seed_key) DO UPDATE SET quantity_t=EXCLUDED.quantity_t, price=EXCLUDED.price,
                                       description=EXCLUDED.description, source_url=EXCLUDED.source_url,
                                       source_key=EXCLUDED.source_key, date_from=EXCLUDED.date_from""",
                                (r["season"], r["agency"], r["event"], r["status"], num("quantity_t"), num("price"),
                                 r["price_unit"] or None, r["date_from"] or None, r["as_of"], r["places"] or None,
                                 r["description"], r["source_url"], r["source_key"], key))
                    n["procurement"] += 1
                else:
                    cur.execute("""INSERT INTO ext.gov_stock_movements (season, agency, event, status, quantity_t, price,
                                       price_unit, as_of, places, description, source_url, source_key, seed_key)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                                   ON CONFLICT (seed_key) DO UPDATE SET quantity_t=EXCLUDED.quantity_t, price=EXCLUDED.price,
                                       places=EXCLUDED.places, description=EXCLUDED.description,
                                       source_url=EXCLUDED.source_url, source_key=EXCLUDED.source_key""",
                                (r["season"], r["agency"], r["event"], r["status"], num("quantity_t"), num("price"),
                                 r["price_unit"] or None, r["as_of"], r["places"] or None, r["description"],
                                 r["source_url"], r["source_key"], key))
                    n["stock"] += 1
    conn.commit()
    return n


def load_district_stats(conn, seed_dir) -> int:
    import csv
    n = 0
    with conn.cursor() as cur, open(seed_dir / "district_crop_stats.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            key = ":".join((r["crop"], r["state_code"], r["district"], r["taluka"], r["season"], r["crop_year"],
                            r["measure"], r["stage"], r["as_of"]))
            cur.execute("""INSERT INTO ext.district_crop_stats (crop, state_code, district, taluka, season, crop_year,
                               measure, value, unit, stage, as_of, source_key, source_url, note, seed_key)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (seed_key) DO UPDATE SET value=EXCLUDED.value, source_url=EXCLUDED.source_url,
                               note=EXCLUDED.note, source_key=EXCLUDED.source_key""",
                        (r["crop"], r["state_code"], r["district"], r["taluka"] or None, r["season"], r["crop_year"],
                         r["measure"], float(r["value"]), r["unit"], r["stage"], r["as_of"] or None, r["source_key"],
                         r["source_url"], r["note"] or None, key))
            n += 1
    conn.commit()
    return n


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


def load_logistics(conn, seed_dir) -> dict:
    """logistics_flows.csv -> ext.logistics_flows; storage_capacity.csv -> ext.storage_capacity (upsert on seed key)."""
    import csv
    n = {"logistics": 0, "storage": 0}
    with conn.cursor() as cur:
        p = seed_dir / "logistics_flows.csv"
        if p.exists():
            with open(p, encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    key = ":".join((r["kind"], r["event_date"], r["origin"], r["destination"], r["status"]))
                    cur.execute("""INSERT INTO ext.logistics_flows (kind, event_date, season, origin, destination, quantity_t,
                                       rakes, wagons, agency, status, is_buffer, description, source_url, source_key, seed_key)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                                   ON CONFLICT (seed_key) DO UPDATE SET quantity_t=EXCLUDED.quantity_t, rakes=EXCLUDED.rakes,
                                       wagons=EXCLUDED.wagons, agency=EXCLUDED.agency, description=EXCLUDED.description,
                                       source_url=EXCLUDED.source_url, source_key=EXCLUDED.source_key, season=EXCLUDED.season""",
                                (r["kind"], r["event_date"], r["season"] or None, r["origin"] or None, r["destination"] or None,
                                 float(r["quantity_t"]) if r["quantity_t"] else None, int(r["rakes"]) if r["rakes"] else None,
                                 int(r["wagons"]) if r["wagons"] else None, r["agency"] or None, r["status"],
                                 r["is_buffer"].lower() == "true", r["description"], r["source_url"], r["source_key"], key))
                    n["logistics"] += 1
        p = seed_dir / "storage_capacity.csv"
        if p.exists():
            with open(p, encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    key = ":".join((r["geo"], r["storage_type"], r["measure"], r["period"], r["as_of"]))
                    cur.execute("""INSERT INTO ext.storage_capacity (geo, storage_type, measure, quantity_t, units, period, as_of,
                                       status, description, source_url, source_key, seed_key)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                                   ON CONFLICT (seed_key) DO UPDATE SET quantity_t=EXCLUDED.quantity_t, units=EXCLUDED.units,
                                       description=EXCLUDED.description, source_url=EXCLUDED.source_url,
                                       source_key=EXCLUDED.source_key, status=EXCLUDED.status""",
                                (r["geo"], r["storage_type"], r["measure"], float(r["quantity_t"]),
                                 int(r["units"]) if r["units"] else None, r["period"], r["as_of"], r["status"],
                                 r["description"], r["source_url"], r["source_key"], key))
                    n["storage"] += 1
    conn.commit()
    return n


def main():
    from app.core.config import get_settings
    from app.features.store import build_and_store
    from app.pipeline import ext_load as X
    from app.pipeline.load import connect
    sha = seeds_sha(X.SEED_DIR)
    with connect(get_settings().database_url) as conn:
        out = {"seed": X.seed_phase2(conn), "buffer": load_buffer(conn, X.SEED_DIR),
               "district_stats": load_district_stats(conn, X.SEED_DIR)}
        from app.ml import input_tests
        out["input_tests"] = input_tests.load(conn)
        out["logistics"] = load_logistics(conn, X.SEED_DIR)
        from app.est import stock_g
        out["stock_account_g_months"] = stock_g.run(conn)
        if needs_rebuild(conn, sha):
            out["features_rebuilt"] = build_and_store(conn, "onion", REBUILD_FROM, today_ist())
            mark(conn, sha)
        else:
            out["features_rebuilt"] = "not needed (policy events and buffer unchanged)"
    print(json.dumps(out, default=str))


if __name__ == "__main__":
    main()
