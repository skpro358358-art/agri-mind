"""Backtest accuracy by market and in big price moves, for the champion at each horizon against "no change".

  * by market: WAPE per market (main yard group) at each horizon, so weak markets can be listed;
  * big moves: rows where the actual price ended at least BIG_MOVE away from the price on the forecast day, which is
    when a forecast matters most and "no change" is useless.

Written next to the other backtest reports as accuracy_detail_<tag>.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

BIG_MOVE = 0.20
MIN_MARKET_ROWS = 60


def _wape(g: pd.DataFrame) -> float | None:
    a = g["actual"].abs().sum()
    return round(float(100 * (g["p50"] - g["actual"]).abs().sum() / a), 1) if a > 0 else None


def _cover(g: pd.DataFrame) -> float | None:
    return round(float(100 * ((g["actual"] >= g["p10"]) & (g["actual"] <= g["p90"])).mean()), 1) if len(g) else None


def _dir(g: pd.DataFrame) -> float | None:
    if not len(g):
        return None
    return round(float(100 * (np.sign(g["p50"] - g["base"]) == np.sign(g["actual"] - g["base"])).mean()), 1)


def build(pred: pd.DataFrame, champions: pd.DataFrame, target: str = "price") -> dict:
    p = pred[(pred["target"] == target) & (pred["actual"] > 0) & (pred["base"] > 0)]
    champ = {int(r.horizon): r.champion for r in champions.itertuples() if r.target == target}
    horizons, markets = [], {}
    for h, model in sorted(champ.items()):
        c = p[(p["horizon"] == h) & (p["model"] == model)]
        n = p[(p["horizon"] == h) & (p["model"] == "persistence")]
        big_c = c[(c["actual"] / c["base"] - 1).abs() >= BIG_MOVE]
        big_n = n[(n["actual"] / n["base"] - 1).abs() >= BIG_MOVE]
        horizons.append({"horizon": h, "champion": model, "n": len(c), "WAPE": _wape(c),
                         "big_moves": {"n": len(big_c), "share_pct": round(100 * len(big_c) / max(len(c), 1), 1),
                                       "WAPE": _wape(big_c), "WAPE_no_change": _wape(big_n),
                                       "coverage_80": _cover(big_c), "direction_acc": _dir(big_c)}})
        for gid, g in c.groupby("group_id"):
            if len(g) < MIN_MARKET_ROWS:
                continue
            gn = n[n["group_id"] == gid]
            markets.setdefault(int(gid), {})[str(h)] = {"n": len(g), "WAPE": _wape(g), "WAPE_no_change": _wape(gn),
                                                       "coverage_80": _cover(g)}
    return {"target": target, "big_move_pct": int(BIG_MOVE * 100), "min_rows": MIN_MARKET_ROWS,
            "by_horizon": horizons, "by_market": markets}


def save(d: dict, path: Path) -> None:
    path.write_text(json.dumps(d, indent=1))


def load(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None
