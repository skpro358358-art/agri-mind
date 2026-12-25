"""Roll APMC-group forecasts up to state and national level (bottom-up reconciliation).

Arrivals: totals add up. P50s are summed. P10/P90 are also summed, which assumes markets move
together. That's deliberately conservative (wider bands), because neighbouring mandis are highly correlated.
Prices: weighted by each market's forecast arrivals (P50), for each quantile.
Only markets with a forecast for that horizon take part. The output says how many did.
"""
from __future__ import annotations

import pandas as pd


def rollup(fc: pd.DataFrame, level_col: str) -> pd.DataFrame:
    """fc columns: group_id, <level_col>, horizon, target, p10, p50, p90 (one row per group/horizon/target)."""
    arr = fc[fc["target"] == "arrival"]
    pr = fc[fc["target"] == "price"]
    out = []
    a = arr.groupby([level_col, "horizon"])[["p10", "p50", "p90"]].sum().reset_index()
    a["target"], a["n_markets"] = "arrival", arr.groupby([level_col, "horizon"]).size().values
    out.append(a)
    w = arr[["group_id", "horizon", "p50"]].rename(columns={"p50": "w"})
    p = pr.merge(w, on=["group_id", "horizon"], how="inner")
    if not p.empty:
        rows = []
        for (lvl, h), g in p.groupby([level_col, "horizon"]):
            tw = g["w"].sum()
            rows.append({level_col: lvl, "horizon": h, "target": "price", "n_markets": len(g),
                         **{q: (g[q] * g["w"]).sum() / tw for q in ("p10", "p50", "p90")}})
        out.append(pd.DataFrame(rows))
    return pd.concat(out, ignore_index=True)
