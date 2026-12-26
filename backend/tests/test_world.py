"""Phase 3: competitor shares (mirror data), FAOSTAT parsing, exchange rates, geocoding pick, Comtrade backfill plan."""
from datetime import date

import pytest

from app.connectors.faostat import parse as fao_parse
from app.connectors.fx import parse as fx_parse
from app.connectors.openmeteo import pick_place
from app.pipeline.flows import extra_todo
from tests.conftest import ADMIN, fresh_db


def test_faostat_keeps_production_tonnes_only():
    payload = {"data": [
        {"Area": "India", "Area Code (M49)": "'356", "Item Code": 403, "Element": "Production", "Year": "2023",
         "Unit": "t", "Value": 30208000, "Flag": "A"},
        {"Area": "India", "Item Code": 403, "Element": "Area harvested", "Year": "2023", "Unit": "ha", "Value": 1.7e6},
        {"Area": "World", "Item Code": 403, "Element": "Production", "Year": 2023, "Unit": "t", "Value": 111000000},
    ]}
    rows = fao_parse(payload)
    assert [(r.area, r.year, r.production_t) for r in rows] == [("India", 2023, 30208000.0), ("World", 2023, 111000000.0)]
    assert rows[0].area_m49 == "356" and rows[0].flag == "A"


def test_faostat_bulk_wide_and_normalized():
    import io

    from app.connectors.faostat import parse_bulk_csv
    wide = ("Area Code,Area Code (M49),Area,Item Code,Item Code (CPC),Item,Element Code,Element,Unit,Y2022,Y2023\n"
            "100,'356,India,403,'01253.02,Onions,5510,Production,t,31687000,30208000\n"
            "100,'356,India,403,'01253.02,Onions,5312,Area harvested,ha,1900000,1730000\n"
            "100,'356,India,116,'01510,Potatoes,5510,Production,t,56176000,60142000\n")
    rows = parse_bulk_csv(io.StringIO(wide), years={2023})
    assert [(r.area, r.area_m49, r.year, r.production_t) for r in rows] == [("India", "356", 2023, 30208000.0)]
    norm = ("Area Code,Area,Item Code,Element,Year,Unit,Value,Flag\n5000,World,403,Production,2023,t,111000000,E\n"
            "351,China,403,Production,2023,t,24300000,A\n41,\"China, mainland\",403,Production,2023,t,24200000,A\n"
            "5815,Low Income Food Deficit Countries,403,Production,2023,t,11200000,A\n223,Türkiye,403,Production,2023,t,2600000,A\n")
    assert [(r.area, r.flag) for r in parse_bulk_csv(io.StringIO(norm))] == [
        ("World", "E"), ("China, mainland", "A"), ("Türkiye", "A")]           # no regions, no China total


def test_fx_range_and_single_day():
    rng = fx_parse({"base": "USD", "rates": {"2026-12-23": {"INR": 85.1, "AED": 3.6725}, "2026-12-24": {"INR": 85.3}}})
    assert {(r.rate_date.isoformat(), r.quote, r.rate) for r in rng} == {
        ("2026-12-23", "INR", 85.1), ("2026-12-23", "AED", 3.6725), ("2026-12-24", "INR", 85.3)}
    one = fx_parse({"base": "USD", "date": "2026-12-24", "rates": {"INR": 85.3}})
    assert [(r.rate_date, r.rate) for r in one] == [(date(2026, 12, 24), 85.3)]


def test_geocode_needs_same_state_and_prefers_same_district():
    res = [{"name": "Shahabad", "country_code": "IN", "admin1": "Uttar Pradesh", "admin2": "Hardoi", "population": 60000,
            "latitude": 27.6, "longitude": 79.9},
           {"name": "Shahabad", "country_code": "IN", "admin1": "Haryana", "admin2": "Kurukshetra", "population": 40000,
            "latitude": 30.17, "longitude": 76.87}]
    hit = pick_place(res, "Haryana", "Kurukshetra")
    assert hit["latitude"] == 30.17 and hit["_district_match"]
    assert pick_place(res, "Karnataka", "Kalaburagi") is None          # never a same-named town in another state


def test_comtrade_backfill_is_a_few_months_a_run_newest_first():
    today = date(2026, 12, 26)
    first = extra_todo(set(), today, per_run=3)
    assert first == [date(2026, m, 1) for m in (7, 8, 9, 10, 11)]      # 3 untried, newest first + the 2 recent months
    second = extra_todo(set(first), today, per_run=3)
    assert second == [date(2026, m, 1) for m in (4, 5, 6, 10, 11)]
    everything = {date(y, m, 1) for y in range(2019, 2027) for m in range(1, 13) if date(y, m, 1) < date(2026, 12, 1)}
    assert extra_todo(everything, today) == [date(2026, 10, 1), date(2026, 11, 1)]


from app.core.timeutil import today_ist

