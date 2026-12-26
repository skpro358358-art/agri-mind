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
