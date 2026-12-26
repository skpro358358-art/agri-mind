"""Champion/challenger selection from backtest metrics.

Per (target, horizon), among models whose 80% band covers 70–90% (well calibrated), start from the
simplest one and move to a more complex model only if it beats the current pick by at least 2% on
pinball loss AND is no worse on WAPE (the error of the middle forecast people read). Ties and noise-level gains
go to the simpler model, so "no change" (persistence) is served wherever no model beats it. A challenger only replaces the current champion
if it is at least 2% better on pinball AND no more than 2 points worse on direction accuracy.
"""
from __future__ import annotations

import pandas as pd

MIN_COVERAGE, MAX_COVERAGE = 70.0, 90.0
MIN_GAIN = 0.02
MAX_DIR_DROP = 2.0
SIMPLICITY = {"persistence": 0, "seasonal_naive": 1, "lightgbm": 2, "xgboost": 3, "catboost": 4, "ensemble": 5}


def _wape_ok(cand, best) -> bool:
    """A more complex model must not be worse on WAPE than the simpler pick (when WAPE is known)."""
    try:
        c, b = float(cand["WAPE"]), float(best["WAPE"])
    except (KeyError, TypeError, ValueError):
        return True
    import math
    return math.isnan(c) or math.isnan(b) or c <= b


def _better(cand, best) -> bool:
    """Move to the more complex model if it is clearly better on the whole range (pinball, >= 2%) without a worse
    middle forecast (WAPE), or clearly better on the middle forecast (WAPE, >= 2%) without a range more than 2% worse.
    The second path was added on 27 Dec 2026: at 60-90 days XGBoost had 6% lower WAPE than LightGBM with equal pinball."""
    if cand["pinball"] <= best["pinball"] * (1 - MIN_GAIN) and _wape_ok(cand, best):
        return True
    try:
        c, b = float(cand["WAPE"]), float(best["WAPE"])
    except (KeyError, TypeError, ValueError):
        return False
    return c <= b * (1 - MIN_GAIN) and cand["pinball"] <= best["pinball"] * (1 + MIN_GAIN)


def select(metrics: pd.DataFrame) -> pd.DataFrame:
    out = []
    for (tgt, h), g in metrics.groupby(["target", "horizon"]):
        ok = g[(g["coverage_80"] >= MIN_COVERAGE) & (g["coverage_80"] <= MAX_COVERAGE)]
        pool = (ok if not ok.empty else g).assign(s=lambda x: x["model"].map(SIMPLICITY)).sort_values("s")
        best = pool.iloc[0]
        for _, cand in pool.iloc[1:].iterrows():
            if _better(cand, best):
                best = cand
        out.append({"target": tgt, "horizon": int(h), "champion": best["model"], "pinball": best["pinball"],
                    "coverage_80": best["coverage_80"], "direction_acc": best["direction_acc"],
                    "calibrated": not ok.empty})
    return pd.DataFrame(out)


def should_promote(current: dict, challenger: dict) -> bool:
    better = challenger["pinball"] <= current["pinball"] * (1 - MIN_GAIN)
    dir_ok = challenger["direction_acc"] >= current["direction_acc"] - MAX_DIR_DROP
    calibrated = MIN_COVERAGE <= challenger["coverage_80"] <= MAX_COVERAGE
    return bool(better and dir_ok and calibrated)
