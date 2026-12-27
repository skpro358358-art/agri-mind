"""Backfill plumbing for data.gov.in: district renames, priority list, real market spellings,
resume and replay. DB tests run only with TEST_DATABASE_ADMIN_URL."""
import csv
import os

import httpx
import pytest

from app.connectors.datagovin import DataGovInConnector
from app.connectors.http import PoliteClient
from app.pipeline import flows
from app.pipeline import load as L
from app.pipeline.markets import canonical_district, normalize
from app.pipeline.store import LocalRawStore

HEAD = "Arrival_Date,Commodity,Commodity_Code,District,Grade,Market,Max_Price,Min_Price,Modal_Price,State,Variety\n"
# Market spellings exactly as data.gov.in sends them (seen in the 2026-12-21 backfill)
ROWS = {
    ("Maharashtra", "Nashik"): [
        "02/01/2024,Onion,23,Nashik,FAQ,Kalvan,1500,500,1200,Maharashtra,Red\n",
        "02/01/2024,Onion,23,Nashik,FAQ,Lasalgaon(Vinchur),1600,600,1300,Maharashtra,Red\n",
        "02/01/2024,Onion,23,Nashik,FAQ,Lasalgaon(Niphad),1550,550,1250,Maharashtra,Red\n",
        "02/01/2024,Onion,23,Nashik,FAQ,Pimpalgaon,1700,700,1400,Maharashtra,Red\n",
        "02/01/2024,Onion,23,Nashik,FAQ,Pimpalgaon Baswant(Saykheda),1650,650,1350,Maharashtra,Red\n",
        "02/01/2024,Onion,23,Nashik,FAQ,Sinner,1400,400,1100,Maharashtra,Red\n",
    ],
    ("Kerala", "Ernakulam"): [
        "02/01/2024,Onion,23,Ernakulam,FAQ,Aluva,3000,2000,2500,Kerala,Big\n",
    ],
    ("Maharashtra", "Sholapur"): [
        "02/01/2024,Onion,23,Sholapur,FAQ,Solapur,1800,300,1250,Maharashtra,Red\n",
        "02/01/2024,Onion,23,Sholapur,FAQ,Pandharpur,1500,500,1100,Maharashtra,Red\n",
    ],
}


def test_canonical_district():
    assert canonical_district("Sholapur") == "Solapur"
    assert canonical_district(" Ahmednagar ") == "Ahilyanagar"
    assert canonical_district("Bangalore") == "Bengaluru"
    assert canonical_district("Nashik") == "Nashik"
    assert canonical_district(None) == ""


def test_priority_list_has_old_and_new_names():
    locs = flows.priority_locations()
    assert locs[0][1] == "Nashik"                                 # tier 1 first
    for pair in [("Maharashtra", "Sholapur"), ("Maharashtra", "Solapur"), ("Maharashtra", "Ahmednagar"),
                 ("Karnataka", "Bangalore"), ("NCT of Delhi", "Delhi")]:
        assert pair in locs
    assert len(set(locs)) == len(locs)


def test_alias_seed_is_consistent():
    rows = list(csv.DictReader((L.SEED_DIR / "market_aliases.csv").open(encoding="utf-8")))
    keys = [(r["source"], normalize(r["raw_name"])) for r in rows]
    assert len(keys) == len(set(keys)), "duplicate alias after normalisation"
    for r in rows:
        assert canonical_district(r["district"]) == r["district"], f"alias uses an old district name: {r}"
        assert r["market_type"] in ("", "APMC", "SUB_YARD", "PRIVATE", "TERMINAL", "ENAM")


def _connector(calls=None):
    def handler(request: httpx.Request):
        q = dict(request.url.params)
        if calls is not None:
            calls.append((q["filters[State]"], q["filters[District]"]))
        rows = ROWS.get((q["filters[State]"], q["filters[District]"]), [])
        off, lim = int(q["offset"]), int(q["limit"])
        return httpx.Response(200, text=HEAD + "".join(rows[off:off + lim]))
    return DataGovInConnector("K", client=PoliteClient(per_minute=10_000, transport=httpx.MockTransport(handler)))


ADMIN = os.getenv("TEST_DATABASE_ADMIN_URL")


@pytest.fixture()
def conn():
    if not ADMIN:
        pytest.skip("TEST_DATABASE_ADMIN_URL not set")
    from tests.conftest import fresh_db
    with fresh_db("agrimind_test_dgi") as c:
        L.seed_reference(c)
        yield c


def _q(conn, sql, *a):
    with conn.cursor() as cur:
        cur.execute(sql, a)
        return cur.fetchall()


def test_real_spellings_resolve_and_districts_do_not_split(conn, tmp_path):
    store = LocalRawStore(tmp_path)
    locs = [("Maharashtra", "Nashik"), ("Maharashtra", "Sholapur")]
    res = flows.datagovin_backfill_many(conn, store, "K", locs, connector=_connector())
    assert all(r["rejected"] == 0 for r in res.values()), res
    got = dict(_q(conn, """SELECT m.name, p.modal_price FROM mkt.market_prices p JOIN ref.markets m ON m.id=p.market_id
                           WHERE p.price_date='2024-01-02'"""))
    assert got["Kalwan"] == 1200 and got["Vinchur"] == 1300 and got["Niphad"] == 1250
    assert got["Pimpalgaon Baswant"] == 1400 and got["Saykheda"] == 1350 and got["Sinnar"] == 1100
    assert got["Solapur"] == 1250
    # Pandharpur is new: created under Solapur, not under a second "Sholapur" district
    assert _q(conn, "SELECT d.name FROM ref.markets m JOIN ref.districts d ON d.id=m.district_id WHERE m.name='Pandharpur'") == [("Solapur",)]
    assert _q(conn, "SELECT count(*) FROM ref.districts WHERE name IN ('Sholapur','Ahmednagar')") == [(0,)]


