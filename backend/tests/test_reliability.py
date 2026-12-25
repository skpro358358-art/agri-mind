import numpy as np
import pandas as pd

from app.ml import reliability
from app.ml.direction import direction


def _pred(n=4000, seed=0):
    """A model that always forecasts +20% with a tight band (stated ~90%+ 'UP'), but prices only rise half the time."""
    rng = np.random.default_rng(seed)
    base = np.full(n, 2000.0)
    actual = np.where(rng.random(n) < 0.5, 2400.0, 1700.0)
    return pd.DataFrame({"model": "lightgbm", "target": "price", "horizon": 14, "base": base, "actual": actual,
                         "p10": base * 1.08, "p50": base * 1.2, "p90": base * 1.3})


def test_vectorised_confidence_matches_direction():
    p = _pred(50).assign(p10=lambda d: d.base * 0.97, p50=lambda d: d.base * 1.05, p90=lambda d: d.base * 1.2)
    s = reliability.stated_confidence(p)
    d = direction(2000.0, 2000 * 0.97, 2000 * 1.05, 2000 * 1.2)
    assert s["label"].iloc[0] == d["direction"] and abs(s["conf"].iloc[0] - d["confidence"]) < 1e-3


def test_overconfident_calls_are_mapped_to_observed_rate():
    p = _pred()
    champs = pd.DataFrame([{"target": "price", "horizon": 14, "champion": "lightgbm"}])
    stated = reliability.stated_confidence(p)["conf"].mean()
    assert stated > 0.9
    rel = reliability.fit(p, champs)
    assert abs(rel["price"]["14"]["accuracy"] - 0.5) < 0.03
    assert abs(reliability.apply(rel, "price", 14, stated) - 0.5) < 0.05
    assert reliability.apply(rel, "price", 7, 0.8) == 0.8          # no table for this horizon: unchanged
    t = reliability.table(p, champs)
    assert t["observed"].iloc[-1] < t["mean_stated"].iloc[-1]


def test_multi_day_confidence_is_capped():
    rel = {"price": {"14": {"x": [0.0, 1.0], "y": [0.0, 0.99], "n": 1000, "accuracy": 0.6},
                     "1": {"x": [0.0, 1.0], "y": [0.0, 0.99], "n": 1000, "accuracy": 0.6}}}
    assert reliability.apply(rel, "price", 14, 1.0) == reliability.MAX_MULTI_DAY
    assert reliability.apply(rel, "price", 1, 1.0) > 0.95
