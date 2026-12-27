"""Strict skill rule: a model is served only where it clearly beats the best simple baseline (proposal rev. 2, 1.2/1.5).

Per target x horizon, the champion picked by app.ml.champion is compared with the better of "no change" (persistence)
and "same change as last year" (seasonal naive), on WAPE of the middle forecast, on the same backtest rows.

  gain = 1 - WAPE(model) / WAPE(baseline)
  90% range of the gain: bootstrap that resamples whole (forecast date, market) blocks, because prices of one market
  on neighbouring days, and of all markets on one date, move together; resampling single rows would overstate certainty.

The model is served only if gain >= MIN_GAIN and the lower end of the range is above zero; otherwise the baseline is
served, and the app says so. In the Dec 2026 onion backtest this serves "no change" at 1, 3 and 7 days.

Per market: where the served model's WAPE in a market is higher than "no change" in that market (at least
MIN_MARKET_ROWS backtest rows), that market is served "no change" at that horizon.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

MIN_GAIN = 0.02
CI = 90
N_BOOT = 1000
SEED = 7
BASELINES = ("persistence", "seasonal_naive")
MIN_MARKET_ROWS = 60
KEYS = ["origin", "feature_date", "group_id"]


def _clean(pred: pd.DataFrame, target: str, h: int) -> pd.DataFrame:
    p = pred[(pred["target"] == target) & (pred["horizon"] == h) & (pred["actual"] > 0) & (pred["base"] > 0)]
    return p[p["p50"].notna()]


def gain_ci(pred: pd.DataFrame, target: str, h: int, model: str, baseline: str) -> dict | None:
    p = _clean(pred, target, h)
    m = p[p["model"] == model].set_index(KEYS)
    b = p[p["model"] == baseline].set_index(KEYS)
    j = m[["p50", "actual"]].join(b[["p50"]], rsuffix="_b", how="inner")
    if j.empty:
        return None
    d = pd.DataFrame({"em": (j["p50"] - j["actual"]).abs().values, "eb": (j["p50_b"] - j["actual"]).abs().values,
                      "k": [f"{o}|{g}" for o, g in zip(j.index.get_level_values(0), j.index.get_level_values(2))]})
    blk = d.groupby("k")[["em", "eb"]].sum()
    em, eb = blk["em"].values, blk["eb"].values
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(blk), size=(N_BOOT, len(blk)))
    boots = 1 - em[idx].sum(axis=1) / eb[idx].sum(axis=1)
    lo, hi = np.percentile(boots, [(100 - CI) / 2, 100 - (100 - CI) / 2])
    a = j["actual"].abs().sum()
    return {"wape_model": round(float(100 * d["em"].sum() / a), 3), "wape_baseline": round(float(100 * d["eb"].sum() / a), 3),
            "gain_pct": round(float(100 * (1 - em.sum() / eb.sum())), 2), "gain_lo": round(float(100 * lo), 2),
            "gain_hi": round(float(100 * hi), 2), "n": len(j), "blocks": len(blk)}


def best_baseline(pred: pd.DataFrame, target: str, h: int) -> str | None:
    p = _clean(pred, target, h)
    w = {}
    for b in BASELINES:
        g = p[p["model"] == b]
        if len(g):
            w[b] = (g["p50"] - g["actual"]).abs().sum() / g["actual"].abs().sum()
    return min(w, key=w.get) if w else None


def passes(r: dict | None) -> bool:
    return bool(r) and r["gain_pct"] >= 100 * MIN_GAIN and r["gain_lo"] > 0


def gate(pred: pd.DataFrame, champions: pd.DataFrame) -> pd.DataFrame:
    """Champions with the strict rule applied. Adds: model_tested, baseline, gain_pct, gain_lo, gain_hi, served_by_rule."""
    out = []
    for r in champions.to_dict("records"):
        t, h, m = r["target"], int(r["horizon"]), r["champion"]
        b = best_baseline(pred, t, h)
        r.update({"model_tested": m, "baseline": b, "gain_pct": None, "gain_lo": None, "gain_hi": None,
                  "served_by_rule": "model"})
        if m in BASELINES or b is None:
            r["served_by_rule"] = "baseline" if m in BASELINES else "model"
            out.append(r)
            continue
        s = gain_ci(pred, t, h, m, b)
        if s:
            r.update({k: s[k] for k in ("gain_pct", "gain_lo", "gain_hi")})
        if not passes(s):
            from app.ml.evaluate import metrics
            g = _clean(pred, t, h)
            mm = metrics(g[g["model"] == b]).iloc[0]
            r.update({"champion": b, "served_by_rule": "baseline", "pinball": float(mm["pinball"]),
                      "coverage_80": float(mm["coverage_80"]), "direction_acc": float(mm["direction_acc"])})
        out.append(r)
    return pd.DataFrame(out)


def market_gate(pred: pd.DataFrame, champions: pd.DataFrame) -> dict:
    """{target: {horizon: [group_id, ...]}}: markets served "no change" because the model was worse there."""
    out: dict = {}
    for r in champions.itertuples():
        t, h, m = r.target, int(r.horizon), r.champion
        if m in BASELINES:
            continue
        p = _clean(pred, t, h)
        c, n = p[p["model"] == m], p[p["model"] == "persistence"]
        ec = (c["p50"] - c["actual"]).abs().groupby(c["group_id"]).agg(["sum", "size"])
        en = (n["p50"] - n["actual"]).abs().groupby(n["group_id"]).sum()
        gids = [int(g) for g, x in ec.iterrows() if x["size"] >= MIN_MARKET_ROWS and g in en.index and x["sum"] > en[g]]
        if gids:
            out.setdefault(t, {})[str(h)] = sorted(gids)
    return out


def save(d: dict, path: Path) -> None:
    path.write_text(json.dumps(d, indent=1))


def load(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}
