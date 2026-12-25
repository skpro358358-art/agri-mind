"""Phase 6: more commodities (real MSAMB samples), per-crop policy text and advisor limits, export-country module."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from app.connectors import comtrade, msamb
from app.connectors.base import RawPayload
from app.connectors.policy_news import classify
from app.core.config import Settings
from app.core.db import get_conn
from app.core.security import issue_token
from app.exports import summary as S
from app.main import app
from app.pipeline import ext_load as X
from app.pipeline import flows
from app.pipeline import load as L
from app.pipeline.store import LocalRawStore
from tests.conftest import ADMIN, ROOT, fresh_db

FIX = ROOT / "backend" / "tests" / "fixtures"


# ------------------------------------------------------------------ no database
def test_msamb_codes_and_commodity_from_url():
    assert msamb.COMMODITY_CODES["tomato"] == "08071" and msamb.COMMODITY_CODES["potato"] == "08007"
    html = (FIX / "msamb_datagridbind_tomato.html").read_bytes()
    p = RawPayload(html, "text/html", f"{msamb.URL}?commodityCode=08071&apmcCode=null")
    recs = list(msamb.MsambConnector(client=object()).parse(p))
    assert len(recs) == 16 and {r.commodity for r in recs} == {"Tomato"}
    pim = next(r for r in recs if r.raw_market == "पिंपळगाव बसवंत")
    assert (pim.price_date, pim.modal_price, pim.arrival_tonnes) == (date(2026, 12, 19), 505, 374.0)
    garlic = msamb.parse_html((FIX / "msamb_datagridbind_garlic.html").read_text(), "Garlic")
    assert len(garlic) == 14 and max(r.modal_price for r in garlic) == 20000


def test_policy_classifier_finds_the_crop():
    assert classify("Govt imposes 20% export duty on onions").commodity == "onion"
    c = classify("Centre bans export of potatoes amid price spike")
    assert c.event_type == "EXPORT_BAN" and c.commodity == "potato"
    assert classify("टमाटर निर्यात पर प्रतिबंध, export ban on tomato").commodity == "tomato"
    assert classify("Wheat stock limit announced") is None


def test_export_forecast_needs_history_and_scales_last_year():
    months = [date(2023 + (i // 12), i % 12 + 1, 1) for i in range(36)]      # Jan 2023 .. Dec 2025
    series = {m: 1000.0 * (1.1 if m.year == 2025 else 1.0) * (2 if m.month in (3, 4) else 1) for m in months}
    fc = S.forecast_monthly(series)
    assert [f["month"] for f in fc] == ["2026-01-01", "2026-02-01", "2026-03-01"]
    assert fc[2]["p50_t"] == pytest.approx(2200 * 1.1, rel=1e-6)          # March is seasonal high × 10 % growth
    assert all(f["p10_t"] <= f["p50_t"] <= f["p90_t"] for f in fc)
    assert S.forecast_monthly({m: 5.0 for m in months[-10:]}) == []         # too short: no forecast, not a guess


def test_rank_destinations():
    rows = [("LKA", "Sri Lanka", 21678, 6762772, 1, date(2025, 6, 1)), ("MYS", "Malaysia", 21374, 6376867, 1, date(2025, 6, 1)),
            ("NPL", "Nepal", 10069, 1781529, 1, date(2025, 6, 1))]
    r = S.rank_destinations(rows, {"LKA": 10839}, top=2)
    assert [x["iso3"] for x in r] == ["LKA", "MYS"] and r[0]["change_qty_pct"] == 100.0
    assert r[0]["unit_value_usd_t"] == pytest.approx(312.0, abs=0.1) and r[1]["change_qty_pct"] is None


# ------------------------------------------------------------------ database
pytestmark_db = pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")


class FakeMsamb(msamb.MsambConnector):
    def __init__(self):
        pass

    def fetch(self, req):
        code = msamb.COMMODITY_CODES[req.commodity]
        p = FIX / f"msamb_datagridbind_{req.commodity}.html"
        if p.exists():
            yield RawPayload(p.read_bytes(), "text/html", f"{msamb.URL}?commodityCode={code}&apmcCode=null")


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    if not ADMIN:
        pytest.skip("TEST_DATABASE_ADMIN_URL not set")
    with fresh_db("agrimind_test_p6") as conn:
        L.seed_reference(conn)
        X.seed_phase2(conn)
        flows.today_ist = lambda: date(2026, 12, 21)
        runs = flows.msamb_daily_all(conn, LocalRawStore(tmp_path_factory.mktemp("raw")), FakeMsamb())
        # one real Comtrade month (June 2025, onion) plus a synthetic earlier year, flagged here, for the outlook
        X.load_trade(conn, comtrade.parse(json.loads((FIX / "comtrade_india_onion_exports_202506.json").read_text())))
        S.rebuild(conn, "onion")

        def _conn():
            yield conn
        app.dependency_overrides[get_conn] = _conn
        yield {"conn": conn, "runs": runs, "client": TestClient(app)}
        app.dependency_overrides.clear()


@pytestmark_db
def test_commodities_seeded_with_real_codes(env):
    with env["conn"].cursor() as cur:
        cur.execute("SELECT code, agmarknet_code, msamb_code, is_active, max_hold_days FROM ref.commodities ORDER BY sort_order")
        rows = {r[0]: r[1:] for r in cur.fetchall()}
    assert rows["tomato"] == ("65", "08071", True, 7) and rows["garlic"][0] == "25" and rows["banana"][2] is False
    j = env["client"].get("/v1/commodities").json()
    assert [c["code"] for c in j] == ["onion", "tomato", "potato", "garlic"]
    assert j[1]["names"]["ta"] == "தக்காளி" and j[1]["max_hold_days"] == 7


@pytestmark_db
def test_daily_run_loads_each_crop(env):
    runs = env["runs"]
    assert set(runs) == {"onion", "tomato", "potato", "garlic"}
    assert all(r.status in ("SUCCESS", "PARTIAL") for r in runs.values()) and runs["tomato"].loaded > 0 and runs["garlic"].loaded > 0
    with env["conn"].cursor() as cur:
        cur.execute("""SELECT p.modal_price::int FROM mkt.market_prices p JOIN ref.markets m ON m.id=p.market_id
                       JOIN ref.commodities c ON c.id=p.commodity_id
                       WHERE c.code='tomato' AND m.name='Pimpalgaon Baswant' AND p.price_date='2026-12-19'""")
        assert cur.fetchone()[0] == 505
        cur.execute("""SELECT count(*) FROM ref.market_aliases a JOIN ref.markets m ON m.id=a.market_id
                       WHERE a.raw_name='रत्नागिरी' AND m.name='Ratnagiri'""")
        assert cur.fetchone()[0] == 1        # mapped by the seed alias added 2026-12-21


@pytestmark_db
def test_advisor_respects_tomato_shelf_life(env):
    conn, c = env["conn"], env["client"]
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO app.users (phone_hash, phone_enc, consent_at, consent_version, language)
                       VALUES (repeat('a',64), 'x', now(), 'v1', 'ta') RETURNING id""")
        uid = str(cur.fetchone()[0])
        cur.execute("SELECT id FROM ref.markets WHERE name='Pune' AND parent_market_id IS NULL")
        pune = cur.fetchone()[0]
        cur.execute("SELECT id FROM ref.commodities WHERE code='tomato'")
        tid = cur.fetchone()[0]
        cur.execute("""INSERT INTO ml.model_versions (target, algorithm, commodity_id, status, trained_until)
                       VALUES ('PRICE','ensemble',%s,'CHAMPION','2026-12-20') RETURNING id""", (tid,))
        mv = cur.fetchone()[0]
        for h in (7, 14, 28):
            cur.execute("""INSERT INTO ml.forecasts (issue_date, target_date, horizon_days, level, market_id, commodity_id, target,
                               p10, p50, p90, direction, confidence, drivers, is_synthetic, summary, model_name, model_version_id)
                           VALUES ('2026-12-20', '2026-12-20'::date + %s, %s, 'MARKET', %s, %s, 'PRICE', 1200, 1800, 2400,
                                   'UP', 0.7, '[]', TRUE, %s, 'lightgbm', %s)""", (h, h, pune, tid, Jsonb({"en": "t"}), mv))
    conn.commit()
    from app.api import advisor as adv
    adv.today_ist = lambda: date(2026, 12, 21)
    tok = issue_token(uid, "FARMER", Settings())
    j = c.post("/v1/advisor", json={"commodity": "tomato", "options": [{"market_id": pune}]},
               headers={"Authorization": f"Bearer {tok}"}).json()
    assert {o["horizon_days"] for o in j["options"]} == {0, 7}              # never suggests holding tomato 2-4 weeks
    assert j["assumptions"] == {"quantity_qtl": 10, "storage_loss_pct_per_week": 15.0, "max_hold_days": 7}
    seven = next(o for o in j["options"] if o["horizon_days"] == 7)
    assert seven["p50"] == round(1800 * 0.85) and "முடிவெடுக்க" in j["note"]


