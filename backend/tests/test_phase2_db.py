"""Phase 2 end-to-end on a real Postgres: seeds, weather + trade loads, feature build, JSONB output."""
import json
from datetime import date
from pathlib import Path

import pytest

from app.connectors import comtrade, openmeteo
from app.features.store import build_and_store
from app.pipeline import ext_load as X
from app.pipeline import flows
from app.pipeline import load as L
from app.pipeline.store import LocalRawStore
from tests.conftest import ADMIN, ROOT, fresh_db

FIX = Path(__file__).parent / "fixtures"
pytestmark = pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")


@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    with fresh_db("agrimind_test_p2") as c:
        L.seed_reference(c)
        flows.msamb_snapshot(c, LocalRawStore(tmp_path_factory.mktemp("raw")),
                             ROOT / "data/snapshots/msamb_onion_2026-12-20_subset.tsv")
        yield c


def q(conn, sql, *a):
    with conn.cursor() as cur:
        cur.execute(sql, a)
        return cur.fetchall()


def test_seed_phase2(conn):
    out = X.seed_phase2(conn)
    assert out["policy_events"] == 22
    assert out["catchment_links"] == 25
    assert X.seed_phase2(conn) == out                         # idempotent
    assert q(conn, "SELECT count(*) FROM ext.policy_events")[0][0] == 22
    assert q(conn, "SELECT count(*) FROM ext.weather_points")[0][0] == 19


def test_load_weather_and_trade(conn):
    pts = [p for p in X.weather_points(conn) if p.name in ("Lasalgaon", "Niphad")]
    pts.sort(key=lambda p: ["Lasalgaon", "Niphad"].index(p.name))
    obs = openmeteo.parse(json.loads((FIX / "openmeteo_archive_lasalgaon_niphad.json").read_text()), pts, False)
    assert X.load_weather(conn, obs) == 70
    fc = openmeteo.parse(json.loads((FIX / "openmeteo_forecast_lasalgaon.json").read_text()), pts[:1], True, date(2026, 12, 19))
    assert X.load_weather(conn, fc) == 16
    tr = X.load_trade(conn, comtrade.parse(json.loads((FIX / "comtrade_india_onion_exports_202506.json").read_text())))
    assert tr == {"loaded": 13, "unknown_partner_codes": []}


def test_build_features(conn):
    out = build_and_store(conn, "onion", date(2026, 12, 13), date(2026, 12, 19))
    assert out["features"] >= 50 and out["rows"] > 0
    f = q(conn, """SELECT f.features FROM ml.features_daily f JOIN ref.markets m ON m.id=f.market_id
                   WHERE m.name='Lasalgaon' AND f.feature_date='2026-12-19'""")[0][0]
    assert f["modal_last"] == pytest.approx(1950, abs=0.5)   # Lasalgaon main yard, not the group blend
    assert f["export_duty_pct"] == 0 and f["procurement_price"] == 2125 and f["buffer_release_active"] == 1
    assert f["tmax_mean_7"] is not None and f["rain_sum_28"] == 0
    assert f["fc_rain_sum_7"] == 0 and f["fc_tmax_mean_7"] == pytest.approx(29.0, abs=0.6)
    assert f["modal_lag_7"] is None                           # missing stays null in JSON
    assert q(conn, "SELECT rows_written FROM ml.feature_runs")[0][0] == out["rows"]


def test_comtrade_missing_fetches_oldest_gaps_and_rebuilds_destinations(conn):
    """Daily catch-up: only months with no India export row, newest first, at most CATCHUP_PER_RUN per HS code."""
    from app.exports.summary import rebuild
    payload = json.loads((FIX / "comtrade_india_onion_exports_202506.json").read_text())
    calls = []

    class FakeCT:
        def monthly(self, period, hs_code="070310", **_):
            calls.append((hs_code, period))
            if hs_code != "070310":
                return []
            recs = comtrade.parse(payload)
            for r in recs:
                r.period_month = period
            return recs

    out = flows.comtrade_missing(conn, FakeCT(), date(2026, 12, 27))
    onion = [p for h, p in calls if h == "070310"]
    assert onion[0] == date(2026, 8, 1) and len(onion) == flows.CATCHUP_PER_RUN   # newest first, 4-month lag
    assert date(2025, 6, 1) not in onion                       # already loaded by the earlier test
    assert onion == sorted(onion, reverse=True)
    assert out["070310"]["fetched"] == flows.CATCHUP_PER_RUN and out["070310"]["missing"] > flows.CATCHUP_PER_RUN
    again = flows.comtrade_missing(conn, FakeCT(), date(2026, 12, 27))
    assert again["070310"]["missing"] == out["070310"]["missing"] - flows.CATCHUP_PER_RUN   # resumes, no repeats
    assert max(p for h, p in calls) <= date(2026, 8, 1)       # newer months are the monthly job's
    assert rebuild(conn, "onion") > 0                          # destinations table fills from the loaded rows


def test_exports_job_runs_daily():
    from datetime import datetime

    from app.jobs import IST, schedule
    jobs = {j.name: j for j in schedule(datetime(2026, 12, 27, 6, 0, tzinfo=IST))}
    assert jobs["exports"].monthly_day is None and jobs["comtrade-missing"].monthly_day is None
