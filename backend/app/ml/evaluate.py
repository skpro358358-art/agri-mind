"""Rolling-origin backtesting and metrics.

For an origin date o and horizon h, the model trains only on rows whose TARGET date is before o
(feature_date + h < o), then forecasts rows with o <= feature_date < o + step. Origins move forward
through history, so every forecast is genuinely out-of-sample.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.ml.dataset import HORIZONS, TARGETS, feature_columns, to_level
from app.ml.direction import STABLE_BAND, classify
from app.ml.models import LGBMQuantile, Persistence, SeasonalNaive


def add_seasonal_baseline(df: pd.DataFrame, horizons=HORIZONS) -> pd.DataFrame:
    """seasonal_y_{target}_{h}: last year's log change over the same window (uses only past data)."""
    out = df.copy()
    for gid, g in out.groupby("group_id"):
        s = g.set_index("feature_date")
        for h in horizons:
            past = s["modal_last"].shift(364, freq="D")
            past_h = s["modal_last"].shift(364 - h, freq="D")
            out.loc[g.index, f"seasonal_price_{h}"] = np.log(past_h / past).reindex(s.index).values
            a = s["arrival_sum_7"] / 7
            out.loc[g.index, f"seasonal_arrival_{h}"] = (np.log1p(s["arrival_last"].shift(364 - h, freq="D"))
                                                         - np.log1p(a.shift(364, freq="D"))).reindex(s.index).values
    return out


@dataclass
class BacktestConfig:
    first_origin: str
    last_origin: str
    step_days: int = 60
    horizons: tuple = HORIZONS
    targets: tuple = TARGETS
    min_train_rows: int = 500
    cal_days: int = 120            # conformal calibration window for LightGBM (0 = off)


def split(df: pd.DataFrame, origin: pd.Timestamp, h: int, step_days: int, y: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train: target date before the origin. Test: feature dates in [origin, origin + step)."""
    train = df[(df["feature_date"] + pd.Timedelta(days=h) < origin) & df[y].notna()]
    test = df[(df["feature_date"] >= origin) & (df["feature_date"] < origin + pd.Timedelta(days=step_days)) & df[y].notna()]
    return train, test


def run_backtest(df: pd.DataFrame, cfg: BacktestConfig, lgb_params: dict | None = None) -> pd.DataFrame:
    df = add_seasonal_baseline(df, cfg.horizons)
    feats = [c for c in feature_columns(df) if not c.startswith("seasonal_")] + ["group_id"]
    origins = pd.date_range(cfg.first_origin, cfg.last_origin, freq=f"{cfg.step_days}D")
    rows = []
    for o in origins:
        for tgt in cfg.targets:
            for h in cfg.horizons:
                y = f"y_{tgt}_{h}"
                train, test = split(df, o, h, cfg.step_days, y)
                if len(train) < cfg.min_train_rows or test.empty:
                    continue
                Xtr, Xte = train.copy(), test.copy()
                Xtr["seasonal_y"], Xte["seasonal_y"] = train[f"seasonal_{tgt}_{h}"], test[f"seasonal_{tgt}_{h}"]
                models = [Persistence().fit(Xtr, train[y]), SeasonalNaive().fit(Xtr, train[y]),
                          LGBMQuantile(feats, lgb_params, cal_days=cfg.cal_days).fit(Xtr, train[y])]
                for m in models:
                    q = m.predict(Xte)
                    lv = np.column_stack([to_level(test, tgt, q[:, i]) for i in range(3)])
                    rows.append(pd.DataFrame({
                        "origin": o, "model": m.name, "target": tgt, "horizon": h,
                        "group_id": test["group_id"].values, "feature_date": test["feature_date"].values,
                        "base": (test["modal_last"] if tgt == "price" else test["arrival_sum_7"] / 7).values,
                        "actual": test[f"actual_{tgt}_{h}"].values,
                        "p10": lv[:, 0], "p50": lv[:, 1], "p90": lv[:, 2],
                    }))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def pinball(y, q, alpha):
    d = y - q
    return np.mean(np.maximum(alpha * d, (alpha - 1) * d))


def metrics(pred: pd.DataFrame) -> pd.DataFrame:
    out = []
    for (model, tgt, h), g in pred.groupby(["model", "target", "horizon"]):
        g = g[(g["actual"] > 0) & g["base"].notna()]
        if g.empty:
            continue
        y, p = g["actual"].values, g["p50"].values
        true_dir = classify(np.log(y / g["base"].values))
        pred_dir = classify(np.log(p / g["base"].values))
        out.append({
            "model": model, "target": tgt, "horizon": h, "n": len(g),
            "MAE": np.mean(np.abs(y - p)),
            "MAPE": np.mean(np.abs(y - p) / y) * 100,
            "sMAPE": np.mean(2 * np.abs(y - p) / (np.abs(y) + np.abs(p))) * 100,
            "pinball": np.mean([pinball(y, g[c].values, a) for c, a in (("p10", .1), ("p50", .5), ("p90", .9))]),
            "coverage_80": np.mean((y >= g["p10"].values) & (y <= g["p90"].values)) * 100,
            "direction_acc": np.mean(true_dir == pred_dir) * 100,
        })
    return pd.DataFrame(out).sort_values(["target", "horizon", "model"]).reset_index(drop=True)


def compare(m: pd.DataFrame, challenger: str = "lightgbm", baseline: str = "persistence") -> pd.DataFrame:
    """Skill vs baseline per target/horizon: % pinball improvement (positive = better than baseline)."""
    p = m.pivot_table(index=["target", "horizon"], columns="model", values="pinball")
    return ((1 - p[challenger] / p[baseline]) * 100).rename("pinball_skill_%").reset_index()


__all__ = ["STABLE_BAND", "BacktestConfig", "compare", "metrics", "run_backtest"]
