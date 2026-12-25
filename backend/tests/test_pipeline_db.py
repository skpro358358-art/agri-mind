"""End-to-end: schema + seed + real MSAMB snapshot into a real Postgres.

Runs only when TEST_DATABASE_ADMIN_URL is set (e.g. postgresql://postgres@localhost:5433/postgres).
A throwaway database 'agrimind_test' is created and dropped.
"""
import os
from datetime import date
from pathlib import Path

import pytest

from app.pipeline import flows
from app.pipeline import load as L
from app.pipeline.store import LocalRawStore
from tests.conftest import fresh_db

ADMIN = os.getenv("TEST_DATABASE_ADMIN_URL")
ROOT = Path(__file__).resolve().parents[2]
SNAP = ROOT / "data" / "snapshots" / "msamb_onion_2026-12-20_subset.tsv"
pytestmark = pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")


@pytest.fixture(scope="module")
def conn():
    with fresh_db("agrimind_test") as c:
        L.seed_reference(c)
        yield c


def q(conn, sql, *args):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def test_seed(conn):
    tier1 = {r[0] for r in q(conn, "SELECT name FROM ref.markets WHERE priority_tier=1")}
    assert {"Lasalgaon", "Pimpalgaon Baswant", "Satana", "Pune", "Solapur", "Vinchur", "Niphad"} <= tier1
    parent = q(conn, """SELECT p.name FROM ref.markets m JOIN ref.markets p ON p.id=m.parent_market_id
                        WHERE m.name='Vinchur'""")
    assert parent == [("Lasalgaon",)]


def test_snapshot_load(conn, tmp_path):
    s = flows.msamb_snapshot(conn, LocalRawStore(tmp_path), SNAP)
    assert s.fetched == 123
    assert s.unresolved_markets == []
    assert s.rejected == 2                       # Shevgaon rows reported in pieces
    assert s.loaded == 120                       # 123 - 2 rejected - 1 Kopargaon duplicate merged
    row = q(conn, """SELECT p.arrival_tonnes, p.min_price, p.modal_price, p.max_price
                     FROM mkt.market_prices p JOIN ref.markets m ON m.id=p.market_id
                     JOIN ref.varieties v ON v.id=p.variety_id
                     WHERE m.name='Lasalgaon' AND v.name='Red' AND p.price_date=%s""", date(2026, 12, 19))
    assert [tuple(float(x) for x in row[0])] == [(1442.2, 500, 1950, 2301)]
    assert list(tmp_path.rglob("*.csv"))         # raw file archived
    runs = q(conn, "SELECT status, rows_loaded, rows_rejected FROM raw.ingestion_runs")
    assert runs == [("PARTIAL", 120, 2)]


def test_reload_is_idempotent(conn, tmp_path):
    before = q(conn, "SELECT count(*) FROM mkt.market_prices")[0][0]
    flows.msamb_snapshot(conn, LocalRawStore(tmp_path), SNAP)
    assert q(conn, "SELECT count(*) FROM mkt.market_prices")[0][0] == before


def test_canonical_view_and_subyard_rollup(conn):
    # Lasalgaon + its sub-yards on 18 Dec (red onion): 25571 + 810 + 11900 quintals
    total = q(conn, """SELECT sum(p.arrival_tonnes) FROM mkt.v_prices_canonical p
                       JOIN ref.markets m ON m.id=p.market_id
                       WHERE (m.name='Lasalgaon' OR m.parent_market_id=(SELECT id FROM ref.markets WHERE name='Lasalgaon'))
                         AND p.price_date=%s""", date(2026, 12, 18))[0][0]
    assert float(total) == pytest.approx(3828.1)
