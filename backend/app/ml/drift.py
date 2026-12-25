"""Feature drift: Population Stability Index between the training period and recent data.

PSI < 0.1 stable, 0.1–0.25 moderate shift, > 0.25 major shift. Major shifts in important features
raise an admin alert and lower the confidence shown to users until the next retrain.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def psi(ref: pd.Series, cur: pd.Series, bins: int = 10) -> float:
    ref, cur = ref.dropna().astype(float), cur.dropna().astype(float)
    if len(ref) < 50 or len(cur) < 20 or ref.nunique() < 3:
        return float("nan")
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    r = np.histogram(ref, edges)[0] / len(ref)
    c = np.histogram(cur, edges)[0] / len(cur)
    r, c = np.clip(r, 1e-4, None), np.clip(c, 1e-4, None)
    return float(np.sum((c - r) * np.log(c / r)))


def drift_report(df: pd.DataFrame, features: list[str], ref_end: pd.Timestamp, cur_days: int = 28,
                 ref_days: int = 365) -> pd.DataFrame:
    ref = df[(df["feature_date"] <= ref_end) & (df["feature_date"] > ref_end - pd.Timedelta(days=ref_days))]
    cur = df[df["feature_date"] > df["feature_date"].max() - pd.Timedelta(days=cur_days)]
    rows = [{"feature": f, "psi": psi(ref[f], cur[f])} for f in features if f in df]
    r = pd.DataFrame(rows).dropna()
    r["status"] = pd.cut(r["psi"], [-np.inf, 0.1, 0.25, np.inf], labels=["stable", "moderate", "major"])
    return r.sort_values("psi", ascending=False).reset_index(drop=True)
