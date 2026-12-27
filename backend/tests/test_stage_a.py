"""Stage A (proposal rev. 2): strict skill rule, out-of-time range calibration, inputs per horizon, trust block."""
import json

import numpy as np
import pandas as pd

from app.ml import skill
from app.ml.reliability import band_scales


def _pred(gain_model: float, n_markets=20, n_origins=9, h=30, seed=0, noise=0.08):
    """Backtest rows where the model's absolute error is (1 - gain_model) x the persistence error, with noise."""
    rng = np.random.default_rng(seed)
    rows = []
    origins = pd.date_range("2024-01-01", periods=n_origins, freq="120D")
    for o in origins:
        shock = rng.normal(0, 0.15)                        # all markets move together on a forecast date
        for g in range(n_markets):
            for d in range(15):
                base = 1000.0
                act = base * np.exp(shock + rng.normal(0, 0.05))
                e_p = act - base
                m50 = act - e_p * (1 - gain_model) * (1 + rng.normal(0, noise))
                fd = o + pd.Timedelta(days=d)
                for model, p50 in (("persistence", base), ("seasonal_naive", base * 1.05), ("lightgbm", m50)):
                    rows.append({"origin": o, "feature_date": fd, "group_id": g, "target": "price", "horizon": h,
                                 "model": model, "base": base, "actual": act, "p10": p50 * 0.85, "p50": p50,
                                 "p90": p50 * 1.15})
    return pd.DataFrame(rows)


def _champ(h=30, model="lightgbm"):
    return pd.DataFrame([{"target": "price", "horizon": h, "champion": model, "pinball": 1.0, "coverage_80": 80.0,
                          "direction_acc": 50.0, "calibrated": True}])


def test_clear_gain_keeps_model():
    c = skill.gate(_pred(0.10), _champ()).iloc[0]
    assert c["champion"] == "lightgbm" and c["served_by_rule"] == "model"
    assert c["gain_pct"] > 2 and c["gain_lo"] > 0 and c["baseline"] == "persistence"


def test_small_gain_serves_no_change():
    c = skill.gate(_pred(0.01), _champ()).iloc[0]
    assert c["champion"] == "persistence" and c["served_by_rule"] == "baseline" and c["model_tested"] == "lightgbm"
    assert c["gain_pct"] < 2


def test_rule_needs_both_gain_and_range_above_zero():
    assert skill.passes({"gain_pct": 4.2, "gain_lo": 2.3})
    assert not skill.passes({"gain_pct": 3.0, "gain_lo": -0.5})       # range through zero
    assert not skill.passes({"gain_pct": 1.4, "gain_lo": 0.2})        # below 2%
    assert not skill.passes(None)
    c = skill.gate(_pred(0.0, seed=3), _champ()).iloc[0]                # no gain: the best baseline is served
    assert c["champion"] == c["baseline"] and c["served_by_rule"] == "baseline"


def test_bootstrap_is_reproducible():
    p = _pred(0.05)
    a, b = skill.gain_ci(p, "price", 30, "lightgbm", "persistence"), skill.gain_ci(p, "price", 30, "lightgbm", "persistence")
    assert a == b and a["gain_lo"] <= a["gain_pct"] <= a["gain_hi"]


def test_market_gate_lists_markets_where_model_is_worse():
    p = _pred(0.10)
    bad = (p["group_id"] == 3) & (p["model"] == "lightgbm")
    p.loc[bad, "p50"] = p.loc[bad, "actual"] * 1.4                # much worse than no change in market 3
    g = skill.market_gate(p, _champ())
    assert g == {"price": {"30": [3]}}
    assert skill.market_gate(p, _champ(model="persistence")) == {}


def test_band_margin_is_checked_out_of_time():
    rng = np.random.default_rng(1)
    rows = []
    for o in pd.date_range("2024-01-01", periods=9, freq="120D"):
        drift = rng.normal(0.08, 0.1)                              # forecast dates differ, mostly upward misses
        for _ in range(150):
            a = 100 * np.exp(drift + rng.normal(0, 0.1))
            rows.append({"origin": o, "actual": a, "p10": 88.0, "p50": 100.0, "p90": 112.0})
    b = band_scales(pd.DataFrame(rows))
    assert {"coverage_holdout", "coverage_holdout_before", "inner_coverage", "q"} <= set(b)
    assert b["inner_coverage"] >= 80 and b["hi_add"] > 0 and b["coverage_holdout"] >= b["coverage_holdout_before"]
    assert 0 <= b["lo_add"] <= 0.405 and b["hi_add"] <= 0.405


def test_inputs_by_horizon(monkeypatch):
    import app.ml.dataset as D
    from app.ml.dataset import feature_columns
    monkeypatch.setattr(D, "DISABLED_FEATURES", {"prod_estimate_yoy"})
    monkeypatch.setattr(D, "MIN_HORIZON", {"export_ban": 90, "mep_usd": 90})
    df = pd.DataFrame(columns=["feature_date", "group_id", "modal_last", "export_ban", "mep_usd", "prod_estimate_yoy",
                               "buffer_procured_lmt", "y_price_30", "actual_price_30"])
    f30, f90, fnone = feature_columns(df, 30), feature_columns(df, 90), feature_columns(df)
    assert "export_ban" not in f30 and "export_ban" in f90 and "mep_usd" in f90 and "export_ban" not in fnone
    assert "prod_estimate_yoy" not in f90 and "buffer_procured_lmt" in f30 and "y_price_30" not in f90
    monkeypatch.undo()
    assert "export_ban" not in D.feature_columns(df, 90)          # as configured now: off at every horizon


