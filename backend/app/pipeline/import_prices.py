"""Load a price history file (CSV, optionally .gz) exported from another Agri Mind database, e.g. a backfill done
elsewhere. Markets, districts and varieties are matched by name (created when new), never by id, so files from a
database whose ids differ load correctly. Existing rows are kept (no overwrite). A file is loaded once: its SHA-256 is
recorded in raw.raw_files and a second run with the same file does nothing.

Columns: commodity, state, district, market, market_type, parent_market, variety, grade, source, price_date,
arrival_tonnes, min_price, modal_price, max_price, quality_flags

  python -m app.pipeline.import_prices data/bootstrap/prices-tomato-potato-garlic-2001-2026.csv.gz
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import sys
from pathlib import Path

from app.pipeline.load import finish_run, get_or_create_market, record_raw_file, source_id, start_run

BATCH = 20000


def _open(path: Path):
    return io.TextIOWrapper(gzip.open(path), encoding="utf-8") if path.suffix == ".gz" else open(path, encoding="utf-8")


def _num(v: str):
    return None if v in ("", None) else v


def load_file(conn, path: Path) -> dict:
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM raw.raw_files f JOIN raw.ingestion_runs r ON r.id=f.run_id "
                    "WHERE f.sha256=%s AND r.status='SUCCESS'", (sha,))
        if cur.fetchone():
            return {"file": path.name, "skipped": "already loaded"}
        run = start_run(cur, "manual", "import-prices", {"file": path.name})
        record_raw_file(cur, run, f"import/{path.name}", sha, path.stat().st_size)
        cur.execute("SELECT code, id FROM ref.commodities")
        crops = dict(cur.fetchall())
        markets: dict[tuple, int] = {}
        varieties: dict[tuple, int] = {}
        sources: dict[str, int] = {}
        parents: list[tuple] = []
        n_read = n_loaded = n_skipped = 0
        batch: list[tuple] = []

        def flush():
            nonlocal n_loaded, batch
            if not batch:
                return
            cur.executemany("""INSERT INTO mkt.market_prices (price_date, market_id, commodity_id, variety_id, grade, source_id,
                                   arrival_tonnes, min_price, modal_price, max_price, quality_flags, is_synthetic, run_id)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,false,%s) ON CONFLICT DO NOTHING""", batch)
            n_loaded += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
            batch = []

        with _open(path) as fh:
            for r in csv.DictReader(fh):
                n_read += 1
                cid = crops.get(r["commodity"])
                if cid is None:
                    n_skipped += 1
                    continue
                mk = (r["state"], r["district"], r["market"])
                if mk not in markets:
                    markets[mk] = get_or_create_market(cur, r["state"], r["district"], r["market"], r["market_type"] or "APMC")
                    if r["parent_market"]:
                        parents.append((markets[mk], r["state"], r["district"], r["parent_market"]))
                vk = (cid, r["variety"])
                if vk not in varieties:
                    cur.execute("SELECT id FROM ref.varieties WHERE commodity_id=%s AND name=%s", vk)
                    row = cur.fetchone()
                    if not row:
                        cur.execute("INSERT INTO ref.varieties (commodity_id, name) VALUES (%s,%s) RETURNING id", vk)
                        row = cur.fetchone()
                    varieties[vk] = row[0]
                if r["source"] not in sources:
                    sources[r["source"]] = source_id(cur, r["source"])
                batch.append((r["price_date"], markets[mk], cid, varieties[vk], r["grade"], sources[r["source"]],
                              _num(r["arrival_tonnes"]), _num(r["min_price"]), _num(r["modal_price"]), _num(r["max_price"]),
                              int(r["quality_flags"] or 0), run))
                if len(batch) >= BATCH:
                    flush()
        flush()
        for mid, st, dist, parent in parents:       # sub-yards point at their main yard (same district)
            pid = get_or_create_market(cur, st, dist, parent)
            if pid != mid:
                cur.execute("UPDATE ref.markets SET parent_market_id=%s WHERE id=%s AND parent_market_id IS NULL", (pid, mid))
        finish_run(cur, run, "SUCCESS", n_read, n_loaded, n_skipped)
    conn.commit()
    return {"file": path.name, "read": n_read, "loaded": n_loaded, "skipped_unknown_crop": n_skipped,
            "markets": len(markets)}


def main(argv=None):
    from app.core.config import get_settings
    from app.pipeline.load import connect
    files = [Path(p) for p in (argv or sys.argv[1:])]
    with connect(get_settings().database_url) as conn:
        for f in files:
            print(json.dumps(load_file(conn, f)))


if __name__ == "__main__":
    main()