@pytestmark_db
def test_export_destinations_from_real_comtrade_month(env):
    c = env["client"]
    j = c.get("/v1/exports/onion/destinations").json()
    assert j["period"]["to"] == "2025-06-01" and j["source"].startswith("UN Comtrade")
    top = j["destinations"]
    assert [d["iso3"] for d in top[:3]] == ["LKA", "MYS", "ARE"]           # real June 2025 order by value
    assert top[0]["qty_t"] == pytest.approx(21678.0, abs=1) and top[0]["share_qty_pct"] > 20
    assert j["totals"]["n_countries"] == len(top) <= 25
    assert c.get("/v1/exports/tomato/destinations").json()["destinations"] == []
    one = c.get("/v1/exports/onion/countries/lka").json()
    assert one["country"] == "Sri Lanka" and one["monthly"][0]["qty_t"] > 0 and one["forecast"] == []   # 1 month: no outlook
    assert c.get("/v1/exports/onion/countries/XXX").status_code == 404
    assert c.get("/v1/exports/banana/destinations").status_code == 404      # inactive commodity


@pytestmark_db
def test_alerts_are_per_crop_but_weather_fires_once(env):
    conn = env["conn"]
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO app.users (phone_hash, phone_enc, consent_at, consent_version)
                       VALUES (repeat('b',64), 'x', now(), 'v1') RETURNING id""")
        uid = cur.fetchone()[0]
        cur.execute("SELECT id FROM ref.markets WHERE name='Pune' AND parent_market_id IS NULL")
        pune = cur.fetchone()[0]
        cur.execute("SELECT code, id FROM ref.commodities")
        ids = dict(cur.fetchall())
        q = """INSERT INTO app.alert_events (user_id, market_id, commodity_id, rule_key, event_date, payload)
               VALUES (%s,%s,%s,%s,'2026-12-21','{}') ON CONFLICT DO NOTHING RETURNING id"""
        got = []
        for cid, key in ((ids["onion"], "ARRIVAL_SURGE"), (ids["tomato"], "ARRIVAL_SURGE"), (ids["onion"], "ARRIVAL_SURGE"),
                         (None, "WEATHER:HEAVY_RAIN"), (None, "WEATHER:HEAVY_RAIN")):
            cur.execute(q, (uid, pune, cid, key))
            got.append(cur.fetchone() is not None)
    conn.commit()
    assert got == [True, True, False, True, False]


@pytestmark_db
def test_importer_rule_shows_only_after_review(env):
    conn, c = env["conn"], env["client"]
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO app.users (phone_hash, phone_enc, consent_at, consent_version, role)
                       VALUES (repeat('c',64), 'x', now(), 'v1', 'ADMIN') RETURNING id""")
        h = {"Authorization": f"Bearer {issue_token(str(cur.fetchone()[0]), 'ADMIN', Settings())}"}
    conn.commit()
    rule = {"commodity": "onion", "partner_iso3": "lka", "rule_type": "IMPORT_DUTY", "effective_from": "2025-01-01",
            "value": 10, "description": "Test import levy (test data)", "source_url": "https://example.org/test"}
    assert c.post("/v1/admin/importer-rules", json={**rule, "source_url": ""}, headers=h).status_code == 422   # needs a source
    rid = c.post("/v1/admin/importer-rules", json=rule, headers=h).json()["id"]
    lka = lambda: next(d for d in c.get("/v1/exports/onion/destinations").json()["destinations"] if d["iso3"] == "LKA")
    assert lka()["rules"] == []
    assert c.post(f"/v1/admin/importer-rules/{rid}/review", json={"approve": True}, headers=h).json() == {"ok": True}
    assert lka()["rules"][0]["type"] == "IMPORT_DUTY"
    assert c.get("/v1/admin/importer-rules").status_code == 401
    adm = c.get("/v1/admin/commodities", headers=h).json()
    assert next(x for x in adm if x["code"] == "tomato")["msamb_code"] == "08071"
