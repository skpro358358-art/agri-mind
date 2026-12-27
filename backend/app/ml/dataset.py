"""Training targets on top of the feature store.

Targets are log ratios, so one global model works for markets of very different size and price level:
  price   y = log(modal at t+h / modal_last at t)
  arrival y = log1p(arrivals at t+h) - log1p(7-day mean arrivals at t)
t+h uses the observed value on that day, or the last value within 3 days before it (closures).
If neither exists the row has no target and is dropped from training. Nothing is filled in.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.features.build import group_daily

HORIZONS = (1, 3, 7, 15, 30, 60, 90)
ARRIVAL_HORIZONS = (1, 3, 7, 15, 30)      # arrivals beyond a month are not shown; not worth the training time
TARGETS = ("price", "arrival")
NON_FEATURES = {"feature_date", "group_id"}


def future_values(prices: pd.DataFrame) -> pd.DataFrame:
    """Daily calendar per group with observed modal and arrivals (bridged ≤3 days) for target lookup."""
    d = group_daily(prices)
    out = []
    for gid, g in d.groupby("group_id"):
        s = g.set_index("price_date").sort_index()
        idx = pd.date_range(s.index.min(), s.index.max(), freq="D")
        s = s.reindex(idx)
        out.append(pd.DataFrame({"group_id": gid, "date": idx, "modal_f": s["modal"].ffill(limit=3).values,
                                 "arrival_f": s["arrival_t"].ffill(limit=3).values,
                                 "main_reported_f": s["main_reported"].values}))
    return pd.concat(out, ignore_index=True)


def add_targets(features: pd.DataFrame, prices: pd.DataFrame, horizons=HORIZONS) -> pd.DataFrame:
    fv = future_values(prices).set_index(["group_id", "date"])
    f = features.copy()
    for h in horizons:
        key = pd.MultiIndex.from_arrays([f["group_id"], f["feature_date"] + pd.Timedelta(days=h)])
        fut = fv.reindex(key)
        f[f"y_price_{h}"] = np.log(fut["modal_f"].values / f["modal_last"].values)
        arr_base = f["arrival_sum_7"] / 7
        f[f"y_arrival_{h}"] = np.log1p(fut["arrival_f"].values) - np.log1p(arr_base.values)
        f[f"actual_price_{h}"] = fut["modal_f"].values
        f[f"actual_arrival_{h}"] = fut["arrival_f"].values
    return f


def horizons_for(target: str, horizons=HORIZONS) -> tuple:
    return tuple(h for h in horizons if target == "price" or h in ARRIVAL_HORIZONS)


# Inputs that failed the with/without walk-forward test (app.ml.ablation; results in reports/ablation_<crop>.json).
# They are still built and stored, so they can be re-tested, but models do not train on them.
# Dec 2026 onion test, LightGBM, 9 folds 2024-01..2026-09, tiers 1-2:
#   production change estimate: at most 1.9% better at any horizon (below the 2% bar) -> off;
#   export policy: WAPE 9.4% worse at 15 days and 7.8% worse at 30 days -> off below 90 days. At 90 days alone
#   (27 Dec 2026 re-test, reports/ablation_onion_2026-12-27_export90_*.json) LightGBM was 4.4% better but the served
#   model (XGBoost) only 1.0% better, and the 90-day range held 73.6% of prices on the latest forecast dates instead
#   of 81.0% (target 75-85%) -> off at 90 days too, for now.
#   govt buffer reported balance (buffer_left_lmt, stage B, 27 Dec 2026): LightGBM 6.5% better at 90 days but 1.1%
#   worse at 30. At 90 days alone the served XGBoost was 3.4% better, but the 90-day range held 74.2% of prices on the
#   latest forecast dates (target 75-85%) -> off for now (reports/ablation_onion_2026-12-27_stock_account*.json).
DISABLED_FEATURES = {"export_ban", "export_duty_pct", "mep_usd", "days_since_policy_change", "prod_estimate_yoy",
                     "buffer_left_lmt"}
# Inputs used only from a given horizon on (days), e.g. {"export_ban": 90}; none at present. Proposal rev. 2, 1.6.
MIN_HORIZON: dict[str, int] = {}


def feature_columns(df: pd.DataFrame, horizon: int | None = None) -> list[str]:
    """Model inputs for a horizon. Horizon-limited inputs are left out when no horizon is given."""
    return [c for c in df.columns if c not in NON_FEATURES and c not in DISABLED_FEATURES
            and not c.startswith(("y_", "actual_"))
            and (c not in MIN_HORIZON or (horizon is not None and horizon >= MIN_HORIZON[c]))]


def base_value(df: pd.DataFrame, target: str) -> pd.Series:
    """The level the log-ratio target is relative to."""
    return df["modal_last"] if target == "price" else df["arrival_sum_7"] / 7


def to_level(df: pd.DataFrame, target: str, y_log: np.ndarray) -> np.ndarray:
    b = base_value(df, target).values
    return b * np.exp(y_log) if target == "price" else np.expm1(np.log1p(b) + y_log)
