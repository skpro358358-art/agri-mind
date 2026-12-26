"""Forecasts and model versions written to a real Postgres. Synthetic history, flagged is_synthetic."""
from datetime import date

import pandas as pd
import pytest

from app.features.build import build
from app.ml.cli import seed_events
from app.ml.dataset import add_targets
from app.ml.forecast import predict_latest, train
from app.ml.registry import register, save_models, write_forecasts
from app.ml.synthetic import generate
from app.pipeline import load as L
from tests.conftest import ADMIN, fresh_db

pytestmark = pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")
FAST = {"n_estimators": 40, "learning_rate": 0.1, "num_leaves": 15}


def test_forecasts_roundtrip(tmp_path):
    with fresh_db("agrimind_test_p3") as conn:
        L.seed_reference(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT name, id FROM ref.markets WHERE name IN ('Lasalgaon','Solapur')")
            ids = dict(cur.fetchall())
        ev = seed_events()
        groups = {ids["Lasalgaon"]: {"base": 1800, "arr": 1500, "points": ["A"]},
                  ids["Solapur"]: {"base": 1700, "arr": 3000, "points": ["B"]}}
        prices, wx, catch = generate(ev, start=date(2022, 1, 1), end=date(2024, 12, 31), groups=groups)
        df = add_targets(build(prices, date(2024, 12, 31), ev, wx, catch), prices)
        champs = pd.DataFrame([{"target": t, "horizon": h, "champion": "lightgbm"}
                               for t in ("price", "arrival") for h in (1, 7, 15, 30)])
        ts = train(df, champs, FAST)
        names = {ids["Lasalgaon"]: {"en": "Lasalgaon", "mr": "लासलगाव", "hi": "लासलगाव"},
                 ids["Solapur"]: {"en": "Solapur", "mr": "सोलापूर", "hi": "सोलापुर"}}
        fc = predict_latest(ts, df, names)
        assert (save_models(ts, tmp_path, "v-test") / "price_7_q50.txt").exists()
        vids = register(conn, ts, pd.DataFrame(), "onion")
        assert write_forecasts(conn, fc, "onion", vids, is_synthetic=True) == 16
        assert write_forecasts(conn, fc, "onion", vids, is_synthetic=True) == 16          # upsert, no duplicates
        with conn.cursor() as cur:                     # the replaced day's forecasts were archived, not lost
            cur.execute("SELECT count(*) FROM ml.forecast_archive")
            assert cur.fetchone()[0] == 16
        with conn.cursor() as cur:
            cur.execute("""SELECT count(*), bool_and(is_synthetic), bool_and(p10 <= p50 AND p50 <= p90)
                           FROM ml.forecasts""")
            assert cur.fetchone() == (16, True, True)
            cur.execute("""SELECT summary->>'mr', model_name FROM ml.forecasts f JOIN ref.markets m ON m.id=f.market_id
                           WHERE m.name='Lasalgaon' AND target='PRICE' AND horizon_days=7""")
            mr, model = cur.fetchone()
            assert mr.startswith("लासलगाव कांदा") and model == "lightgbm"
