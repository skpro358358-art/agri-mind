import pandas as pd

from app.ml import champion
from app.ml.accuracy_detail import build
from app.ml.reliability import band_scales, widen


def _metrics(rows):
    return pd.DataFrame([{"target": "price", "horizon": h, "model": m, "pinball": pb, "WAPE": w, "coverage_80": 80,
                          "direction_acc": 50} for h, m, pb, w in rows])


def test_complex_model_needs_lower_wape_too():
    m = _metrics([(7, "persistence", 100, 14.0), (7, "xgboost", 90, 14.9),     # better pinball, worse WAPE
                  (30, "persistence", 100, 25.0), (30, "lightgbm", 90, 23.5)])
    c = champion.select(m).set_index("horizon")["champion"]
    assert c[7] == "persistence" and c[30] == "lightgbm"


def test_band_widens_only_the_side_that_misses():
    import numpy as np
    rng = np.random.default_rng(0)
    n = 2000
    p50 = np.full(n, 100.0)
    actual = p50 * np.exp(rng.normal(0.15, 0.2, n))          # prices end higher than forecast
    g = pd.DataFrame({"actual": actual, "p10": 80.0, "p50": p50, "p90": 125.0})
    b = band_scales(g)
    assert b["lo_add"] == 0.0 and 0.05 < b["hi_add"] <= 0.405 and b["coverage_after"] > b["coverage_before"]
    rel = {"price": {"60": {"band": b}}}
    lo, hi = widen(rel, "price", 60, 80.0, 100.0, 125.0)
    assert lo == 80.0 and 125.0 < hi <= 125.0 * 1.5
    wide = widen(rel, "price", 60, 50.0, 100.0, 300.0)[1]
    assert wide <= 300.0 * 1.5 + 1e-9                                            # a margin, not a multiple of width
    assert widen(rel, "price", 30, 80.0, 100.0, 125.0) == (80.0, 125.0)         # no calibration for that horizon
    ok = pd.DataFrame({"actual": p50 * np.exp(rng.normal(0, 0.1, n)), "p10": 80.0, "p50": p50, "p90": 125.0})
    b_ok = band_scales(ok)                                                        # already covers: no margin
    assert b_ok["lo_add"] == 0.0 and b_ok["hi_add"] == 0.0


def test_detail_by_market_and_big_moves():
    rows = []
    for gid in (1, 2):
        for i in range(80):
            base, act = 1000.0, 1000.0 * (1.3 if i % 4 == 0 else 1.0)
            rows += [{"target": "price", "horizon": 30, "model": "lightgbm", "group_id": gid, "base": base,
                      "actual": act, "p10": 900, "p50": 1100 if gid == 1 else 1000, "p90": 1300},
                     {"target": "price", "horizon": 30, "model": "persistence", "group_id": gid, "base": base,
                      "actual": act, "p10": 900, "p50": 1000, "p90": 1100}]
    d = build(pd.DataFrame(rows), pd.DataFrame([{"target": "price", "horizon": 30, "champion": "lightgbm"}]))
    bm = d["by_horizon"][0]["big_moves"]
    assert bm["n"] == 40 and bm["share_pct"] == 25.0 and bm["WAPE"] < bm["WAPE_no_change"]
    assert set(d["by_market"]) == {1, 2} and d["by_market"][1]["30"]["n"] == 80


def test_ablation_decision_rule():
    from app.ml.ablation import decide
    base = {15: 17.0, 30: 22.0, 60: 28.0, 90: 34.0}
    assert decide(base, {15: 17.1, 30: 22.8, 60: 28.1, 90: 34.0})["keep"]          # 3.5% better at 30 days
    assert not decide(base, {15: 17.0, 30: 22.1, 60: 28.0, 90: 34.0})["keep"]      # noise
    assert not decide(base, {15: 16.5, 30: 23.0, 60: 28.0, 90: 34.0})["keep"]      # helps 30 but hurts 15 by 3%


def test_clearly_lower_wape_with_equal_pinball_wins():
    m = _metrics([(90, "persistence", 288, 45.6), (90, "lightgbm", 235.6, 38.0), (90, "xgboost", 235.3, 35.8),
                  (60, "persistence", 223, 35.2), (60, "lightgbm", 196.1, 29.9), (60, "xgboost", 200.4, 28.1)])
    c = champion.select(m).set_index("horizon")["champion"]
    assert c[90] == "xgboost"          # 6% lower WAPE, same pinball
    assert c[60] == "lightgbm"         # xgboost's range 2.2% worse on pinball: stays with the simpler model
