"""Phase 6 deployment helpers: tracked migrations (incl. baseline of an initdb-created database) and the job schedule."""
from datetime import datetime

import psycopg
import pytest

from app import jobs as J
from app.core import migrate as M
from tests.conftest import ADMIN, ROOT

IST = J.IST


def test_schedule_order_and_due():
    now = datetime(2026, 12, 21, 6, 5, tzinfo=IST)
    js = J.schedule(now) + J.crop_jobs(["onion", "tomato"], now)
    names = [j.name for j in J.due(js, now, {})]
    # 21 Dec 2026 is a Monday: the weekly backtests are spread one crop a day from Sunday, so Monday is tomato's
    assert names == ["backtest:tomato", "comtrade-missing", "world-production", "world-exporters", "comtrade-extra", "eway", "sarimax:tomato",
                     "satellite", "exports", "fx", "geocode",
                     "weather-forecast", "weather-archive", "features:onion", "features:tomato", "score",
                     "forecast:onion", "forecast:tomato"]
    fc = next(j for j in js if j.name == "forecast:onion")
    assert "--reuse-backtest" in fc.cmd and "--max-tier" in fc.cmd
    sunday = datetime(2026, 12, 27, 2, 0, tzinfo=IST)
    assert [j.name for j in J.due(js, sunday, {}) if j.name.startswith("backtest")] == ["backtest:onion"]
    assert J.due(js, now, {n: "2026-12-21" for n in names}) == []
    assert "comtrade" not in [j.name for j in J.due(js, datetime(2026, 12, 21, 23, 0, tzinfo=IST), {})]
    assert "comtrade" in [j.name for j in J.due(js, datetime(2026, 12, 5, 23, 0, tzinfo=IST), {})]
    ct = next(j for j in js if j.name == "comtrade")
    assert ct.cmd[-4:] == ("--start", "2026-06", "--end", "2026-11")


def test_catch_up_runs_missed_morning_jobs():
    now = datetime(2026, 12, 22, 9, 10, tzinfo=IST)          # laptop switched on at 09:10
    js = J.schedule(now) + J.crop_jobs(["onion"], now)
    assert "forecast:onion" not in [j.name for j in J.due(js, now, J.initial_done(js, now, catch_up=False))]
    caught = [j.name for j in J.due(js, now, J.initial_done(js, now, catch_up=True))]
    assert caught.index("score") < caught.index("forecast:onion")            # still in schedule order
    assert "msamb-daily" not in caught                                       # 21:15 hasn't come yet


@pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")
def test_migrate_fresh_and_baseline():
    base = ADMIN.rsplit("/", 1)[0]
    with psycopg.connect(ADMIN, autocommit=True) as a:
        for n in ("agrimind_mig_a", "agrimind_mig_b"):
            a.execute(f"DROP DATABASE IF EXISTS {n}")
            a.execute(f"CREATE DATABASE {n}")
    d = ROOT / "db" / "migrations"
    try:
        with psycopg.connect(f"{base}/agrimind_mig_a") as c:          # fresh: runs every file once
            r = M.migrate(c, d)
            assert r["ran"] == [f.name for f in M.files(d)] and r["pending"] == []
            assert M.migrate(c, d)["ran"] == []
        with psycopg.connect(f"{base}/agrimind_mig_b") as c:          # like Docker initdb: 001-004 already there
            for f in M.files(d)[:4]:
                c.execute(f.read_text())
            c.commit()
            r = M.migrate(c, d, baseline=[f.name for f in M.files(d)[:4]])
            assert r["ran"] == ["005_phase6.sql", "006_forecast_scores.sql", "007_user_profile.sql", "008_email_login.sql", "009_forecast_probs_history.sql", "010_trade_world.sql", "011_eway_bills.sql", "012_satellite.sql", "013_seed_state.sql", "014_s1_water.sql", "015_source_reliability.sql", "016_gov_buffer.sql", "017_district_crop_stats.sql", "018_input_tests.sql", "019_supply_accounts.sql", "020_trade_annual.sql"] and r["pending"] == []
            cur = c.execute("SELECT count(*) FROM information_schema.columns WHERE table_name='alert_events' AND column_name='commodity_id'")
            assert cur.fetchone()[0] == 1
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as a:
            for n in ("agrimind_mig_a", "agrimind_mig_b"):
                a.execute(f"DROP DATABASE IF EXISTS {n}")