def test_resume_skips_done_and_replay_reloads(conn, tmp_path):
    store = LocalRawStore(tmp_path)
    locs = [("Maharashtra", "Nashik"), ("Maharashtra", "Sholapur")]
    flows.datagovin_backfill_many(conn, store, "K", locs[:1], connector=_connector())
    calls = []
    res = flows.datagovin_backfill_many(conn, store, "K", locs, connector=_connector(calls))
    assert res["Maharashtra/Nashik"]["status"].startswith("SKIPPED")
    assert {c[1] for c in calls} == {"Sholapur"}
    before = _q(conn, "SELECT count(*), sum(modal_price) FROM mkt.market_prices")
    out = flows.datagovin_replay(conn, store, tmp_path / "datagovin")
    assert set(out) == {"Maharashtra/Nashik", "Maharashtra/Sholapur"}
    assert _q(conn, "SELECT count(*), sum(modal_price) FROM mkt.market_prices") == before   # idempotent


def test_daily_and_history_names_are_one_market(conn, tmp_path):
    # the daily feed made "Aluva Market"; history calls it "Aluva"
    with conn.cursor() as cur:
        daily = L.get_or_create_market(cur, "KL", "Ernakulam", "Aluva Market", "APMC", 3)
    conn.commit()
    assert normalize("Aluva Market") == normalize("Aluva") == "aluva"
    assert normalize("Market") == "market"
    flows.datagovin_backfill_many(conn, LocalRawStore(tmp_path), "K", [("Kerala", "Ernakulam")], connector=_connector())
    assert _q(conn, "SELECT m.id, p.modal_price FROM mkt.market_prices p JOIN ref.markets m ON m.id=p.market_id "
                    "JOIN ref.districts d ON d.id=m.district_id WHERE d.name='Ernakulam'") == [(daily, 2500)]


def test_merge_duplicate_markets_keeps_older_row_and_adds_missing_days(conn):
    with conn.cursor() as cur:
        keep = L.get_or_create_market(cur, "KL", "Ernakulam", "Angamaly Market", "APMC", 3)
        cur.execute("""INSERT INTO ref.markets (district_id, name, market_type, priority_tier)
                       SELECT district_id, 'Angamaly', 'APMC', 2 FROM ref.markets WHERE id=%s RETURNING id""", (keep,))
        dup = cur.fetchone()[0]
        src = L.source_id(cur, "datagovin")
        cur.execute("SELECT id FROM ref.commodities WHERE code='onion'")
        onion = cur.fetchone()[0]
        vid = L.variety_id(cur, onion, "Big", {})
        for mid, d, p in ((keep, "2026-12-26", 2400), (dup, "2026-12-26", 9999), (dup, "2024-01-02", 2100)):
            cur.execute("""INSERT INTO mkt.market_prices (price_date, market_id, commodity_id, variety_id, grade, source_id,
                           modal_price, quality_flags, is_synthetic) VALUES (%s,%s,%s,%s,'FAQ',%s,%s,0,false)""",
                        (d, mid, onion, vid, src, p))
    conn.commit()
    out = L.merge_duplicate_markets(conn)
    assert out == [{"kept": "Angamaly Market", "merged": "Angamaly", "prices_added": 1}]
    assert _q(conn, "SELECT price_date::text, modal_price FROM mkt.market_prices WHERE market_id=%s ORDER BY 1", keep) == [
        ("2024-01-02", 2100), ("2026-12-26", 2400)]                  # existing day kept, missing day added
    assert _q(conn, "SELECT priority_tier FROM ref.markets WHERE id=%s", keep) == [(2,)]
    assert _q(conn, "SELECT count(*) FROM ref.markets WHERE id=%s", dup) == [(0,)]
    assert L.merge_duplicate_markets(conn) == []


def test_forecast_markets_seed_raises_tier_and_lists_missing(conn, tmp_path):
    with conn.cursor() as cur:
        mid = L.get_or_create_market(cur, "KL", "Palakad", "Pattambi Market", "APMC", 3)
    conn.commit()
    (tmp_path / "forecast_markets.csv").write_text(
        "state_code,district,market,priority_tier,notes\nKL,Palakad,Pattambi Market,2,x\nHR,Rewari,Rewari APMC,2,x\n")
    assert L.apply_forecast_markets(conn, tmp_path) == {"tier_set": 1, "missing": ["Rewari APMC (HR)"]}
    assert _q(conn, "SELECT priority_tier FROM ref.markets WHERE id=%s", mid) == [(2,)]


def test_forecast_markets_seed_file_is_well_formed():
    rows = list(csv.DictReader((L.SEED_DIR / "forecast_markets.csv").open(encoding="utf-8")))
    assert len(rows) >= 10 and all(r["priority_tier"] == "2" and r["state_code"] and r["market"] for r in rows)
    assert len({(r["state_code"], r["market"]) for r in rows}) == len(rows)
