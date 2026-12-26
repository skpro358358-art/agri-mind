"""Phase 3 modelling tests on SYNTHETIC data (known effects) – pipeline checks, not accuracy claims."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from app.core.lang import LANGS
from app.features.build import build
from app.ml import champion
from app.ml.cli import seed_events
from app.ml.dataset import add_targets, feature_columns
from app.ml.direction import direction
from app.ml.drift import psi
from app.ml.evaluate import BacktestConfig, compare, metrics, run_backtest, split
from app.ml.explain import drivers, group_of, summary
from app.ml.forecast import predict_latest, train
from app.ml.models import LGBMQuantile
from app.ml.reconcile import rollup
from app.ml.synthetic import generate

FAST = {"n_estimators": 60, "learning_rate": 0.1, "num_leaves": 15}


@pytest.fixture(scope="module")
def data():
    ev = seed_events()
    groups = {1: {"base": 1800, "arr": 1500, "points": ["SA"]}, 2: {"base": 2000, "arr": 900, "points": ["SB"]}}
    prices, wx, catch = generate(ev, start=date(2021, 1, 1), end=date(2024, 12, 31), groups=groups, seed=3)
    assert prices["is_synthetic"].all()
    df = add_targets(build(prices, date(2024, 12, 31), ev, wx, catch), prices)
    return df, prices


def test_targets_match_future_actuals(data):
    df, _ = data
    r = df.dropna(subset=["y_price_7"]).iloc[500]
    assert r["y_price_7"] == pytest.approx(np.log(r["actual_price_7"] / r["modal_last"]))
    assert df[df.feature_date == df.feature_date.max()]["y_price_30"].isna().all()   # no future -> no target


def test_split_never_trains_on_future_targets(data):
    df, _ = data
    o = pd.Timestamp("2024-03-01")
    for h in (1, 7, 30):
        tr, te = split(df, o, h, 30, f"y_price_{h}")
        assert (tr["feature_date"] + pd.Timedelta(days=h)).max() < o
        assert te["feature_date"].min() >= o


@pytest.fixture(scope="module")
def bt(data):
    df, _ = data
    pred = run_backtest(df, BacktestConfig("2024-03-01", "2024-07-01", step_days=120, horizons=(7, 30)), FAST)
    return metrics(pred)


def test_backtest_metrics_and_calibration(bt):
    assert set(bt["model"]) == {"persistence", "seasonal_naive", "lightgbm", "xgboost", "catboost", "ensemble"}
    assert set(bt[bt.target == "arrival"]["model"]) == {"persistence", "seasonal_naive", "lightgbm"}   # challengers: price only
    assert {"RMSE", "WAPE"} <= set(bt.columns)
    lgb_rows = bt[bt.model == "lightgbm"]
    assert lgb_rows["coverage_80"].between(60, 97).all()          # conformal calibration keeps bands honest
    skill = compare(bt)
    assert skill[(skill.target == "arrival") & (skill.horizon == 30)]["pinball_skill_%"].iloc[0] > 0


def test_champion_prefers_simpler_unless_clearly_better():
    m = pd.DataFrame([
        {"target": "price", "horizon": 1, "model": "persistence", "pinball": 11.45, "coverage_80": 80, "direction_acc": 75},
        {"target": "price", "horizon": 1, "model": "lightgbm", "pinball": 11.42, "coverage_80": 80, "direction_acc": 76},
        {"target": "price", "horizon": 30, "model": "persistence", "pinball": 73.0, "coverage_80": 77, "direction_acc": 16},
        {"target": "price", "horizon": 30, "model": "lightgbm", "pinball": 64.0, "coverage_80": 81, "direction_acc": 57}])
    ch = champion.select(m).set_index("horizon")["champion"]
    assert ch[1] == "persistence" and ch[30] == "lightgbm"


def test_champion_selection(bt):
    ch = champion.select(bt)
    assert len(ch) == 4 and set(ch["champion"]) <= {"persistence", "seasonal_naive", "lightgbm"}
    cur = {"pinball": 100, "direction_acc": 60, "coverage_80": 80}
    assert champion.should_promote(cur, {"pinball": 97, "direction_acc": 59, "coverage_80": 79})
    assert not champion.should_promote(cur, {"pinball": 99, "direction_acc": 70, "coverage_80": 80})   # gain < 2%
    assert not champion.should_promote(cur, {"pinball": 90, "direction_acc": 50, "coverage_80": 80})   # direction worse
    assert not champion.should_promote(cur, {"pinball": 90, "direction_acc": 65, "coverage_80": 55})   # badly calibrated


def test_shap_recovers_planted_rain_effect(data):
    """The generator raises prices 2-6 weeks after heavy rain; the 30-day model should lean on weather."""
    df, _ = data
    feats = [c for c in feature_columns(df) if not c.startswith("seasonal_")] + ["group_id"]
    tr = df.dropna(subset=["y_price_30"])
    m = LGBMQuantile(feats, FAST).fit(tr, tr["y_price_30"])
    contrib = m.contributions(tr)
    np.testing.assert_allclose(contrib.sum(axis=1), m.models[0.5].predict(m._X(tr)), atol=1e-6)  # SHAP adds up
    by_group = contrib.drop(columns="_bias").abs().mean().groupby(group_of).sum()
    assert by_group["weather"] > 0.1 * by_group.sum()


def test_direction_probabilities():
    up = direction(2000, 2150, 2250, 2350)
    assert up["direction"] == "UP" and up["confidence"] > 0.9
    flat = direction(2000, 1950, 2000, 2050)
    assert flat["direction"] == "STABLE"
    wide = direction(2000, 1500, 2020, 2600)
    assert wide["direction"] == "STABLE" and wide["low_confidence"]     # label follows P50; wide range -> low conf
    skew = direction(1817, 1654, 1817, 1993)                            # real case: P50 = today, lopsided range
    assert skew["direction"] == "STABLE"
    assert sum(wide["probs"].values()) == pytest.approx(1, abs=0.01)


def test_drivers_and_multilingual_summary():
    c = pd.Series({"rain_sum_28": 0.05, "heavy_rain_days_28": 0.02, "arrival_surge": -0.03,
                   "export_duty_pct": 0.0, "group_id": 0.2, "_bias": 0.01})
    d = drivers(c)
    assert d[0] == {"key": "weather", "impact_pct": pytest.approx(7.3, abs=0.1)}
    assert all(x["key"] != "market" for x in d)                       # never shown as a "reason"
    info = direction(1928, 1850, 2050, 2300)
    names = {"en": "Lasalgaon", "mr": "लासलगाव", "hi": "लासलगाव"}
    en, mr, hi = (summary(names, 7, 1850, 2050, 2300, info, d, lang) for lang in ("en", "mr", "hi"))
    assert "Lasalgaon onion" in en and "₹2,050" in en and "Rain & weather" in en
    assert "कांदा" in mr and "पाऊस" in mr and "हमीभाव नाही" in mr
    assert "प्याज" in hi and "बारिश" in hi


def test_train_and_forecast_latest(data):
    df, _ = data
    champs = pd.DataFrame([{"target": t, "horizon": h, "champion": "lightgbm"} for t in ("price", "arrival") for h in (7,)])
    ts = train(df, champs, FAST, horizons=(7,))
    fc = predict_latest(ts, df, {1: {"en": "Group A"}, 2: {"en": "Group B"}})
    assert len(fc) == 4
    p = fc[fc.target == "price"].iloc[0]
    assert p.p10 <= p.p50 <= p.p90 and p.direction in {"UP", "DOWN", "STABLE"}
    assert set(p.summary) == set(LANGS) and isinstance(p.drivers, list)


def test_reconcile_rollup():
    fc = pd.DataFrame([
        {"group_id": 1, "state": "MH", "horizon": 7, "target": "arrival", "p10": 100, "p50": 150, "p90": 200},
        {"group_id": 2, "state": "MH", "horizon": 7, "target": "arrival", "p10": 50, "p50": 50, "p90": 60},
        {"group_id": 1, "state": "MH", "horizon": 7, "target": "price", "p10": 1800, "p50": 2000, "p90": 2200},
        {"group_id": 2, "state": "MH", "horizon": 7, "target": "price", "p10": 2200, "p50": 2400, "p90": 2600}])
    r = rollup(fc, "state").set_index("target")
    assert r.loc["arrival", "p50"] == 200 and r.loc["arrival", "n_markets"] == 2
    assert r.loc["price", "p50"] == pytest.approx((2000 * 150 + 2400 * 50) / 200)


def test_psi():
    rng = np.random.default_rng(0)
    a = pd.Series(rng.normal(0, 1, 2000))
    assert psi(a, pd.Series(rng.normal(0, 1, 500))) < 0.1
    assert psi(a, pd.Series(rng.normal(1.5, 1, 500))) > 0.25


def test_no_arrival_history_means_price_only(data):
    # real data.gov.in history has prices but no arrivals: arrival targets get no backtest row and no model
    df, _ = data
    df = df.copy()
    for c in [c for c in df.columns if c.startswith(("y_arrival", "actual_arrival"))]:
        df[c] = np.nan
    champs = pd.DataFrame([{"target": "price", "horizon": 7, "champion": "lightgbm"}])
    ts = train(df, champs, FAST, horizons=(7,))
    assert set(ts.models) == {("price", 7)}
    fc = predict_latest(ts, df, {1: {"en": "Group A"}, 2: {"en": "Group B"}})
    assert set(fc.target) == {"price"} and len(fc) == 2


def test_summary_without_drivers_has_no_empty_reasons():
    d = direction(1950, 1532, 1950, 2506)
    for lang in LANGS:
        s = summary({"en": "Lasalgaon"}, 7, 1532, 1950, 2506, d, [], lang)
        assert "—" not in s and "{" not in s
    mr = summary({"en": "Lasalgaon", "mr": "लासलगाव"}, 7, 1532, 1950, 2506, d, [], "mr")
    assert "मुख्य कारणे" not in mr and "खात्री" in mr and mr.endswith("हमीभाव नाही.")
    with_drv = summary({"en": "Lasalgaon"}, 14, 1946, 2472, 2611, d, [{"key": "weather", "impact_pct": 4.0}], "en")
    assert "Main drivers:" in with_drv
