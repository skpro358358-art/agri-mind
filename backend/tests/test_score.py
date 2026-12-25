"""Live forecast scoring (app.ml.score)."""
import os
from datetime import date

import numpy as np
import pandas as pd
import pytest

from app.ml import score

G = 7   # group / main yard id


def _prices(rows):
    """rows: (date, market_id, modal, arrival)"""
    return pd.DataFrame([{"price_date": pd.Timestamp(d), "market_id": m, "group_id": G, "arrival_tonnes": a,
                          "modal_price": p, "min_price": p - 100, "max_price": p + 100} for d, m, p, a in rows])


PRICES = _prices([
    ("2026-12-01", G, 2000, 100.0), ("2026-12-01", 8, 1700, 50.0),   # sub-yard 8 is cheaper
    ("2026-12-02", 8, 1650, 40.0),                                    # main yard closed: no price that day
    ("2026-12-05", G, 2300, 90.0),
    ("2026-12-12", G, 2100, 80.0),
])


def _fc(**kw):
    base = {"issue_date": "2026-12-01", "target_date": "2026-12-05", "horizon": 4, "group_id": G, "target": "price",
            "model": "lightgbm", "base": 2000.0, "p10": 1900.0, "p50": 2200.0, "p90": 2400.0,
            "direction": "UP", "confidence": 0.7}
    base.update(kw)
    return pd.DataFrame([base])


def test_price_actual_is_main_yard_and_scores():
    dv = score.daily_values(PRICES)
    s = score.score_frame(_fc(), dv, date(2026, 12, 21)).iloc[0]
    assert s.status == "SCORED" and s.actual == 2300
    assert s.abs_pct_error == pytest.approx(100 / 2300)
    assert s.naive_abs_pct_error == pytest.approx(300 / 2300)
    assert s.in_band and s.direction_actual == "UP" and s.direction_hit


def test_closed_day_bridges_to_last_main_yard_report():
    dv = score.daily_values(PRICES)
    s = score.score_frame(_fc(target_date="2026-12-03", p10=1800, p50=1950, p90=2100, direction="STABLE"),
                          dv, date(2026, 12, 21)).iloc[0]
    assert s.actual == 2000 and pd.Timestamp(s.actual_date) == pd.Timestamp("2026-12-01")   # not the sub-yard's 1,650
    assert s.direction_hit


def test_gap_longer_than_bridge_is_no_actual():
    dv = score.daily_values(PRICES)
    s = score.score_frame(_fc(target_date="2026-12-10"), dv, date(2026, 12, 21)).iloc[0]
    assert s.status == "NO_ACTUAL" and np.isnan(s.abs_pct_error)


def test_not_due_until_later_data_arrives():
    dv = score.daily_values(PRICES)
    assert score.score_frame(_fc(target_date="2026-12-12"), dv, date(2026, 12, 13)).empty     # nothing after the 12th yet
    assert score.score_frame(_fc(target_date="2026-12-16"), dv, date(2026, 12, 22)).empty     # still in the grace period
    late = score.score_frame(_fc(target_date="2026-12-16"), dv, date(2026, 12, 24)).iloc[0]   # 8 days on, still nothing
    assert late.status == "NO_ACTUAL"


def test_missing_base_is_looked_up():
    dv = score.daily_values(PRICES)
    s = score.score_frame(_fc(base=np.nan), dv, date(2026, 12, 21)).iloc[0]
    assert s.base == 2000 and s.direction_hit


def test_summarise_compares_with_no_change():
    dv = score.daily_values(PRICES)
    s = score.score_frame(pd.concat([_fc(), _fc(target_date="2026-12-12", horizon=11)]), dv, date(2026, 12, 21))
    out = score.summarise(s)["by_horizon"]
    assert {r["horizon"] for r in out} == {4, 11} and all(r["MAPE_no_change"] is not None for r in out)


ADMIN = os.getenv("TEST_DATABASE_ADMIN_URL")


@pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")
def test_run_scores_published_forecasts_once():
    from app.pipeline import load as L
    from tests.conftest import fresh_db
    with fresh_db("agrimind_test_score") as conn:
        L.seed_reference(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM ref.markets WHERE name='Lasalgaon'")
            mid = cur.fetchone()[0]
            cur.execute("SELECT id FROM ref.commodities WHERE code='onion'")
            cid = cur.fetchone()[0]
            cur.execute("SELECT id FROM ref.data_sources WHERE code='msamb'")
            src = cur.fetchone()[0]
            cur.execute("SELECT id FROM ref.varieties WHERE commodity_id=%s LIMIT 1", (cid,))
            vid = cur.fetchone()[0]
            for d, p in (("2026-12-01", 2000), ("2026-12-08", 2300)):
                cur.execute("""INSERT INTO mkt.market_prices (price_date, market_id, commodity_id, variety_id, grade, source_id,
                                   arrival_tonnes, min_price, modal_price, max_price, quality_flags, is_synthetic)
                               VALUES (%s,%s,%s,%s,'FAQ',%s,100,%s,%s,%s,0,false)""", (d, mid, cid, vid, src, p - 100, p, p + 100))
            cur.execute("""INSERT INTO ml.model_versions (target, algorithm, commodity_id, status, trained_until, metrics)
                           VALUES ('PRICE','ensemble',%s,'CHAMPION','2026-12-01','{}') RETURNING id""", (cid,))
            ver = cur.fetchone()[0]
            cur.execute("""INSERT INTO ml.forecasts (issue_date, target_date, horizon_days, level, market_id, commodity_id, target,
                               p10, p50, p90, direction, confidence, model_version_id, model_name, base_value)
                           VALUES ('2026-12-01','2026-12-08',7,'MARKET',%s,%s,'PRICE',1900,2250,2500,'UP',0.6,%s,'lightgbm',2000)""",
                        (mid, cid, ver))
        conn.commit()
        assert score.run(conn, date(2026, 12, 21)) == {"candidates": 1, "scored": 1, "no_actual": 0}
        assert score.run(conn, date(2026, 12, 21))["candidates"] == 0            # idempotent
        rep = score.report(conn, 90, date(2026, 12, 21))["onion"]["by_horizon"][0]
        assert rep["n"] == 1 and rep["direction_acc"] == 100.0 and rep["coverage_80"] == 100.0


@pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")
def test_rerun_replaces_the_days_forecast_set():
    from app.ml.registry import write_forecasts
    from app.pipeline import load as L
    from tests.conftest import fresh_db
    with fresh_db("agrimind_test_rerun") as conn:
        L.seed_reference(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT name, id FROM ref.markets WHERE name IN ('Lasalgaon','Malegaon')")
            ids = dict(cur.fetchall())
            cur.execute("""INSERT INTO ml.model_versions (target, algorithm, commodity_id, status, trained_until, metrics)
                           VALUES ('PRICE','ensemble',(SELECT id FROM ref.commodities WHERE code='onion'),'CHAMPION',
                                   '2026-12-21','{}') RETURNING id""")
            ver = cur.fetchone()[0]
        conn.commit()

        def fc(names):
            return pd.DataFrame([{"issue_date": pd.Timestamp("2026-12-21"), "target_date": pd.Timestamp("2026-12-28"),
                                  "horizon": 7, "group_id": ids[n], "target": "price", "model": "persistence",
                                  "base": 1950.0, "p10": 1500.0, "p50": 1950.0, "p90": 2500.0, "direction": "STABLE",
                                  "confidence": 0.22, "raw_confidence": 0.1, "low_confidence": True, "drivers": [],
                                  "summary": {"en": "x"}} for n in names])
        write_forecasts(conn, fc(["Lasalgaon", "Malegaon"]), "onion", {"price": ver}, False)
        write_forecasts(conn, fc(["Lasalgaon"]), "onion", {"price": ver}, False)     # Malegaon dropped on re-run
        with conn.cursor() as cur:
            cur.execute("SELECT m.name, f.base_value::int, f.raw_confidence FROM ml.forecasts f JOIN ref.markets m ON m.id=f.market_id")
            assert cur.fetchall() == [("Lasalgaon", 1950, pytest.approx(0.1))]


def test_all_null_arrivals_still_give_numeric_series():
    p = PRICES.copy()
    p["arrival_tonnes"] = pd.Series([None] * len(p), dtype=object)     # as psycopg returns an all-NULL column
    dv = score.daily_values(p)
    assert dv["price"].dtype == float and dv["arrival"].isna().all()
    s = score.score_frame(_fc(), dv, date(2026, 12, 21)).iloc[0]
    assert s.actual == 2300            # no arrival weights: plain mean of the main yard's rows