def test_input_test_rows(tmp_path):
    from app.ml.input_tests import rows
    d = {"date": "2026-12-26", "commodity": "onion", "model": "lightgbm", "folds": "x", "max_tier": 2, "rule": "r",
         "wape_all_inputs": {"30": 24.5, "90": 35.6},
         "groups": {"export_policy": {"columns": ["export_ban"], "wape_without": {"30": 22.7, "90": 36.8},
                                      "relative_gain_by_horizon": {"30": -0.078, "90": 0.033}, "keep": False},
                    "x": {"skipped": "no such columns"}}}
    r = rows(d, "ablation_onion.json")
    assert len(r) == 2 and r[0][2] == "export_policy" and r[0][7] == 30 and r[0][8] == 24.5 and r[1][10] == 0.033


def test_trust_block(tmp_path):
    from app.api.public import trust
    detail = {"by_horizon": [{"horizon": 30, "range_held_latest": {"model": 80.0, "no_change": 81.6}}],
              "by_market": {"7": {"30": {"n": 900, "WAPE": 20.3, "WAPE_no_change": 24.7, "served": "model",
                                         "WAPE_served": 20.3, "coverage_served": 92.3}},
                            "8": {"30": {"n": 900, "WAPE": 30.0, "WAPE_no_change": 21.4, "served": "no_change",
                                         "WAPE_served": 21.4, "coverage_served": 83.0}}}}
    (tmp_path / "accuracy_detail_real_onion.json").write_text(json.dumps(detail))
    a = trust("onion", 7, 30, 700.0, 1000.0, tmp_path)
    assert a["measured"] and a["served"] == "model" and a["error_pct"] == 20.3 and a["range_held_pct"] == 80.0
    assert a["big_move"] and not a["weak"]
    b = trust("onion", 8, 30, 1000.0, 1000.0, tmp_path)
    assert b["served"] == "no_change" and b["error_pct"] == 21.4 and b["range_held_pct"] == 81.6 and not b["big_move"]
    assert trust("onion", 9, 30, 1000.0, 1000.0, tmp_path) == {"measured": False, "big_move": False}


def test_merge_reports_fills_in_missing_files_for_same_backtest(tmp_path):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("mr", Path(__file__).resolve().parents[2] / "deploy/merge_reports.py")
    mr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mr)
    saved, repo = tmp_path / "saved", tmp_path / "repo"
    saved.mkdir()
    repo.mkdir()
    for d, champ in ((saved, "old-selection"), (repo, "reselected")):
        (d / "backtest_stamp_real_onion.txt").write_text("2026-12-27T08:29:00+05:30")
        (d / "champions_real_onion.csv").write_text(champ)
    (saved / "backtest_predictions_real_onion.csv.gz").write_bytes(b"x")
    log = mr.merge(saved, repo)
    assert (repo / "champions_real_onion.csv").read_text() == "reselected"          # the repository's selection
    assert (repo / "backtest_predictions_real_onion.csv.gz").exists() and "filled in" in log[0]
    (saved / "backtest_stamp_real_onion.txt").write_text("2027-01-03T08:00:00+05:30")  # newer weekly backtest wins
    mr.merge(saved, repo)
    assert (repo / "champions_real_onion.csv").read_text() == "old-selection"


def test_accuracy_backtest_shows_rule_and_out_of_time_range(tmp_path):
    from app.api.accuracy import backtest, detail
    (tmp_path / "backtest_metrics_real_onion.csv").write_text(
        "model,target,horizon,n,MAPE,WAPE,RMSE,coverage_80,direction_acc\n"
        "lightgbm,price,30,900,22,22.7,1,76.2,55\npersistence,price,30,900,25,25.4,1,83,4\n")
    (tmp_path / "champions_real_onion.csv").write_text(
        "target,horizon,champion,model_tested,baseline,gain_pct,gain_lo,gain_hi,served_by_rule\n"
        "price,30,lightgbm,lightgbm,persistence,10.37,7.95,12.52,model\n")
    (tmp_path / "accuracy_detail_real_onion.json").write_text(json.dumps({
        "big_move_pct": 20, "by_horizon": [{"horizon": 30, "champion": "lightgbm", "range_held_latest": {"model": 80.0},
                                            "big_moves": {"n": 1}}],
        "by_market": {"5": {"30": {"n": 900, "WAPE": 30.0, "WAPE_no_change": 21.4, "served": "no_change"}}}}))
    r = backtest("onion", tmp_path)["by_horizon"][0]
    assert r["coverage_80"] == 76.2 and r["coverage_latest"] == 80.0 and r["WAPE_no_change"] == 25.4
    assert r["rule"] == {"model_tested": "lightgbm", "served": "model", "gain_pct": 10.4, "gain_lo": 8.0, "gain_hi": 12.5}
    w = detail("onion", {5: "Hubballi"}, tmp_path)["weak_markets"][0]
    assert w["market"] == "Hubballi" and w["served"] == "no_change"