TODAY = today_ist()
pytestmark_db = pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")


@pytestmark_db
def test_competitor_shares_world_and_costs():
    from app.api.world import competitors, costs, world_onion
    from app.pipeline import load as L
    with fresh_db("agrimind_test_world") as conn:
        from app.pipeline.ext_load import seed_phase2
        L.seed_reference(conn)
        seed_phase2(conn)
        with conn.cursor() as cur:
            sid = L.source_id(cur, "comtrade")
            rows = []
            for m in range(1, 13):                          # 2026: India 30 kt/month to UAE, Pakistan 10 kt
                d = date(2026, m, 1)
                rows += [(d, "IND", "ARE", 30e6, 9e6), (d, "PAK", "ARE", 10e6, 2.5e6)]
            for m in range(1, 13):                          # 2025: India 20, Pakistan 20 (share rose from 50% to 75%)
                d = date(2025, m, 1)
                rows += [(d, "IND", "ARE", 20e6, 6e6), (d, "PAK", "ARE", 20e6, 5e6)]
            rows += [(date(2024, 12, 1), "IND", "ARE", 99e6, 1e6)]   # India-only month (no competitor data): ignored
            cur.executemany("""INSERT INTO ext.trade_flows (period_month, reporter_iso3, partner_iso3, hs_code, flow,
                               qty_kg, value_usd, source_id) VALUES (%s,%s,%s,'070310','EXPORT',%s,%s,%s)""",
                            [(*r, sid) for r in rows])
            cur.execute("""INSERT INTO ext.trade_flows VALUES ('2026-05-01','IND','WLD','070310','IMPORT',2e6,1e6,%s,NULL)""",
                        (sid,))
            cur.executemany("INSERT INTO ext.world_production (item_code, area, year, production_t) VALUES (403,%s,%s,%s)",
                            [("World", 2023, 110e6), ("India", 2023, 30e6), ("China, mainland", 2023, 24e6),
                             ("Asia", 2023, 70e6), ("Egypt", 2023, 3.5e6)])
            cur.executemany("INSERT INTO ext.fx_daily VALUES (%s,'USD',%s,%s,'ECB via Frankfurter')",
                            [(TODAY, "INR", 86.0), (TODAY, "AED", 3.6725)])
        conn.commit()
        c = competitors(conn)
        uae = next(b for b in c["buyers"] if b["iso3"] == "ARE")
        assert (uae["india_share_pct"], uae["india_prev_share_pct"]) == (75.0, 50.0)
        assert (c["months"], c["prev_months"]) == (12, 12)
        assert uae["origins"][0]["iso3"] == "IND" and uae["origins"][0]["usd_per_kg"] == 0.3
        assert c["india_imports"]["tonnes"] == 2000 and "China" in c["not_reporting"]
        w = world_onion(conn)
        assert w["year"] == 2023 and [t["area"] for t in w["top"]] == ["India", "China, mainland", "Egypt"]   # no "Asia"
        assert w["top"][0]["share_pct"] == 27.3 and w["india_rank"] == 1
        k = costs(conn)
        assert k["usd_inr"]["rate"] == 86.0 and k["usd_inr"]["aed_inr"] == round(86 / 3.6725, 4)
        assert {d["city"] for d in k["diesel"]} == {"Delhi", "Mumbai"} and k["freight_rs_per_tonne_km"]["average"] == 3.78


@pytestmark_db
def test_no_year_earlier_share_until_competitor_history_arrives():
    from app.api.world import competitors
    from app.pipeline import load as L
    from app.pipeline.ext_load import seed_phase2
    with fresh_db("agrimind_test_world2") as conn:
        L.seed_reference(conn)
        seed_phase2(conn)
        with conn.cursor() as cur:
            sid = L.source_id(cur, "comtrade")
            rows = [(date(2025, m, 1), "IND", "ARE", 20e6, 6e6) for m in range(1, 13)]           # India only
            rows += [(date(2026, m, 1), r, "ARE", q, q * 0.3) for m in range(3, 13) for r, q in (("IND", 30e6), ("PAK", 10e6))]
            rows += [(date(2026, m, 1), "IND", "ARE", 30e6, 9e6) for m in (1, 2)]                 # India only
            cur.executemany("""INSERT INTO ext.trade_flows (period_month, reporter_iso3, partner_iso3, hs_code, flow,
                               qty_kg, value_usd, source_id) VALUES (%s,%s,%s,'070310','EXPORT',%s,%s,%s)""",
                            [(*r, sid) for r in rows])
        conn.commit()
        c = competitors(conn)
        uae = next(b for b in c["buyers"] if b["iso3"] == "ARE")
        assert (c["months"], c["prev_months"]) == (10, 0) and c["from"] == "2026-03-01"
        assert uae["india_share_pct"] == 75.0 and uae["india_prev_share_pct"] is None
