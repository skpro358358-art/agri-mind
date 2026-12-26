"""Challenger models, the ensemble, the SARIMAX benchmark and calibrated rise/fall chances."""
import numpy as np
import pandas as pd

from app.ml import champion
from app.ml.models import Ensemble, make
from app.ml.reliability import apply_probs


def _data(n=1500, seed=0):
    rng = np.random.default_rng(seed)
    X = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n), "group_id": rng.integers(1, 6, n),
                      "feature_date": pd.date_range("2020-01-01", periods=n)})
    return X, pd.Series(0.3 * X.a + rng.normal(0, 0.2, n))


def test_every_model_gives_ordered_quantiles_and_handles_new_markets():
    X, y = _data()
    for name in ("lightgbm", "xgboost", "catboost", "ensemble"):
        m = make(name, ["a", "b", "group_id"], cal_days=200).fit(X, y)
        q = m.predict(X.tail(50).assign(group_id=99))          # a market never seen in training
        assert q.shape == (50, 3) and np.all(q[:, 0] <= q[:, 1]) and np.all(q[:, 1] <= q[:, 2])
        c = m.contributions(X.head(5))                        # explanations add up to the P50
        assert np.allclose(c.sum(axis=1).values, m._raw(X.head(5))[:, 1], atol=1e-3)


def test_ensemble_from_fitted_members_is_their_average():
    X, y = _data()
    ms = [make(n, ["a", "b", "group_id"], cal_days=200).fit(X, y) for n in ("lightgbm", "xgboost", "catboost")]
    e = Ensemble.from_members(ms, X, y, cal_days=200)
    assert np.allclose(e._raw(X.head(10)), np.mean([m._raw(X.head(10)) for m in ms], axis=0))
    assert e.q_hat >= 0


def test_champion_prefers_simpler_model_unless_clearly_better():
    m = pd.DataFrame([
        {"model": "lightgbm", "target": "price", "horizon": 7, "pinball": 100, "coverage_80": 80, "direction_acc": 50},
        {"model": "catboost", "target": "price", "horizon": 7, "pinball": 99.5, "coverage_80": 80, "direction_acc": 50},
        {"model": "ensemble", "target": "price", "horizon": 30, "pinball": 90, "coverage_80": 81, "direction_acc": 55},
        {"model": "lightgbm", "target": "price", "horizon": 30, "pinball": 100, "coverage_80": 80, "direction_acc": 55}])
    c = champion.select(m).set_index("horizon")["champion"].to_dict()
    assert c == {7: "lightgbm", 30: "ensemble"}


def test_rise_fall_chances_are_calibrated_capped_and_sum_to_at_most_one():
    rel = {"price": {"7": {"x": [0, 1], "y": [0, 1], "up": {"x": [0, 1], "y": [0, 1]}, "down": {"x": [0, 1], "y": [0, 1]}}}}
    assert apply_probs(rel, "price", 7, 0.95, 0.02) == (0.85, 0.02)       # multi-day calls capped at 85%
    up, dn = apply_probs(rel, "price", 7, 0.8, 0.7)
    assert abs(up + dn - 1) < 1e-6
    assert apply_probs(rel, "price", 3, 0.5, 0.2) is None                 # no mapping for this horizon: no number


def test_sarimax_forecasts_a_trending_seasonal_series():
    from app.ml.sarimax import group_forecasts
    idx = pd.date_range("2021-01-01", "2025-06-30", freq="D")
    rng = np.random.default_rng(3)
    s = pd.Series(7 + 0.2 * np.sin(2 * np.pi * idx.dayofyear / 365.25) + np.cumsum(rng.normal(0, 0.01, len(idx))), idx)
    rows = group_forecasts(s, pd.Timestamp("2025-01-01"), 30, [1, 30])
    assert rows and all(r["p10"] <= r["p50"] <= r["p90"] for r in rows)
    assert {r["horizon"] for r in rows} == {1, 30}
